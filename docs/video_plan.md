# Phase 2.75 (video) — targets from the oracle experiments

Source: `tools/video_oracle.py` (journal, 2026-12-14). The "hint" = where the fretting hand is on the neck, as a
fret number, fed to the DP as an extra cost: W_VIDEO × |lowest fret of the shape − hint|.

## What the numbers say
| hint quality | GuitarSet (DP alone 76.7%) | new guitar, Guitar-TECHS P3 (56.5%) |
|---|---|---|
| perfect, 2-s smooth | 91.7% | 72.9% |
| ±2 frets error | 86.2% | 68.2% |
| ±4 frets error | 81.0% | 62.1% |
| perfect but 8-s smooth | 87.9% | 64.6% |
| ±2 frets + timbre | — | 76.1% (timbre alone 70.9%) |

## Targets
- **Accuracy:** hand position within ~2 frets. Worse than ±4 is barely worth it.
- **Speed:** it does NOT need to be per-note. A position updated every 1-2 s gets nearly all the gain.
- **Trust:** set W_VIDEO from measured tracking error (±2 → W 0.5-1; ±4 → W 0.2). Too much trust in a noisy
  camera makes things worse.

## Plan (your original idea, now with numbers)
1. Record test clips: phone on a tripod, static, whole neck visible, playing tabs you know (same clips as the
   audio test set in the overnight to-dos).
2. MediaPipe hands → fretting-hand x-position along the neck over time (pick the hand by handedness).
3. Calibrate pixels → frets: audio "anchor" notes that have only one possible spot (e.g. very low/high notes)
   give known (time, fret) pairs; fit a simple mapping (frets get shorter up the neck, so fit log-spacing).
   Manual click-calibration as a fallback.
4. Measure tracking error in frets against your known tabs → pick W_VIDEO → audio-only vs audio+video accuracy.
