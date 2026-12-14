"""Can we HEAR which string a note was played on? (step 12 of the night plan)

The same pitch on a thick vs thin string has a different "harmonic recipe": how loud the 2x, 3x, 4x ... overtones
are compared with the main note, and how far they drift sharp (thicker, stiffer strings drift more: inharmonicity).
For every note we measure that recipe from the mic audio, then train a small classifier: recipe + pitch -> string.

python timbre.py        -> strict test on GuitarSet (new player AND new songs): timbre alone, and timbre + hybrid
python timbre.py save   -> train on all dev players (00-04) and save models/timbre.pt for tab.py
"""
import glob
import itertools
import os
import statistics
import sys
import numpy as np
import pretty_midi
import soundfile
import torch
from torch import nn
import tab
from eval import TEST_PLAYER, load_truth

N_HARM = 12
WIN = 4096          # ~93 ms at 44.1 kHz
CACHE = "data/guitarset/timbre_v2"  # v2 = recipe + decay (38 features); v1 (25) lives in data/guitarset/timbre
N_FEAT = 3 * N_HARM + 2  # recipe (2*12 + pitch) + decay per harmonic (12) + loudness drop


def harmonic_features(audio, sr, t, midi):
    """Recipe right after the pluck + how it changes 100 ms later (decay). Open strings ring longer with no finger
    damping, so decay helps tell an open string from the same pitch fretted: open-string accuracy 86.8 -> 91.4%."""
    early = recipe(audio, sr, t, midi)
    late = recipe(audio, sr, t + 0.10, midi)
    rms = lambda a: np.sqrt((a ** 2).mean() + 1e-12) if len(a) else 1e-6  # a note at the very end: empty slice
    s0, s1 = int((t + 0.02) * sr), int((t + 0.12) * sr)
    drop = np.clip(20 * np.log10(rms(audio[s1:s1 + 2048]) / rms(audio[s0:s0 + 2048])), -40, 20) / 20
    out = np.concatenate([early, late[:N_HARM] - early[:N_HARM], [drop]]).astype(np.float32)
    assert np.isfinite(out).all()
    return out


def recipe(audio, sr, t, midi):
    """Recipe of one note: for harmonics k=1..12, loudness relative to the fundamental (dB) and how far the
    peak sits from k*f0 (in % of k*f0). Window starts 20 ms after the onset to skip the pluck noise."""
    s = int((t + 0.02) * sr)
    seg = audio[s:s + WIN]
    if len(seg) < WIN:
        seg = np.pad(seg, (0, WIN - len(seg)))
    spec = np.abs(np.fft.rfft(seg * np.hanning(WIN)))
    f0 = 440 * 2 ** ((midi - 69) / 12)
    bin_hz = sr / WIN
    mags, devs = [], []
    for k in range(1, N_HARM + 1):
        lo, hi = int(k * f0 * 0.97 / bin_hz), int(k * f0 * 1.03 / bin_hz) + 1
        if hi >= len(spec) or lo >= hi:
            mags.append(-80.0)
            devs.append(0.0)
            continue
        j = lo + int(np.argmax(spec[lo:hi]))
        mags.append(20 * np.log10(spec[j] + 1e-9))
        devs.append((j * bin_hz / (k * f0) - 1) * 100)
    mags = np.array(mags) - mags[0]
    return np.concatenate([np.clip(mags, -80, 40) / 40, np.array(devs) / 3, [(midi - 40) / 44]]).astype(np.float32)


def recording_features(jams_path):
    """-> (features [n, N_FEAT], valid-string mask [n, 6], true string [n]) for one GuitarSet recording, cached."""
    name = os.path.basename(jams_path)[:-5]
    out = os.path.join(CACHE, name + ".npz")
    if not os.path.exists(out):
        truth = load_truth(jams_path)
        audio, sr = soundfile.read(f"data/guitarset/mic/{name}_mic.wav", dtype="float32", always_2d=True)
        audio = audio.mean(1)
        x = np.stack([harmonic_features(audio, sr, t, m) for t, m, _ in truth]) if truth else np.zeros((0, N_FEAT), np.float32)
        mask = np.array([[0 <= m - o <= tab.MAX_FRET for o in tab.OPEN_STRINGS] for _, m, _ in truth], bool).reshape(-1, 6)
        y = np.array([s for _, _, (s, _) in truth], np.int64)
        os.makedirs(CACHE, exist_ok=True)
        np.savez(out, x=x, mask=mask, y=y)
    d = np.load(out)
    return torch.from_numpy(d["x"]), torch.from_numpy(d["mask"]), torch.from_numpy(d["y"])


NORMALIZE = False  # tried: subtracting each recording's average recipe HURT (Guitar-TECHS 58.9 -> 54.3%, GuitarSet 86.7 -> 83.1%)


def normalize(x):
    """Per-recording normalization: keep how each note differs from this recording's average recipe.
    The last column (pitch) is left alone."""
    if not NORMALIZE or len(x) == 0:
        return x
    x = x.clone()
    x[:, :-1] -= x[:, :-1].mean(0, keepdim=True)
    return x


class TimbreNet(nn.Module):
    def __init__(self, n_in=N_FEAT):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(n_in, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 64), nn.ReLU(), nn.Linear(64, 6))

    def forward(self, x, mask):
        return self.net(x).masked_fill(~mask, -1e9)


def train(data, epochs=30, lr=3e-3):
    x = torch.cat([normalize(d[0]) for d in data])
    mask = torch.cat([d[1] for d in data])
    y = torch.cat([d[2] for d in data])
    model = TimbreNet()
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.CrossEntropyLoss()
    for _ in range(epochs):
        for i in torch.randperm(len(y)).split(256):
            loss = loss_fn(model(x[i], mask[i]), y[i])
            opt.zero_grad()
            loss.backward()
            opt.step()
    return model.eval()


EGDB = "data/egdb"
EGDB_TEST = range(216, 241)  # EGDB's own test clips (README): never trained on, so tools/egdb_timbre.py stays fair


def load_egdb(clip):
    """EGDB label -> time-sorted (start_s, midi, (string, fret)), or None when the string labels aren't certain.
    One MIDI track per string, high e first, but strings with no notes are left out, and some files name their
    tracks "1".."6" (string number) while others leave them blank. Keep a clip only if its tracks are named, or
    exactly one in-order string mapping puts every note on a playable fret.
    # shortcut: some EGDB labels are wrong (e.g. clip 101's G track has pitch 52); we drop those clips, not fix them"""
    ins = pretty_midi.PrettyMIDI(f"{EGDB}/audio_label/{clip}.midi").instruments
    fits = lambda inst, s: all(0 <= n.pitch - tab.OPEN_STRINGS[s] <= tab.MAX_FRET for n in inst.notes)
    if ins and all(i.name in ("1", "2", "3", "4", "5", "6") for i in ins):
        strings = [6 - int(i.name) for i in ins]  # name 1 = high e = our string 5
        if not all(fits(i, s) for i, s in zip(ins, strings)):
            return None
    else:
        ok = [c for c in itertools.combinations(range(6), len(ins)) if all(fits(i, 5 - k) for i, k in zip(ins, c))]
        if len(ok) != 1:
            return None
        strings = [5 - k for k in ok[0]]
    return sorted((n.start, n.pitch, (s, n.pitch - tab.OPEN_STRINGS[s])) for i, s in zip(ins, strings) for n in i.notes)


def egdb_features(amps=("DI", "Marshall", "Mesa")):
    """Recipes from EGDB training clips (electric guitar; clean DI + Marshall + high-gain Mesa amp). Guitar-TECHS P3:
    67.8 -> 70.5%, unseen Plexi amp 43.1 -> 54.4% when added (journal)."""
    out = []
    for f in sorted(glob.glob(f"{EGDB}/audio_label/*.midi")):
        clip = int(os.path.basename(f).split(".")[0])
        truth = None if clip in EGDB_TEST else load_egdb(clip)
        for amp in amps:
            wav = f"{EGDB}/audio_{amp}/{clip}.wav"
            if truth and os.path.exists(wav):
                out.append(file_features(wav, truth))
    return out


DEGRADED = "data/guitarset/degraded"  # made by tools/degrade_test.py: phone-ish EQ, room echo, compressor, 64k AAC


def degraded_features(jams_paths):
    """Recipes from YouTube-like degraded copies of GuitarSet recordings (training augmentation, cached).
    Degraded-audio test: timbre trained clean 84.4% -> clean + degraded 86.9% (journal)."""
    out = []
    for f in jams_paths:
        name = os.path.basename(f)[:-5]
        wav, cache = f"{DEGRADED}/{name}.wav", f"{DEGRADED}/{name}.npz"
        if not os.path.exists(wav):
            continue
        if not os.path.exists(cache):
            x, mask, y = file_features(wav, load_truth(f))
            np.savez(cache, x=x.numpy(), mask=mask.numpy(), y=y.numpy())
        d = np.load(cache)
        out.append((torch.from_numpy(d["x"]), torch.from_numpy(d["mask"]), torch.from_numpy(d["y"])))
    return out


def file_features(wav, truth):
    """(features, valid-string mask, true string) for any recording + its (start, midi, (string, fret)) labels."""
    audio, sr = soundfile.read(wav, dtype="float32", always_2d=True)
    audio = audio.mean(1)
    x = torch.from_numpy(np.stack([harmonic_features(audio, sr, t, m) for t, m, _ in truth]))
    mask = torch.tensor([[0 <= m - o <= tab.MAX_FRET for o in tab.OPEN_STRINGS] for _, m, _ in truth])
    return x, mask, torch.tensor([s for _, _, (s, _) in truth])


MODEL_PATH = "models/timbre.pt"
TECHS_TRAIN = "data/guitar-techs/P[12]_*"  # Guitar-TECHS players 1-2 (single notes, scales): other guitars/amps


def techs_features():
    """Recipes from Guitar-TECHS players 1-2 (mic and direct-input versions of every recording). Training on more
    than one guitar is what makes timbre transfer: P3 music true notes 58.9% -> 67.6% (journal)."""
    from audio_eval import load_techs
    out = []
    for d in sorted(glob.glob(TECHS_TRAIN)):
        for mid in sorted(glob.glob(d + "/midi/*.mid")):
            truth = load_techs(mid)
            tag = os.path.basename(mid)[len("midi_"):-4]
            for kind in ("micamp", "directinput"):
                wav = f"{d}/audio/{kind}/{kind}_{tag}.wav"
                if truth and os.path.exists(wav):
                    notes = [(t, m) for t, m, _ in truth]
                    audio, sr = soundfile.read(wav, dtype="float32", always_2d=True)
                    audio = audio.mean(1)
                    x = torch.from_numpy(np.stack([harmonic_features(audio, sr, t, m) for t, m in notes]))
                    mask = torch.tensor([[0 <= m - o <= tab.MAX_FRET for o in tab.OPEN_STRINGS] for _, m in notes])
                    out.append((x, mask, torch.tensor([s for _, _, (s, _) in truth])))
    return out


def save(model, path=MODEL_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    torch.save(model.state_dict(), path)


def load_model(path=MODEL_PATH):
    model = TimbreNet()
    model.load_state_dict(torch.load(path))
    return model.eval()


def audio_probs(model, wav, notes):
    """String probabilities from the sound of each note: (start_s, midi) notes in a wav file -> 6 probs per note."""
    if not notes:
        return []
    audio, sr = soundfile.read(wav, dtype="float32", always_2d=True)
    audio = audio.mean(1)
    x = torch.from_numpy(np.stack([harmonic_features(audio, sr, t, m) for t, m in notes]))
    mask = torch.tensor([[0 <= m - o <= tab.MAX_FRET for o in tab.OPEN_STRINGS] for _, m in notes])
    return probs(model, x, mask).tolist()


def probs(model, x, mask):
    with torch.no_grad():
        return model(normalize(x), mask).softmax(-1)


if __name__ == "__main__":
    import neural
    dev = sorted({f"{p:02d}" for p in range(6)} - {TEST_PLAYER})
    paths = [f for f in sorted(glob.glob("data/guitarset/*.jams")) if os.path.basename(f)[:2] in dev and load_truth(f)]
    if sys.argv[1:] == ["save"]:
        torch.manual_seed(0)
        extra, egdb = techs_features(), egdb_features()
        save(train([recording_features(f) for f in paths] + extra + egdb))
        sys.exit(f"saved {MODEL_PATH} (GuitarSet players {', '.join(dev)} + {len(extra)} Guitar-TECHS P1-P2 recordings"
                 f" + {len(egdb)} EGDB recordings)")
    print(f"measuring harmonic recipes for {len(paths)} recordings (cached after the first run)...", flush=True)
    feats = {f: recording_features(f) for f in paths}
    song = lambda f: os.path.basename(f).split("_")[1].split("-")[0][-1]
    player = lambda f: os.path.basename(f)[:2]
    keys = ("timbre alone", "NN alone (capo)", "NN x timbre", "hybrid (capo)", "hybrid x timbre")
    res = {k: {p: [0, 0] for p in dev} for k in keys}
    for held in dev:
        for g in "123":
            tr = [f for f in paths if player(f) != held and song(f) != g]
            test = [f for f in paths if player(f) == held and song(f) == g]
            tm = train([feats[f] for f in tr])
            nn_model = neural.train(neural.augmented(tr))
            for f in test:
                x, mask, y = feats[f]
                truth = load_truth(f)
                notes = [(t, m) for t, m, _ in truth]
                pt = probs(tm, x, mask)
                pn = torch.tensor(neural.string_probs(nn_model, notes))
                both = pt * pn
                both = (both / both.sum(-1, keepdim=True)).tolist()
                for k, pr in (("timbre alone", pt.tolist()), ("NN alone (capo)", pn.tolist()), ("NN x timbre", both)):
                    res[k][held][0] += sum(int(np.argmax(p)) == s for p, s in zip(pr, y.tolist()))
                for k, pr in (("hybrid (capo)", pn.tolist()), ("hybrid x timbre", both)):
                    spots = [s for grp in tab.assign(notes, pr) for _, s in grp]
                    res[k][held][0] += sum(p == h for p, (_, _, h) in zip(spots, truth))
                for k in keys:
                    res[k][held][1] += len(y)
        print(f"held-out {held}: " + "   ".join(f"{k} {v[held][0] / v[held][1]:.1%}" for k, v in res.items()), flush=True)
    for k, v in res.items():
        accs = [a / n for a, n in v.values()]
        print(f"{k:16} {statistics.mean(accs):.1%} ± {statistics.stdev(accs):.1%}   (new player AND new songs, true notes)")
