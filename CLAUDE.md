# Project: Guitar Tab Generator

## About me
- Nathan, GT Industrial & Systems Engineering student (Analytics & Data Science), grad May 2028, CS minor (Computing & AI).
- BEGINNER at building real software. I've done data/ML research (time-series forecasting) but never built and shipped a full project end to end.
- I play guitar and bass (started guitar ~mid-Oct 2026, so still a beginner player). Goal: SWE / perception / audio / ML roles, recruiting Fall 2027.
- ~8-10 hrs/week. Mac, zsh, Anaconda installed (project uses its own .venv, Python 3.11).

## The project
An app that takes an audio recording (e.g. a YouTube acoustic cover) and generates guitar tabs I can learn from.

Pipeline:
1. Audio in (start with clean solo acoustic covers)
2. (Optional) isolate guitar with Demucs
3. Audio -> notes/MIDI with Spotify's Basic Pitch
4. Notes -> tab: choose string + fret for each note. Optimization problem (minimize hand movement, playable shapes), solved with dynamic programming / Viterbi. This is the original core of the project.
5. Render tabs in the browser (alphaTab), deploy as a web app

Phases:
- Phase 0: web guitar tuner warm-up (Web Audio API, pitch detection)
- Phase 1: Python MVP script, audio file -> text tab (naive fret choice)
- Phase 2: smart fret assignment with DP + cost function
- Phase 3: web app (upload/paste link -> rendered tabs), deployed
- Phase 4 (stretch): live transcription, bends/slides, evaluate on GuitarSet, maybe fine-tune a model (TabCNN as reference)

Stack: Python (main), basic web frontend later.

## How to help me
- I want to LEARN THE PROCESS, not get a finished codebase. Don't write full solutions unless I ask.
- I write the core code myself (pitch/MIDI handling, fret assignment, DP, cost function). Just do the chores yourself (downloading/clipping audio, installs, file setup, running tools) since it's faster; explain briefly what you did.
- Break work into small steps. Tell me what to build next and why, then let me try first.
- Explain concepts as they come up (pitch detection, MIDI, why DP fits, etc.) instead of front-loading tutorials.
- When I'm stuck: hints first, more detail only if I'm still stuck.
- Help debug MY code and explain what was wrong.
- Teach good habits as we go: git/commits, project structure, venvs, tests, README, readable code.
- Point out trade-offs and push back if my approach is bad.
- Be direct and casual. No fluff.

## Keeping this file current
- Keep a learning journal in `docs/journal.md`: when we cover a new concept or process (or at wrap up), add a short dated entry explaining it in plain terms. It's my study notes, so explain the why, not just the commands.
- At the end of each session (or when I say "wrap up"), update the Status section below: what got done, what's in progress, the next step, and any open questions. Keep it short. Then remind me to commit.

## Status
- Done: created repo, git init, .venv (Python 3.11), .gitignore, installed Claude Code.
- Next: pip install basic-pitch, run it on a 20-30s solo acoustic clip I know, check whether the notes look roughly right.
