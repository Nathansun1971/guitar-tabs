"""A small neural net for stage 2 (notes -> which string), judged by leave-one-player-out CV.

python neural.py   -> for each dev player: train on the other 4, score the held-out one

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
import torch
from torch import nn
from eval import TEST_PLAYER, load_truth
from tab import OPEN_STRINGS, MAX_FRET, group_notes

torch.manual_seed(0)
N_FEATS = 4 + 6  # pitch, interval, gap, chord size + the fret on each string (or -1)


def featurize(path):
    """A GuitarSet recording -> (features [n, N_FEATS], pitch ids [n], valid-string mask [n, 6], true string [n])."""
    truth = load_truth(path)
    notes = [(t, m) for t, m, _ in truth]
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
    return (torch.tensor(feats, dtype=torch.float32), torch.tensor([m for _, m in notes]),
            torch.tensor(mask), torch.tensor([s for _, _, (s, _) in truth]))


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
    data = {p: [featurize(f) for f in sorted(glob.glob(f"data/guitarset/{p}_*.jams"))] for p in dev}
    data = {p: [d for d in ds if len(d[3])] for p, ds in data.items()}
    scores = []
    for held in dev:
        train_data = [d for p in dev if p != held for d in data[p]]
        model = train(train_data)
        scores.append(accuracy(model, data[held]))
        print(f"held-out {held}: train {accuracy(model, train_data):.1%}   held-out {scores[-1]:.1%}", flush=True)
    print(f"NN mean {statistics.mean(scores):.1%} ± {statistics.stdev(scores):.1%} across players "
          f"(note: string match = string+fret match, since the pitch fixes the fret)")
