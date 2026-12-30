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
- Phase 2.5 (ML): build an eval (% of notes matching human tabs, GuitarSet), then learn the cost weights from real tabs (structured perceptron), then maybe a small NN as the cost function with DP still decoding
- Phase 2.75 (video, perception): MediaPipe hand tracking on static-camera videos -> rough fret region over time -> extra cost term in the DP ("video says hand near fret 12"); audio picks the exact spot in that region. Idea (mine): skip fretboard detection at first. Track the fretting hand's position along the neck (handedness picks which hand); hand moving toward the body = higher frets. Use it as relative motion ("hand jumped up a lot here" / "hand stayed still"), calibrated by audio anchor notes that only have one possible spot. Manual click calibration if needed. Test set: record myself playing known tabs. Prove it with audio-only vs audio+video accuracy.
- Phase 3: web app (upload/paste link -> rendered tabs), deployed
- Phase 4 (stretch): live transcription, bends/slides, audio/timbre evidence for strings, compare against TabCNN

Stack: Python (main), basic web frontend later.

## How to help me
- You write ALL the code and do the chores (installs, audio, running tools). My job is understanding, not typing.
- After each change, explain what you built, why it exists, and how it works, in plain terms with small examples or diagrams. Read the output with me.
- Work in small steps so each piece is easy to follow. Say what's next and why.
- Explain concepts as they come up (pitch detection, MIDI, why DP fits, etc.) instead of front-loading tutorials.
- I'm new to the terminal: give only the exact commands to run, in their own code blocks.
- Teach good habits as we go: git/commits, project structure, venvs, tests, README, readable code.
- Point out trade-offs and push back if my approach is bad.
- Be direct and casual. No fluff.

## Keeping this file current
- Keep `docs/progress.md` updated: my ideas/questions/decisions and what came of them (what I said → what we did → result → what I learned), plus a "still fuzzy on" list. It's how I track my own learning.
- Keep a learning journal in `docs/journal.md`: when we cover a new concept or process (or at wrap up), add a short dated entry explaining it in plain terms. It's my study notes, so explain the why, not just the commands.
- At the end of each session (or when I say "wrap up"), update the Status section below: what got done, what's in progress, the next step, and any open questions. Keep it short. Then remind me to commit.

## Status
- Done (Phase 1 + start of Phase 2):
  - `tab.py`: one command, YouTube link/audio/CSV -> tab. yt-dlp + ffmpeg clip -> Basic Pitch -> velocity filter (>=60) -> all (string, fret) options -> DP (Viterbi) -> ASCII tab.
  - Cost v2: `1.0*jump (0 if either note open) + 0.5*strings_crossed + 0.3*fret`. Hand-picked weights.
  - `viz.py` -> `viz.html`: naive vs DP vs real tab as hand-path charts.
  - Tested: Happy Birthday (DP = naive, both fine); Sweet Child O' Mine riff (naive zig-zags 3<->15; DP stays high but dips to fret 10, wider stretch than the real 12-15 tab).
  - `docs/journal.md` has every concept so far.
- Known problems: open-string "teleport" (the DP state is the previous note, not the hand position); no hand-span cost; noisy real-audio notes (ringing duplicates, junk); chords shown one note per column.
- Done since: fix 1 (DP state = (spot, hand position), so no open-string teleport). `eval.py` scores against GuitarSet labels in data/guitarset (dev = players 00-04, test = 05, only with --test). Dev: naive 46.7%, DP 52.4% (solo 36.4%, comp 58.4%).
- Weights tuned by grid search on dev: W_JUMP 1.0, W_STRING 0.25, W_HEIGHT 0.05 -> DP 64.6% (solo 44.0%, comp 72.3%).
- Chords done: notes within 50 ms = one hand shape (one note per string, span <= 4), span cost W_SPAN 1.0 -> dev 71.3% (solo 43.9%, comp 81.6%).
- Phase 2.5 done: `tune.py learn` (train 00-03, val 04). Structured perceptron failed (humans jump more/play higher than the DP, so their path is never "cheapest"); coordinate descent on accuracy -> W_JUMP 1.25, W_STRING 0.31, W_HEIGHT 0.04, W_SPAN 1.0, val 67.7%, dev 71.8% (solo 45.3%, comp 81.7%). Weights are maxed out; features are the bottleneck.
- Hand reach window added (REACH=2: index at h covers h..h+2 without moving; my idea) + re-learned weights W_JUMP 1.95, W_STRING 0.39 -> dev 75.0% (solo 53.3%, comp 83.2%).
- Known regression: typed-in Sweet Child riff now 0/16 (DP plays it at frets 17-20; tiny linear height tax doesn't punish high frets).
- Cross-validation (`tune.py cv`, leave-one-player-out): honest audio-only score 71.4% ± 7.5% across players; current weights look like 74.3% but were tuned with leakage. Learned weights vary a lot by fold (fitting player quirks).
- Decided: architecture is modular. Stage 2 scorer = hand features or NN; video = extra cost term in the DP, works with either. Don't need max accuracy before video.
- NN done: `neural.py` BiLSTM (note features + pitch embedding, masked to valid strings) -> 76.9% ± 2.6% leave-one-player-out (DP 71.4% ± 7.5%). Overfits: train ~93%.
- NN + DP hybrid done: DP cost += W_NN × −log(NN prob), W_NN=1 -> 79.8% ± 2.7% leave-one-player-out on labels. Model saved to `models/stringnet.pt` (`python neural.py save`), used by `tab.py --nn` (opt-in).
- Problem: on our 2 real YouTube clips the hybrid looked worse than hand-built (Happy Birthday moved to frets 5-8; Sweet Child riff scattered 7-17). Domain shift + noisy Basic Pitch input.
- Product decision (my idea): "easy tabs that sound right" is a valid goal, not just copying the original player's positions. Hand-built DP stays the default.
- `audio_eval.py` done (GuitarSet mic audio in data/guitarset/mic, Basic Pitch cached in data/guitarset/bp): stage 1 at velocity>=60: precision 83.8%, recall 67.5%, F1 74.8%. Stage 2 on BP notes: DP 67.2%, hybrid 74.9% ± 3.0%. End-to-end: DP 45.6%, hybrid 50.6%. Bottleneck = stage 1 (a third of real notes missed).
- Basic Pitch settings tuned (`audio_eval.py tune`, raw grids cached in data/guitarset/bp_raw): onset 0.6, frame 0.2, min note 70 ms (was 128), velocity>=45 -> recall 75.3%, precision 80.3%, F1 77.7%. End-to-end: DP 50.0%, hybrid 56.1%. tab.py + audio_eval share `notes_from_raw`.
- Ghost-note cleanup tried and rejected: overtone/repeat rules delete about as many real notes as fakes (real octaves look like overtones). F1 unchanged. Fixing stage 1 further needs a better listener, not rules.
- Decided (me): goal = make the model as accurate as possible.
- Song-memory leak found: all GuitarSet players play the same 30 songs. `neural.py strict` (new player AND new songs): NN alone 70.9% ± 6.0%, hybrid 76.5% ± 5.3%. Use strict numbers from now on.
- Next: more data. Stage 2: DadaGP (26k Guitar Pro songs, access by emailing the authors, research use). Stage 1: first try newer pretrained transcribers (MuScriptor 2026 open weights; Riley et al. guitar model) in audio_eval.py; later train on SynthTab (synthesized, ~2 TB, CC BY-NC), GAPS (14 h classical), EGDB (electric). Keep GuitarSet player 05 untouched as final test.
- Data access requests (me): DadaGP email drafted in Gmail to p.p.sarmento@qmul.ac.uk (confirmed on his late-2025 papers) + emperorcj@gmail.com (CJ Carr, Dadabots; from the 2021 paper). GOAT (2025, same QMUL group: 5.9 h real electric guitar DI + tabs with string/fret, 29.5 h amp-augmented) -> request on zenodo.org/records/15690894. Also read: MIDI-to-Tab (arXiv 2408.05024), a Transformer for exactly our stage 2; no public code found yet.
- Overnight Dec 13-14 (Claude alone; full report `docs/overnight_report.md`):
  - DP fixes: high-fret penalty W_HIGH 0.5 above fret 12 (Sweet Child 0/16 -> 16/16), W_HEIGHT 0.04 -> 0.001, first note pays its own cost, two-pass DP (notes with velocity < 60 can't steer the hand).
  - Timbre (`timbre.py`, my week-1 idea: same note sounds different per string): overtone recipe -> MLP -> string probs, used as a DP cost. Strict GuitarSet DP 76.1 -> 87.2% (v2, decay features). `--timbre`, opt-in.
  - YourMT3+ beats Basic Pitch on unseen GuitarSet progression 3: F1 86.5 vs 77.4. `tab.py --listener ymt3`.
  - Best pipeline (`tools/best_pipeline.py`): YourMT3+ -> DP x timbre = 73.7% end-to-end (Basic Pitch -> DP: 52.1%).
  - Demucs `--separate` (own venv): fake band mixes, Basic Pitch F1 65.9 -> 76.5 (clean 79.0). `tools/demucs_test.py`.
  - Final scoreboard (`final_eval.py`): DP x timbre is the best string picker (87.2% true notes, 64.0% end-to-end with Basic Pitch); stacking the NN on top hurts.
  - Timbre v2 = decay features (open strings 86.8 -> 91.4%). Saved model trains on GuitarSet + Guitar-TECHS P1-P2 + EGDB (DI, Marshall, Mesa; clips 216-240 held out). New guitar (Guitar-TECHS P3): 56.5 -> 70.5%.
  - EGDB downloaded (`tools/egdb_download.py`); string labels partly broken, `timbre.load_egdb` keeps 136/240 certain clips.
  - YourMT3+ vs Basic Pitch on electric: much worse on Guitar-TECHS (F1 54 vs 69), about even on EGDB.
  - YouTube proxy (`tools/degrade_test.py`): timbre survives degraded audio (84.4% vs DP 75.9%); training on degraded copies -> 86.9% but costs EGDB 2-5 pts, so not in the saved model.
  - Timbre still flips our 2 unlabeled YouTube clips between versions -> stays opt-in.
- Video oracle (`tools/video_oracle.py`): a perfect 2-s hand-position hint -> DP 76.7 -> 91.7% (GuitarSet), 56.5 -> 72.9% (new guitar). Ceiling; with ±2-fret tracking error still 86.2% / 68.2% (5 draws), at ±4 little gain. Target: track hand within ~2 frets, updates every 1-2 s are enough. Plan: `docs/video_plan.md`.
- Decided (me, Dec 14): acoustic-only product scope. Electric = best effort. Keep electric data in timbre training (helps generalizing).
- Tab reader (Dec 14): `tabparse.py` reads text tabs; `python score_clip.py "YOUTUBE_LINK" tabs/private/song.txt --start 0:07 --end 0:22 [--best]` scores a recording against its tab (matched by order; ~2 pts more generous than 50 ms timing). Tab must cover exactly what the clip plays. Example: `tabs/sweet_child_riff.txt`. `--capo N` (score_clip reads "Capo: N" from the tab text).
- Video step 1 (Dec 14): MediaPipe in `third_party/video-venv`, `tools/hand_track.py`. On stock clips the fretting hand is found in 88-98% of frames when fully in view (26% when cut off). Stock clips all have moving cameras, so no hand->fret test yet: needs my static calibration video (frets 1,3,5,7,9,12 and back) or neck detection.
- First real YouTube test (Dec 14): 4 Kenneth Acoustic songs, 151 notes, tabs read from his on-screen tab (private, `tabs/private/`). End-to-end: default 77.5%, `--best` 88.7% (24K Magic, up the neck: 41.7 -> 86.1%). Precision 73 -> 81%. Fixed YourMT3+ duplicate notes (`drop_unison_repeats`). Kenneth emailed for permission (no reply yet).
- Real video test (Dec 14, `tools/kenneth_video.py`): MediaPipe on a zoomed neck crop finds Kenneth's fretting hand in ~100% of frames; hand position within 2 frets of his tab 74-87%. On 2 up-the-neck songs (69 notes): Basic Pitch -> DP 65.2% -> 88.4% with video; same as timbre (91.3%), together 92.8%; `--best` unchanged (its misses are unheard notes). Neck map = 2 points per video (nut, 12th fret), by hand.
- Video on all 9 Kenneth songs (286 notes): camera within 2 frets 94%. Plain DP end-to-end: Basic Pitch 69.2 -> 86.0% with video, BP+timbre 74.8 -> 87.4%, `--best` 78.7 -> 86.0%. With video every pipeline lands ~86%. To check: two-pass DP looks worse than plain DP on real covers (2 songs). Neck still mapped by hand (2 points/video).
- Two-pass check (`tools/two_pass_check.py`): cutoff 55 best or tied everywhere (Kenneth DP x timbre 78.7 -> 82.9%) -> STRONG_VELOCITY 55.
- Local web app (`web/server.py`, FastAPI + plain JS; I only need it for a demo video, not publishing): upload/YouTube link, capo, Fast/Best, time-based tab with playback (recording or synth), slow-down, loop, paste the real tab -> score + green/red/gray notes. Not yet: video, record button, rhythm notation.
- Web app: Record from mic button (browser noise suppression/AGC off). Rhythm project started (Dec 15): step 1 beat tracking with Beat This! (`third_party/beat-venv`, `tools/beat_this_run.py`, `tools/beat_eval.py`): GuitarSet dev beat F 80.8% (comp 95.5%, solo 66.2%), librosa 49.7%. App draws bar lines + BPM. Step 2 done: `rhythm.py` quantizer DP (split per beat: quarter/8th/triplet/16th; timing + complexity + feel-switch costs), synthetic test 95.6% right slot (nearest 16th 83.6%); GuitarSet Jazz gets 77% triplet beats vs Funk 5%; Beat This! vs true beats same snapped time 85.8%. App: Snap to beat toggle. Step 3 done: `notation.py` -> alphaTex -> alphaTab 1.9 (vendored in web/static/vendor) Sheet view with rhythm stems, optional standard notation, Guitar Pro (.gp) download. Limits: notes never ring across beats (rests instead), no rhythm labels to score against yet.
- Dec 24: my strumming video worked well in the app. Hand-position hint (my idea): `hint=(fret, seconds|None)` DP cost W_HINT 1.0 first 3 s (0.5 whole clip); Kenneth 9 songs Fast 69.9 -> 84.6%, Best 78.7 -> 84.6% (`tools/hint_eval.py`). App: 'Hand starts at fret' + 'stays there'. Fixed iPhone uploads (spatial-audio track; `-map 0:a:0`). Sheet view 'Our tab' = alphaTab player at a steady tempo (fix for my uneven timing); next if still bad: metronome on Record, then song-guided DTW alignment (my idea). Beat tracker sometimes doubles tempo -> `rhythm.fold_tempo` (>180 BPM: every other beat); bars now one regular meter (`notation.bars_from`). Percussive hits (`percussion.py`, HPSS + on-beat filter; opt-in switch because GuitarSet shows ~9-40 false hits/min): written as x on low strings; my clip 4/4 slaps found.
- Tutorial-video intro vs its on-screen tab (Dec 24, `tabs/private/intro_tutorial.txt`, 78 notes): Fast 32% (junk high notes drag the DP to frets 7-10; W_HEIGHT sweep `tools/height_check.py` doesn't fix it), Best 82%, Best + hint fret 0 stays 94%. ~27% extra notes in Best: ringing chord notes re-detected as new plucks, slaps heard as bass notes. Decided (me): app always uses Best (Fast toggle removed). Idea next: re-attack check (did energy at that pitch actually rise?).
- Demo UI (Dec 24): video next to the tab (server makes a cut mp4), live fretboard with ringing notes, chord names (`chords.py`, rough: ~half of bars match), sheet cursor follows the recording, blue-burst theme + puakenikeni logo. Fixed: pause when switching Recording/Our tab, stale cached app.js.
- Plan (Dec 25, `docs/landscape.md`): 1 any song in -> 2 difficulty slider -> 3 edit mode. Step 1 done: 'Full song' switch (Demucs guitar stem -> Best). Fake band mixes: Best end-to-end 73.6% raw mix, 75.0% separated (clean 81.8%); Kenneth solo unchanged (78.7 -> 79.4%). Sparks test (Dec 25): strummed songs look messy (every strum a 5-6 note column). Built Parts switch (`layers.py`: strums vs single-note line) and DP shape memory W_RESPOT 1.0 (small effect). Dec 26: `fingers_ok` (max 4 fingers, barre rule) so chord shapes are holdable; unfit quiet notes dropped; nicer synth (body filter + room); PDF download. Hammer-ons/pull-offs (`tab.legato`): H/P slurs in Sheet/GP, synth cuts the old note per string; DP nudge to one string hurt (solo 52.3 -> 50.6%), removed. Dec 27: strum direction (arrows + swept playback); slides parked (detector F1 32%, `tools/slide_eval.py`); showcase kit in `showcase/`; downloadable: `setup.sh` + `run.sh`, pinned `requirements/`, MIT license, README quick start. Fresh-clone test passed (upload + Full song). Next: push when I say, then difficulty slider, Easy = chord names + strum rhythm.
- Demo website (Dec 30): `python3 tools/build_demo.py` -> `demo-site/` (static), live at https://guitar-tab-demo.vercel.app (deployed by dropping a zip on Vercel, so a change needs a new drop): the app page with an intro instead of the form, the example, "one note, four places", how it works, install steps. Demo songs: 3 real GuitarSet clips (`tools/make_demo_songs.py`, CC BY 4.0), player's hand vs ours, fair held-out test: jazz 86%, funk 90%, ballad 87%, all 100 progression-3 clips average 76%. Next: demo video (shot list in `showcase/README.md`) and 2-3 of my own recordings as examples. The full app stays a download (4 GB models; YouTube blocks cloud servers).
- Web app redesign (Dec 30): 3D blue-burst guitar (`web/static/guitar3d.js`, three.js) on an oak wall in window light, the form on a navy wall in the same light (`sunlight.webp`), the walls fade to navy as you scroll, the tab on cream music paper (`paper.webp`), real wood fretboard, one scrolling page (form, then the Greensleeves example, which your own tab replaces), puakenikeni textbook page. Rules: only controls get outlines; brown only on real wood; no rows of boxes. The flower is a drawn stand-in (`web/static/flower.png`, `web/static/puakenikeni/*.webp`): swap in a photo with a license.
- Paused Dec 15 until I have my guitar. Next: record clips of songs I know (Record button or phone, neck in frame for video later), check Sheet rhythm + score vs the real tab; use them to pick defaults (listener, timbre). Then: notes ringing across beats (longer notes/ties), auto neck detection for video, DadaGP/GOAT follow-up ~Dec 21, demo video.
- Note: Homebrew tools (yt-dlp, ffmpeg) live in /opt/homebrew/bin, which isn't on PATH in Claude's shell, so prefix commands with `export PATH=/opt/homebrew/bin:$PATH`.
