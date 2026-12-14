"""A small neural net for stage 2 (notes -> which string), judged by leave-one-player-out CV.

python neural.py        -> for each dev player: train on the other 4, score the held-out one
                           (NN alone, and NN + DP hybrid at a few NN weights)
python neural.py save   -> train on all dev players (00-04) and save to models/stringnet.pt for tab.py
python neural.py strict -> new player AND new songs: GuitarSet players all play the same 30 songs, so plain
                           leave-one-player-out lets the NN see the test songs (played by others) in training

Model: each note becomes a small vector of facts (pitch, interval from the last note, time gap,
chord size, which strings are possible and at what fret). A BiLSTM reads the whole sequence
forwards and backwards, so every note "sees" what comes before and after it, then a linear
layer scores the 6 strings. Impossible strings are masked out, so it can never pick a string
the note can't be played on.
"""
import glob
import math
import os
import statistics
import sys
import torch
from torch import nn
from eval import TEST_PLAYER, load_truth
import tab
from tab import OPEN_STRINGS, MAX_FRET, group_notes

torch.manual_seed(0)
N_FEATS = 4 + 6  # pitch, interval, gap, chord size + the fret on each string (or -1)
MODEL_PATH = "models/stringnet.pt"


def featurize(path):
    """A GuitarSet recording -> (features [n, N_FEATS], pitch ids [n], valid-string mask [n, 6], true string [n])."""
    return featurize_truth(load_truth(path))


def featurize_truth(truth):
    return featurize_notes([(t, m) for t, m, _ in truth]) + (torch.tensor([s for _, _, (s, _) in truth]),)


def capo(truth, k):
    """Data augmentation: the same performance moved k frets up (or down if k < 0) on the same strings,
    like playing it with a capo. A new, still-human-like song for free. None if a note would fall off the neck."""
    moved = [(t, m + k, (s, f + k)) for t, m, (s, f) in truth]
    return moved if all(0 <= f <= MAX_FRET for _, _, (_, f) in moved) else None


assert capo([(0.0, 55, (3, 0))], 2) == [(0.0, 57, (3, 2))] and capo([(0.0, 55, (3, 0))], -1) is None


def augmented(paths, shifts=(-2, -1, 1, 2, 3, 4)):
    """Training data: every recording as played, plus its capo-shifted copies that fit on the neck."""
    out = []
    for p in paths:
        truth = load_truth(p)
        out += [featurize_truth(t) for t in [truth] + [capo(truth, k) for k in shifts] if t]
    return out


def featurize_notes(notes):
    """Time-sorted (start_s, midi) notes -> (features, pitch ids, valid-string mask). Works on any notes,
    GuitarSet labels or Basic Pitch output."""
    chord_size = [0] * len(notes)
    for g in group_notes(notes):
        for i in g:
            chord_size[i] = len(g)
    feats, mask = [], []
    for i, (t, m) in enumerate(notes):
        prev_t, prev_m = notes[i - 1] if i else (t, m)
        frets = [m - o if 0 <= m - o <= MAX_FRET else -1 for o in OPEN_STRINGS]
        feats.append([(m - 40) / 44, max(-24, min(24, m - prev_m)) / 24, math.log1p(t - prev_t),
                      chord_size[i] / 6] + [f / MAX_FRET for f in frets])
        mask.append([f >= 0 for f in frets])
    return (torch.tensor(feats, dtype=torch.float32), torch.tensor([min(127, max(0, m)) for _, m in notes]),
            torch.tensor(mask))


class StringNet(nn.Module):
    def __init__(self, hidden=64, dropout=0.2):
        super().__init__()
        self.pitch = nn.Embedding(128, 16)  # a learned vector per MIDI pitch
        self.lstm = nn.LSTM(N_FEATS + 16, hidden, num_layers=2, batch_first=True,
                            bidirectional=True, dropout=dropout)
        self.out = nn.Linear(2 * hidden, 6)

    def forward(self, feats, pitch, mask):
        x = torch.cat([feats, self.pitch(pitch)], dim=-1)
        h, _ = self.lstm(x)
        return self.out(h).masked_fill(~mask, -1e9)  # impossible strings get ~zero probability


def windows(data, size=64, stride=32):
    """Cut long recordings into overlapping 64-note windows so we can train on batches."""
    out = []
    for f, p, m, y in data:
        for s in range(0, max(1, len(y) - size + stride), stride):
            out.append((f[s:s + size], p[s:s + size], m[s:s + size], y[s:s + size]))
    return out


def pad(batch):
    n = max(len(y) for *_, y in batch)
    padded = []
    for k, fill in ((0, 0.0), (1, 0), (2, True), (3, -100)):  # -100 = "ignore this position" in the loss
        padded.append(torch.stack([torch.cat([b[k], torch.full((n - len(b[k]),) + b[k].shape[1:], fill,
                                                                dtype=b[k].dtype)]) for b in batch]))
    return padded


def accuracy(model, data):
    model.eval()
    right = total = 0
    with torch.no_grad():
        for f, p, m, y in data:  # whole recording at once: the BiLSTM sees full context
            pred = model(f[None], p[None], m[None])[0].argmax(-1)
            right += (pred == y).sum().item()
            total += len(y)
    model.train()
    return right / total


def string_probs(model, notes):
    """-> list (one per note) of 6 probabilities: how likely the NN thinks each string is.
    model can be a list of models (an ensemble): their probabilities are averaged."""
    models = model if isinstance(model, list) else [model]
    f, p, m = featurize_notes(notes)
    with torch.no_grad():
        out = sum(mod.eval()(f[None], p[None], m[None])[0].softmax(-1) for mod in models) / len(models)
    return out.tolist()


def hybrid_accuracy(model, paths, w_nn):
    """NN + DP: the DP picks a playable path, using the NN's probabilities as one more cost (weight w_nn)."""
    old, tab.W_NN = tab.W_NN, w_nn
    right = total = 0
    for path in paths:
        truth = load_truth(path)
        notes = [(t, m) for t, m, _ in truth]
        pred = [spot for g in tab.assign(notes, string_probs(model, notes)) for _, spot in g]
        right += sum(p == h for p, (_, _, h) in zip(pred, truth))
        total += len(truth)
    tab.W_NN = old
    return right / total


def save(model, path=MODEL_PATH, **settings):
    """Save one model or an ensemble (list), plus the settings needed to rebuild it."""
    models = model if isinstance(model, list) else [model]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    torch.save({"settings": settings, "states": [m.state_dict() for m in models]}, path)


def load_model(path=MODEL_PATH):
    """-> a model, or a list of models if an ensemble was saved."""
    saved = torch.load(path)
    if "states" not in saved:  # old single-model file
        model = StringNet()
        model.load_state_dict(saved)
        return model.eval()
    models = []
    for state in saved["states"]:
        model = StringNet(**saved["settings"])
        model.load_state_dict(state)
        models.append(model.eval())
    return models if len(models) > 1 else models[0]


def train(train_data, epochs=12, batch=32, lr=3e-3, hidden=64, dropout=0.2):
    model = StringNet(hidden, dropout)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.CrossEntropyLoss(ignore_index=-100)
    win = windows(train_data)
    for _ in range(epochs):
        for i in torch.randperm(len(win)).split(batch):
            f, p, m, y = pad([win[j] for j in i])
            loss = loss_fn(model(f, p, m).reshape(-1, 6), y.reshape(-1))
            opt.zero_grad()
            loss.backward()
            opt.step()
    return model


if __name__ == "__main__":
    dev = sorted({f"{p:02d}" for p in range(6)} - {TEST_PLAYER})
    paths = {p: [f for f in sorted(glob.glob(f"data/guitarset/{p}_*.jams")) if load_truth(f)] for p in dev}
    data = {p: [featurize(f) for f in fs] for p, fs in paths.items()}
    if sys.argv[1:2] == ["save"]:
        # python neural.py save [aug] [noisy] [ensemble=3] [hidden=..] [dropout=..] [epochs=..]
        opts = {k: (float if k in ("dropout", "lr") else int)(v) for k, v in (a.split("=") for a in sys.argv[2:] if "=" in a)}
        n_models = opts.pop("ensemble", 1)
        all_paths = [f for p in dev for f in paths[p]]
        train_data = augmented(all_paths) if "aug" in sys.argv else [featurize(f) for f in all_paths]
        if "noisy" in sys.argv:  # Basic Pitch's messy notes too (needs the cached raw grids, see audio_eval.py)
            from audio_eval import noisy_example, raw_output, MIC_DIR
            for f in all_paths:
                notes = tab.notes_from_raw(*raw_output(os.path.join(MIC_DIR, os.path.basename(f)[:-5] + "_mic.wav")))
                if notes:
                    train_data.append(noisy_example(load_truth(f), notes))
        models = []
        for k in range(n_models):
            torch.manual_seed(k)
            models.append(train(train_data, **opts))
        settings = {k: v for k, v in opts.items() if k in ("hidden", "dropout")}
        save(models, **settings)
        print(f"saved {MODEL_PATH}: {n_models} model(s), trained on players {', '.join(dev)} "
              f"({len(train_data)} sequences{', capo' if 'aug' in sys.argv else ''}{', noisy' if 'noisy' in sys.argv else ''})")
        sys.exit()
    if sys.argv[1:2] == ["strict"]:
        aug = "aug" in sys.argv  # python neural.py strict aug -> train on capo-shifted copies too
        # model settings from the command line, e.g. python neural.py strict aug hidden=128 dropout=0.4 epochs=20
        opts = {k: (float if k in ("dropout", "lr") else int)(v) for k, v in (a.split("=") for a in sys.argv[2:] if "=" in a)}
        # song group = progression number in the file name (00_BN1-129-Eb_comp -> "1"): 3 groups of 10 excerpts
        song = lambda f: os.path.basename(f).split("_")[1].split("-")[0][-1]
        hyb_w = (0.3, 1)  # the hybrid at a few NN weights: the DP got much better overnight, so the NN may need less say
        res = {k: {p: [0, 0] for p in dev} for k in ["DP alone", "NN alone"] + [f"hybrid W_NN={w}" for w in hyb_w]}
        for held in dev:
            for g in "123":
                train_paths = [f for p in dev if p != held for f in paths[p] if song(f) != g]
                train_data = augmented(train_paths) if aug else [featurize(f) for f in train_paths]
                test = [(f, d) for f, d in zip(paths[held], data[held]) if song(f) == g]
                model = train(train_data, **opts)
                n = sum(len(d[3]) for _, d in test)
                res["NN alone"][held][0] += accuracy(model, [d for _, d in test]) * n
                res["DP alone"][held][0] += hybrid_accuracy(model, [f for f, _ in test], 0) * n
                for w in hyb_w:
                    res[f"hybrid W_NN={w}"][held][0] += hybrid_accuracy(model, [f for f, _ in test], w) * n
                for k in res:
                    res[k][held][1] += n
            print(f"held-out {held}: " + "   ".join(f"{k} {r[held][0] / r[held][1]:.1%}" for k, r in res.items()), flush=True)
        for k, r in res.items():
            accs = [a / n for a, n in r.values()]
            print(f"{k:10} mean {statistics.mean(accs):.1%} ± {statistics.stdev(accs):.1%}  (new player AND new songs"
                  + (", capo augmentation)" if aug else ")"))
        sys.exit()
    # plain leave-one-player-out (leaks songs: prefer `strict`). How much the NN's opinion counts vs the effort costs:
    W_NNS = (1, 3, 10)  # 1 was best (79.8%); differences between them were within noise
    scores = {"NN alone": []} | {f"hybrid W_NN={w}": [] for w in W_NNS}
    for held in dev:
        train_data = [d for p in dev if p != held for d in data[p]]
        model = train(train_data)
        scores["NN alone"].append(accuracy(model, data[held]))
        for w in W_NNS:
            scores[f"hybrid W_NN={w}"].append(hybrid_accuracy(model, paths[held], w))
        print(f"held-out {held}: train {accuracy(model, train_data):.1%}   "
              + "   ".join(f"{k} {v[-1]:.1%}" for k, v in scores.items()), flush=True)
    for k, v in scores.items():
        print(f"{k:16} mean {statistics.mean(v):.1%} ± {statistics.stdev(v):.1%} across players")
