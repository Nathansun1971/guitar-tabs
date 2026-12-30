"""Find percussive hits (slaps / snaps on the guitar) that aren't notes.

HPSS (harmonic-percussive source separation) splits the spectrogram in two: sounds that hold one pitch over
time (notes ringing = horizontal lines) vs sounds that light up all frequencies at once (hits = vertical lines).
A hit = a strong spike in the percussive part where no real note starts. A strummed chord also has a sharp
attack, so a spike WITH a note starting there is a note, unless the sound is mostly percussion (then that
"note" is the listener being fooled by the hit, and it's dropped).
Thresholds checked on GuitarSet, where nobody hits the guitar (tools/percussion_eval.py): even the best rule
finds ~9 false hits per minute there (a missed real note looks like a hit), so this only runs when the player
says the clip HAS hits (the "Percussive hits" switch), and only keeps spikes near a beat (slaps sit on the beat).
"""
import librosa
import numpy as np

SR, HOP = 22050, 512
MIN_STRENGTH = 10.0  # percussive onset strength (dB-spectrogram flux) for a spike to count
MIN_RATIO = 0.15     # percussive / harmonic energy in the 70 ms after the spike
FAKE_NOTE_RATIO = 1.0  # above this, a "note" starting at the spike is the hit fooling the listener
NEAR = 0.06          # s: a note starting this close to a spike belongs to it
ON_BEAT = 0.08       # s: a hit must be this close to a beat (Beat This!), if beats are given
LONE_LOW = (55, 0.2)      # (max midi, min ratio): ONE low note at a spike = the slap fooled the listener; +1 false hit/min on GuitarSet, finds 2 missed slaps
EIGHTH_STRENGTH = None  # spikes this strong may also sit halfway between beats; off: +2 false hits/min, caught no real slap


def spikes(wav):
    """-> list of (time, strength, perc/harm ratio) for percussive peaks."""
    y, _ = librosa.load(wav, sr=SR)
    H, P = librosa.decompose.hpss(librosa.stft(y, hop_length=HOP), margin=(1.0, 3.0))
    perc = librosa.onset.onset_strength(S=librosa.amplitude_to_db(np.abs(P)), sr=SR, hop_length=HOP)
    if not perc.any():
        return []
    pk = librosa.util.peak_pick(perc, pre_max=3, post_max=3, pre_avg=10, post_avg=10,
                                delta=np.percentile(perc, 90) * 0.5, wait=5)
    Ps, Hs = np.abs(P).sum(0), np.abs(H).sum(0)
    times = librosa.frames_to_time(np.arange(len(perc)), sr=SR, hop_length=HOP)
    return [(float(times[i]), float(perc[i]), float(Ps[i:i + 3].sum() / (Hs[i:i + 3].sum() + 1e-9))) for i in pk]


def grid(beats, eighths):
    """Beat times, plus the midpoints between beats when eighths is on."""
    return sorted(beats + [(a + b) / 2 for a, b in zip(beats, beats[1:])]) if eighths else beats


def find_hits(wav, notes, min_strength=MIN_STRENGTH, min_ratio=MIN_RATIO, beats=None, lone_low="default",
              eighth_strength="default"):
    """notes: [(start_s, midi, ...)] from the listener. -> (hit times, indices of notes that are really hits)."""
    lone_low = LONE_LOW if lone_low == "default" else lone_low
    eighth_strength = EIGHTH_STRENGTH if eighth_strength == "default" else eighth_strength
    beats = beats or []
    halves = grid(beats, True)
    hits, fake = [], set()
    for t, strength, ratio in spikes(wav):
        if strength < min_strength or ratio < min_ratio:
            continue
        slots = halves if eighth_strength is not None and strength >= eighth_strength else beats
        if slots and min(abs(b - t) for b in slots) > ON_BEAT:
            continue
        near = [k for k, n in enumerate(notes) if abs(n[0] - t) < NEAR]
        if not near:
            hits.append(t)
        elif ratio >= FAKE_NOTE_RATIO or (lone_low and len(near) == 1 and notes[near[0]][1] <= lone_low[0]
                                           and ratio >= lone_low[1]):
            hits.append(t)  # the "note" is the slap fooling the listener: a thump louder than the ringing,
            fake.update(near)  # or one lone low note (a slap on the low strings sounds like a bass note)
    return hits, fake


assert grid([0.0, 1.0], True) == [0.0, 0.5, 1.0] and grid([0.0, 1.0], False) == [0.0, 1.0]
