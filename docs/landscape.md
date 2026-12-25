# What already exists (Dec 25, 2026) and what we take from it

Researched from product pages, reviews and papers (one pass; vendor claims are unverified, prices change).

## Commercial apps

| App | What it does | Weak spot / note | Idea to borrow |
|---|---|---|---|
| **Klangio Guitar2Tabs** | Upload / YouTube / record -> tab; fingerpicking vs strumming modes; Guitar Pro export; edit mode | App Store says guitar recordings only; ~$15/mo | **Edit mode** (fix a note in 2 clicks) |
| **Songsterr AI** | YouTube link -> guitar, bass, drum tabs on top of a 1M human-tab library | Free = 20 s; misses position shifts (slides when the pitch stays) per Heise; some songs fail | Full-song input; the tab-player look |
| **audio2guitar, Tabtify, AnthemScore, ToMIDI** | Audio -> tab, various prices | Full mixes are everyone's weak spot ("bass, drums, vocals add notes") | Separate first |
| **Moises** | Stem separation; chord finder with **3 difficulty levels**; capo mode that keeps the key; mute the guitar and play along | Chords, not tabs | **Difficulty levels, play along with the song minus the guitar** |
| **Chordify** | Chords synced to YouTube, animated chord diagrams | Chords only | Synced chord diagrams (we have the live fretboard) |
| **GuitarTuna Play / Yousician** | Simplified vs faithful song versions; listens to you play | Their own catalogue | **Easy vs faithful versions; feedback on your playing** |

## Open source and research

- **gtrsnipe** (GitHub): Demucs -> Basic Pitch -> ASCII tab. Same pipeline as our Phase 1; marked "fledgling".
- **Robotaba** (McGill): transcription + A* search for fingering (our DP is the same idea, Viterbi instead of A*).
- **Fretwork** (UC Berkeley MIDS capstone, summer 2026): "AI tabs that guitarists say don't make sense" -> CAGED
  boxes + a cost for distance moved on the fretboard. Same problem and fix as our DP + reach window. Good sign
  we picked the right problem; we're ahead on measured results (hand hint, timbre, video).
- **TART** (arXiv 2510.02597, 2025): technique-aware audio -> tab (slides, bends, hammer-ons).
- **Guitab** (Hugging Face): solo fingerstyle recording -> Guitar Pro.
- **Song2Guitar** (ISMIR 2017): **difficulty-aware solo guitar covers of pop songs straight from the audio.** This
  is the "turn any song into something you can play" idea, already shown to work in research. Read it first.
- Chen et al. 2020: Transformer-XL composes fingerstyle tabs (melody + bass + chords + rhythm at once).
  McVicar et al. 2014: rhythm guitar tabs from chords. Hori et al.: lead sheet -> guitar arrangement as an HMM.
- Difficulty simplification is mostly studied for piano (2025); the blocker is data: few pieces with an easy AND
  a hard version.

## What nobody else does (our edge)
1. **Hand position from the player or the video** (hint: Kenneth 69.9 -> 84.6%; video: 69 -> 86%).
2. **Timbre** picks the string by how the note sounds.
3. **Score yourself against a real tab**, every note colored. Measured, honest accuracy numbers.
4. Free and local.

## The plan (filter: only what makes the tab better for learning niche songs; decided with me Dec 25)
Build, in order:
1. **Any song in**: Demucs 6-stem guitar track -> Best. (my insight: niche songs have no covers)
2. **Difficulty slider** (Moises levels, Yousician easy/faithful, Song2Guitar): Easy = chord shapes in open
   position; Medium = melody + bass; Faithful = everything we hear. Our DP does it with costs.
3. **Edit mode** (Klangio): click a note to move or delete it, then export.

Maybe, after seeing step 1 on my songs:
- **Arrangement mode** (Song2Guitar, Chen 2020): only if my niche songs have little or no guitar.
- **Play along with the guitar muted** (Moises): cheap once we have stems; for practice or the demo, not accuracy.

Skip: practice feedback (the scorer covers it), synced chords (live fretboard does it), technique marks.
