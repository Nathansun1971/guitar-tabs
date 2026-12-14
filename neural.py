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
    def __init__(self, hidden=64):
        super().__init__()
        self.pitch = nn.Embedding(128, 16)  # a learned vector per MIDI pitch
        self.lstm = nn.LSTM(N_FEATS + 16, hidden, num_layers=2, batch_first=True,
                            bidirectional=True, dropout=0.2)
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
    """-> list (one per note) of 6 probabilities: how likely the NN thinks each string is."""
    model.eval()
    with torch.no_grad():
        f, p, m = featurize_notes(notes)
        return model(f[None], p[None], m[None])[0].softmax(-1).tolist()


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


def save(model, path=MODEL_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    torch.save(model.state_dict(), path)


def load_model(path=MODEL_PATH):
    model = StringNet()
    model.load_state_dict(torch.load(path))
    return model.eval()


def train(train_data, epochs=12, batch=32, lr=3e-3):
    model = StringNet()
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
    if sys.argv[1:] == ["save"]:
        save(train([d for p in dev for d in data[p]]))
        print(f"saved {MODEL_PATH} (trained on players {', '.join(dev)})")
        sys.exit()
    if sys.argv[1:2] == ["strict"]:
        aug = "aug" in sys.argv  # python neural.py strict aug -> train on capo-shifted copies too
        # song group = progression number in the file name (00_BN1-129-Eb_comp -> "1"): 3 groups of 10 excerpts
        song = lambda f: os.path.basename(f).split("_")[1].split("-")[0][-1]
        res = {k: {p: [0, 0] for p in dev} for k in ("NN alone", "hybrid")}
        for held in dev:
            for g in "123":
                train_paths = [f for p in dev if p != held for f in paths[p] if song(f) != g]
                train_data = augmented(train_paths) if aug else [featurize(f) for f in train_paths]
                test = [(f, d) for f, d in zip(paths[held], data[held]) if song(f) == g]
                model = train(train_data)
                n = sum(len(d[3]) for _, d in test)
                res["NN alone"][held][0] += accuracy(model, [d for _, d in test]) * n
                res["hybrid"][held][0] += hybrid_accuracy(model, [f for f, _ in test], 1) * n
                for k in res:
                    res[k][held][1] += n
            print(f"held-out {held}: " + "   ".join(f"{k} {r[held][0] / r[held][1]:.1%}" for k, r in res.items()), flush=True)
        for k, r in res.items():
            accs = [a / n for a, n in r.values()]
            print(f"{k:10} mean {statistics.mean(accs):.1%} ± {statistics.stdev(accs):.1%}  (new player AND new songs"
                  + (", capo augmentation)" if aug else ")"))
        sys.exit()
    W_NNS = (1, 3, 10)  # 1 was best (79.8%); differences between them are within noise  # how much the NN's opinion counts vs the hand-effort costs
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
