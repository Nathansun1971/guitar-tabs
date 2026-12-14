"""Tune the cost weights on GuitarSet. Never touches the test player (05).

python tune.py learn   -> learn all weights by coordinate descent on accuracy (train: players 00-03, check: player 04)
python tune.py grid    -> the hand grid search: try values for one weight at a time
python tune.py cv      -> leave-one-player-out: learn on 4 dev players, score the 5th, rotate
"""
import statistics
import glob
import os
import sys
import tab
from eval import TEST_PLAYER, load_truth

VAL_PLAYER = "04"  # held out from learning to check the learned weights generalize


def load(players):
    """Recordings by these players -> list of (options per step, the human's shape per step)."""
    data = []
    for path in sorted(glob.glob("data/guitarset/*.jams")):
        if os.path.basename(path)[:2] not in players:
            continue
        truth = load_truth(path)
        if not truth:
            continue
        notes = [(t, m) for t, m, _ in truth]
        steps = tab.group_notes(notes)
        options = [tab.shapes([notes[i][1] for i in g]) for g in steps]
        human = [tuple(truth[i][2] for i in g) for g in steps]
        data.append((options, human))
    return data


def accuracy(data):
    """% of notes where the DP (with the current tab.W_* weights) matches the human."""
    right = total = 0
    for options, human in data:
        pred = tab.best_path(options)
        right += sum(p == h for ps, hs in zip(pred, human) for p, h in zip(ps, hs))
        total += sum(len(hs) for hs in human)
    return right / total


def set_weights(w):
    tab.W_JUMP, tab.W_STRING, tab.W_HEIGHT, tab.W_SPAN, tab.W_HIGH = w


def learn(train, val, start, rounds=3, factors=(0, 0.5, 0.8, 1.25, 2), verbose=True):
    """Coordinate descent on accuracy: nudge one weight at a time (x0, x0.5, x0.8, x1.25, x2),
    keep the nudge if train accuracy goes up. Optimises the score we actually care about.
    (A structured perceptron was tried first and failed: see journal.)"""
    w = list(start)
    set_weights(w)
    best = accuracy(train)
    for r in range(1, rounds + 1):
        for i, name in enumerate(tab.FEATURES):
            for factor in factors:
                trial = w[:]
                trial[i] = w[i] * factor if w[i] else factor * 0.1  # a zero weight can come back
                set_weights(trial)
                score = accuracy(train)
                if score > best + 1e-4:
                    w, best = trial, score
        set_weights(w)
        if verbose:
            print(f"round {r}: weights {fmt(w)}  train {best:.1%}  val {accuracy(val):.1%}", flush=True)
    return w


def cross_validate(start):
    """For each dev player: learn weights on the other 4, score the held-out one.
    The spread across players shows how much a result depends on who is playing."""
    dev = sorted({f"{p:02d}" for p in range(6)} - {TEST_PLAYER})
    data = {p: load({p}) for p in dev}
    fixed, learned = [], []
    for held in dev:
        set_weights(start)
        fixed.append(accuracy(data[held]))
        train = [x for p in dev if p != held for x in data[p]]
        w = learn(train, data[held], start, rounds=2, verbose=False)
        learned.append(accuracy(data[held]))
        print(f"held-out {held}: current weights {fixed[-1]:.1%}   learned on others {learned[-1]:.1%}   ({fmt(w)})",
              flush=True)
    for name, xs in (("current", fixed), ("learned", learned)):
        print(f"{name:8} mean {statistics.mean(xs):.1%}  ± {statistics.stdev(xs):.1%} across players")
    set_weights(start)


def fmt(w):
    return "  ".join(f"{name}={x:.3f}" for name, x in zip(tab.FEATURES, w))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "learn"
    if mode == "cv":
        cross_validate(tab.weights())
        sys.exit()
    train_players = {f"{p:02d}" for p in range(6)} - {TEST_PLAYER, VAL_PLAYER}
    train, val = load(train_players), load({VAL_PLAYER})
    hand = tab.weights()
    print(f"hand-tuned {fmt(hand)}  train {accuracy(train):.1%}  val {accuracy(val):.1%}\n")

    if mode == "learn":
        learn(train, val, hand)
    elif mode == "grid":
        grids = {"W_STRING": [0, 0.25, 0.5, 1, 2], "W_HEIGHT": [0, 0.05, 0.1, 0.3], "W_SPAN": [0, 0.5, 1, 2, 4]}
        for name, values in grids.items():
            for v in values:
                set_weights(hand)
                setattr(tab, name, v)
                print(f"{name}={v:<5} train {accuracy(train):.1%}  val {accuracy(val):.1%}", flush=True)
            print()
