# My Progress Log

My ideas, questions and decisions, and what came of them. It's the record of *my* thinking on the project. The concepts themselves are in `journal.md`.

Format: **what I said/asked → what we did → what happened → what I learned.**

---

## 2026-12-02: Setup + first tab
- **Asked how a venv works** and for a sketch → understood that activating = putting `.venv/bin` first on PATH.
- **Picked Happy Birthday** as the first test (I'd been playing ~6 weeks, so I needed a song I could check by ear).
- **Realized Basic Pitch only gives *what* note, not *where*** ("it can only sum up what note it is rather than where the note was played from?"). That's the core problem of the whole project.
- **Asked whether DP = "a model that finds the most likely place for the next note"** → learned it plans the whole song at once (not greedy), and it's an algorithm, not a learned model.

## 2026-12-03: The DP and the cost function
- **Argued string changes are harder than fret jumps** → pushback: for most players fret jumps (position shifts) are harder, but for a beginner string accuracy really is hard. → Led to the idea of **skill-level-dependent costs** ("beginner mode").
  - Outcome later (12-13): data from experienced players says crossing strings barely matters (best weight 0.25-0.39 vs 1.0+ for jumps). My beginner intuition was real for me, not for them.
- **Asked if tabs online are made by "easiest to reach"** → mostly, but also tone, matching the original, open strings, technique.
- **Asked if the same note on different strings sounds different, and worried that mics/video settings would hide it** → learned timbre, overtones, inharmonicity, and **domain shift** (my mic concern is a real ML problem).
- **Wanted to visually see what the DP was doing** → `viz.py`.
- **Asked if the DP is ML and if it could be a NN** → learned search vs learning, and three levels (learn weights → NN cost → end-to-end).
- **Asked why we needed to finish the hand-built cost before tuning** → got it: "a good formula before tuning the weights" = feature engineering before fitting.
- **Asked whether training needs clips from the same mic** → no; the cost model trains on tab files (no audio), and audio models need *varied* mics.
- **Goal stated: paste a YouTube link, get a tab** → built the one-command pipeline.

## 2026-12-11: Testing for real
- **"Don't we need more test songs? What if the data is skewed?"** → built the GuitarSet evaluation (300 recordings, 53k notes). It showed the DP at 52%, not the "great" it looked like on 3 songs.

## 2026-12-12/13: Features, learning, and big ideas
- **Proposed video hand tracking** to see where the hand actually is, because tweaking taxes "can't get us too far" → added as Phase 2.75. Key insight: video only needs a *rough* region, then the pitch decides the exact spot.
- **Proposed skipping fretboard detection: just track which way the fretting hand moves (handedness tells which hand)** → refined into relative hand motion, calibrated by "anchor" notes that have only one possible position.
- **Proposed the hand reach window: "if my pointer finger is on a note, that gives a range my hand can reach"** → implemented as `REACH`. **Biggest solo gain of any change: 45% → 53%.**
- **Noticed same-pitch positions are more spread out than I thought** (from the fretboard chart).
- **Worried about noise and overfitting to 300 videos** → learned it's really *5 players*, built leave-one-player-out cross-validation. Honest DP score: 71.4% ± 7.5%.
- **Pushed for a neural net instead of hoping features help** → BiLSTM: **76.9% ± 2.6%**, beating the hand-built DP and much more consistent across players.
- **Asked whether Basic Pitch's errors are a dead end** → no: tune its settings, clean up its output, Demucs, fine-tuning, and measure stage 1 on GuitarSet audio.
- **Decided:** the architecture is modular (hand features or NN, plus video as an extra cost), so we don't need max accuracy before starting video.
- **Asked how the NN runs so fast, and whether the BiLSTM knows what pitch (Hz) was played** → yes: every note's input includes its pitch (MIDI number = Hz on a log scale) and the fret it would need on each string. It's fast because it's tiny (149k numbers vs billions in a chatbot) and the data is small (54k notes as lists of numbers, no audio). Found a real gap: it sees the neighbouring *pitches* but not the *strings it picked* for them, so its choices can disagree with each other. That's exactly what the NN + DP hybrid fixes.
- **Said the Hz should cut out every option that wasn't played, since the goal is listening, not guessing** → it already does: the pitch narrows ~126 fretboard spots to the 1–5 that make that exact Hz (the mask in neural.py, `positions()` in tab.py). The models only choose among those. The leftover choice is the real hard part: same Hz, different string.
- **Said go on the NN + DP hybrid** → GuitarSet labels: 76.9% → **79.8%**, always playable. But on our 2 real YouTube clips it looked worse than the hand-built DP. Lesson: a score on clean data isn't a score on the real product. The NN is opt-in (`--nn`) until it wins on real audio.
- **Pointed out: same Hz from a different spot sounds (almost) the same, so tabs don't have to match the original exactly. Easy tabs that sound like the song are fine** → a real product decision: the goal can be "right notes + easy to play" instead of "copy the original guitarist". That makes stage 1 (hearing the right notes) matter more than stage 2, and favours the hand-built DP, which already minimises effort.
- **Said go on measuring Basic Pitch** → on GuitarSet mic audio it hears 67.5% of real notes and 84% of what it hears is real. End-to-end the hybrid gets 50.6% of all notes fully right. **Stage 1 is the bottleneck**, so that's where to work next (it fits my "sounds right matters most" point).
- **Said "continue making progress"** → tuned Basic Pitch's own settings on GuitarSet audio. The big find: its default drops notes shorter than 128 ms, which kills fast solo notes. Recall 67.5% → 75.3%; end-to-end DP 45.6% → 50.0%, hybrid 50.6% → 56.1%.
- **Asked whether my input actually matters or if Claude could build it alone** → Claude can write the code, but my calls changed the project: reach window, the overfitting worry → cross-validation, "easy tabs" product goal. My job: decide what the product is for, play-test tabs, record test videos, understand it well enough to defend it in interviews.
- **Said ready for ghost-note cleanup** → sorted the 9,923 fake notes by cause, then checked what each rule would wrongly delete. The overtone rule deletes as many real octaves as fakes. No rule added. Lesson: count what a filter wrongly removes, not just what it catches.
- **Decided: my only goal is making the model as accurate as possible** → first checked whether our tests were honest. Found the NN had partly memorized songs (all players play the same 30): strict test NN 76.9% → 70.9%, hybrid 79.8% → 76.5%.
- **Said "find a bunch of datasets and combine them"** → right instinct: the data is the limit. Found DadaGP (26k tabs), SynthTab (~13k hours synthesized audio + tabs), GAPS (14 h classical), EGDB (electric). Plan: cheapest wins first (try better existing listeners), request DadaGP for the NN.
- **Asked for papers to be reviewed** → research agent wrote `docs/literature.md`. Biggest finding: Basic Pitch itself trained on GuitarSet, so our Basic Pitch scores were flattered.
- **Said "keep working all night, run experiments and learn from them"** → overnight log in `docs/night_plan.md` and the journal. Highlights:
  - Guitar-TECHS (new player, songs, electric guitar): everything drops. Our models learned GuitarSet's habits.
  - High-fret penalty: Sweet Child riff 0/16 → 16/16, better on all 3 test sets.
  - Error analysis: 90% of mistakes are one string off, 79% too low on the neck → removed the height cost → DP GuitarSet 77.2%.
  - My week-1 idea (same note sounds different on different strings) works: timbre gives DP 76% → 87% on GuitarSet. But it learned GuitarSet's one guitar: only +2 on a new guitar, and it hurt the YouTube clips → opt-in until trained on many guitars.
  - Later that night: YourMT3+ (the "better listener" I asked about) won big on acoustic (F1 86.5 vs 77.4) and
    made the best pipeline: YourMT3+ → DP × timbre = 73.7% end-to-end (Basic Pitch → DP: 52.1%). But it lost
    badly on one electric dataset. Lesson: the best model on paper still has to be tested on audio like mine.
  - "Combine a bunch of datasets" (my idea from earlier) worked for timbre: each new guitar/amp added
    (Guitar-TECHS, EGDB clean/Marshall/Mesa) made it better on guitars it never heard. A 4th similar tone added
    nothing → variety matters more than amount.
  - Biggest open problem: no labeled audio that sounds like a YouTube cover → I should record myself playing
    known tabs (also needed for the video idea).

## 2026-12-14: Scope decision
- I said: make it acoustic-only. Electric (distortion, amps) is where the listener and timbre fall apart.
- Decided: target = acoustic guitar (solo or with a band via `--separate`). Electric stays "might work, not promised".
- Keep the electric data (EGDB, Guitar-TECHS) in timbre training anyway: more guitars made it generalize better.
- Next: phone clips (acoustic, filmed with the neck in view) decide the acoustic defaults (`--best` or not).

- I realized: how do we read tabs? Answer: GuitarSet labels already store string per note (one pickup per string);
  text tabs weren't readable at all. I said: build a tab reader.
- Built `tabparse.py` (text tab -> string+fret, 300/300 GuitarSet round-trip) and `score_clip.py`
  (recording + text tab -> heard / placement / end-to-end, matched by order). Ready for my phone clips.

- Decided (me): the person tells the tool the capo (`--capo N`); the model never guesses it. Audio alone can't tell
  "capo 3" from "same song, 3 semitones higher" (identical pitches). Capo songs are fine to test on.

- I said: use Kenneth Acoustic's videos (clean audio + on-screen tab + clear guitar view). Emailed him for
  permission. Meanwhile Claude read short sections of 4 songs from the on-screen tabs (private test only).
  Result: `--best` 88.7% vs default 77.5% end-to-end on real YouTube covers; first real evidence for `--best`.
- I said: easy songs are fine, it just needs to be a working product. Agreed; still want a few harder ones to
  see where it breaks (24K Magic was the one that showed the difference).

- I asked: does two-pass (quiet notes can't steer) hurt real covers? Swept the cutoff on GuitarSet + Kenneth.
  Result: my guess was wrong; plain was never best. Cutoff 55 best or tied everywhere -> new default.
  Learned: a pattern in 2 songs isn't a conclusion; run the sweep.
- I said: web app next, and I only need it locally for a demo video + GitHub, not published. Built it (FastAPI +
  plain JS), borrowed layout ideas from Klangio + Songsterr, then restyled (rosewood fretboard theme) when I said
  it could look cooler. Added a Record-from-mic button.
- I noticed: no rhythm, the tab is laid out in seconds, not beats. Did it in 3 steps:
  1. Beat This! finds beats: GuitarSet beat F 80.8% (strumming 95.5%, solos 66.2%) vs librosa 49.7%.
  2. Quantizer DP snaps notes to the beat: 95.6% on synthetic songs vs 83.6% nearest-16th; hears swing in jazz.
  3. alphaTab draws a real tab with rhythm stems + standard notation, Guitar Pro export.
  Learned: when there's no answer key (GuitarSet has no written rhythm), build a synthetic test with a known
  answer, sized by measurements from real data, plus a real-data sanity check.
- Asked about Claude Duet: a planning/reminder app, not a coding tool. Building stays in Claude Code.

- Dec 24: first real test on my own playing (strumming video): worked great. Then I said: my fingerpicking video
  cut off the top of the neck, so let me type where my hand started. Built it as a DP cost; on Kenneth's 9 songs
  Fast 69.9 -> 84.6%, Best 78.7 -> 84.6%, about what the camera gave. Learned: a cheap human hint can replace
  an expensive sensor when it carries the same information.

---

## Things I'm still fuzzy on (revisit)
- How the DP's "state" works (why it had to include hand position)
- The difference between the training/validation/test split and cross-validation
- How an LSTM actually reads a sequence
- Training loop: forward pass → loss → backprop → optimizer step, and what an epoch is
- Saving a trained model to a file and loading it back (done: `models/stringnet.pt`; how state_dict works)
- Precision vs recall vs F1
- Leakage through shared songs, not just shared players
- Timbre / overtones / inharmonicity: why thick and thin strings sound different at the same pitch
- Why a gain on one guitar or dataset doesn't carry over to another (domain shift)
- Transformers for transcription (YourMT3+): how audio becomes a sequence of note "tokens"
- Source separation (Demucs): how a model splits a mix into instruments
- Basic Pitch's two grids (sounding vs starting) and what the thresholds do
- Sequence alignment (longest common subsequence): matching two note lists with no timing
- Why −log(probability) turns "most likely" into "cheapest"
- Beat tracking vs quantization: finding the pulse vs snapping notes onto it
- Why a finer rhythm grid scores worse (it explains every wobble as a weird rhythm)

- **Me (Dec 24):** compared the app's tab with a tutorial video's on-screen tab, "sounds like it's hallucinating notes".
  → Scored it: Fast 32%, Best 82%, Best + hand hint at fret 0 94%. Fast's junk notes dragged the whole tab to frets
  7-10 (height cost didn't fix it). Extra notes: ringing chord notes re-detected + slaps heard as bass notes.
  → Learned: always try the hand hint; next fix could be a "was this note really plucked again?" check.

- **Me (Dec 30):** "make the web app look pretty", then "it all looks like slop", then "make the guitar a 3D object".
  → Threw away 8 style mockups and kept my simple layout. Built a 3D blue-burst guitar on an oak wall in window light, a
  real wood fretboard, a hidden "Hi :)" and a puakenikeni page. Tried a dark blue wall, went back to oak. The example is no longer behind a button: you scroll down to it, and your own tab lands in the same spot.
  → Learned: real objects, real photos and a few hidden details beat a named "style". Pick from pictures, not descriptions.

- **Me (Dec 30):** "should I make this a website or just leave it for download?"
  → Both: a free demo site anyone can click, and the download for making tabs. Built the demo from the app's own page.
  → Learned: a static site is only files, so it's free to host. Running models needs a server, which costs money.

- **Me (Dec 30):** "the demo songs gotta be something more impressive the model can do, and show the original playing and our tabs."
  → Swapped Greensleeves (typed in by hand) for three real GuitarSet recordings. The page shows the player's hand above
  ours and flips between the recording and our tab mid-song. Same string and fret: jazz solo 86%, funk solo 90%, ballad 87%.
  All 100 test clips average 76%, and the page says so.
  → Learned: showing the real answer next to ours is more convincing than any score, and picked examples need the average next to them.
