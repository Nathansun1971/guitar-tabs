# Showcase kit: Guitar Tab Generator

Everything for the project page on my site. Pick the length you need; every number here comes from
`docs/journal.md` and can be re-run with the scripts in `tools/`.

Files in this folder:
- `pipeline.svg`: how it works, one picture (scales to any size)
- `home.jpg`: the landing screen
- `player-vs-tab.gif`: the player's fingers above our tab, on a real jazz solo (GuitarSet, CC BY 4.0: credit it)
- `scored.jpg`: timeline view with every note graded, on a funk solo (GuitarSet, CC BY 4.0: credit it)
- `four-places.jpg`: one note, four places to play it

Repo: https://github.com/Nathansun1971/guitar-tabs

---

## Title + one-liner

**Guitar Tab Generator**
Turn any guitar recording into a tab you can actually play.

## Card blurb (~40 words)

Paste a YouTube link or record yourself, and it writes the guitar tab: which notes, which string and fret,
and the rhythm. A dynamic-programming optimizer picks the fingering a real hand would use. 79% of notes come
out exactly right on real YouTube covers.

## Tags

Python · PyTorch · Dynamic programming (Viterbi) · Audio ML · Music transcription · MediaPipe · FastAPI ·
JavaScript · Web Audio · alphaTab

## Key numbers (for a stats row)

- **79%** of notes heard AND placed on the exact string + fret, on 9 real YouTube covers (286 notes), checked
  against the players' own tabs. **86%** with video hand tracking.
- **52% → 74%** end-to-end on unseen GuitarSet recordings (baseline → final pipeline).
- **76% → 87%** of notes put on the player's actual string + fret when the notes are known, after adding a
  timbre model that hears which string was played (tested on new players and new songs).

---

## Case study (full page)

### The problem
I started guitar in October 2026 and kept running into songs with no tabs online: niche covers, small artists.
Turning a recording into tab by ear is slow, and it's hard in a specific way. Hearing the note isn't enough.
A G3 can be played in four places on the neck that all sound the same, so a tab has to answer **where**, not
just **what**. Apps that do this exist (Klangio, Songsterr AI), but they're paid or capped, and AI tabs are
known for fingerings that don't make sense to a guitarist. The fingering is the part I focused on.

### What it does
Give it a YouTube link, an upload, or a recording from your mic. About a minute later you get:
- a real tab with rhythm (8ths, 16ths, triplets), chord names, and hammer-on/pull-off marks
- playback of the original recording with a cursor following along, or a synth playing the tab, with
  slow-down and loop for practice
- a live fretboard that lights up the notes as they play
- downloads as Guitar Pro (opens in MuseScore/TuxGuitar) or PDF
- a "Full song" mode that pulls the guitar out of a band recording first

### How it works
![pipeline](pipeline.svg)

1. **Listen.** A pretrained transcription model (YourMT3+) turns audio into notes. I compared it against
   Spotify's Basic Pitch on held-out recordings and switched: note F1 86.5% vs 77.4%.
2. **Hear the string.** Thick and thin strings sound slightly different even on the same pitch. I trained a
   small neural network on each note's overtone pattern and decay to guess the string.
3. **Optimize the fingering (the core).** Every note has several possible (string, fret) spots, so a song has
   millions of possible fingerings. I framed it as a shortest-path problem: each move costs something (fret
   jumps, crossing strings, stretching, very high frets), plus the timbre model's opinion. A Viterbi dynamic
   program finds the cheapest path through the whole song in one pass. The state is the hand position, not
   just the last note, and chords must be holdable with four fingers.
4. **Rhythm.** A beat tracker finds the pulse; a second DP snaps notes to a musical grid, trading off timing
   error against notation complexity.
5. **Optional hints.** Video hand tracking (MediaPipe) or a typed "my hand stays near fret 5" become extra
   costs in the same optimizer, no retraining needed.

### Measuring it
Every change had to beat the numbers or it got reverted.
- **GuitarSet** (360 labeled recordings; one player kept untouched as a final test set): end-to-end, notes
  heard and placed on the right string + fret, went from 52% (baseline) to 74%.
- **Real YouTube covers** (9 songs, 286 notes, scored against the creators' on-screen tabs): 79%, and 86%
  with video hand tracking.
- **Beat tracking:** 81% beat F-score vs 50% for the standard librosa tracker.

### What didn't work (and what it taught me)
- **Learning the cost weights from human tabs** (structured perceptron) failed. Humans don't play the
  "cheapest" path: they jump more and play higher than any effort model predicts. Lesson: the features were
  the bottleneck, not the weights. That led to the timbre model, the biggest single gain.
- **A neural net that picks the string directly** looked great (77%) until I noticed every GuitarSet player
  plays the same 30 songs. Held out by song as well as player, it dropped to 71%. I now evaluate that way.
- **Rules to delete ghost notes** deleted as many real notes as fake ones. Real octaves look like overtones.
  A better listener beat any rule.

### What I'd do next
A difficulty slider (simplified chord-shape tabs for beginners), an edit mode to fix notes by hand, and
training the string model on more guitars.

---

## Resume bullets

- Built an end-to-end guitar transcription system (audio → playable tab) in Python; framed string/fret
  assignment as a Viterbi shortest-path problem with a learned timbre cost, reaching 79% exact-position
  accuracy on real YouTube covers.
- Raised end-to-end accuracy on held-out GuitarSet recordings from 52% to 74% by benchmarking transcription
  models and adding a PyTorch string classifier on overtone features (string accuracy 76% → 87%).
- Shipped a FastAPI + JavaScript web app with synchronized playback, rhythm notation, chord recognition and
  Guitar Pro/PDF export; added MediaPipe hand tracking as an optional optimizer cost (+7 points).

## 45-second demo video shot list

1. (0-5 s) **You, playing.** Phone on a stand, the whole neck in view. Play a riff you know well.
2. (5-10 s) The app: drop that same clip in and press Make tab. Cut the wait.
3. (10-25 s) The tab appears. Press play: your video, the sheet and the fretboard move together.
4. (25-32 s) Slow it to 50%.
5. (32-42 s) **You again**, reading the tab off the screen and playing it. This is the shot people remember.
6. (42-45 s) End on the guitar page with the repo link.

Film sideways (landscape), in window light, with no other music playing. Screen record on a Mac: Cmd+Shift+5.
Use your own playing or a public-domain song, not someone else's recording.
Save the finished video as `web/demo/demo.mp4`, then run `python3 tools/build_demo.py`: it lands above the example.
