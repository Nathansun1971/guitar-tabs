# Guitar Tab Generator

### Drop in a guitar recording and get tab you can actually play

By **Nathan Sun** · [How it works](#how-it-works) · [Results](#how-good-is-it) · [Install](#install)

![The app: drop in a recording on the left, a blue guitar you can spin on the right](showcase/home.jpg)

I started guitar in October 2026 and kept finding songs with no tab online. So I built an app that listens to a
recording and writes the tab: the notes, which string and fret to play them on, the rhythm and the chord names.

## Watch it follow a real solo

![Two fretboards playing a jazz solo: the player's fingers on top, the app's tab below](showcase/player-vs-tab.gif)

The top fretboard is what the guitarist really played. The bottom one is what the app worked out from the sound alone.
Green means it picked the exact same spot. The models never trained on this song.

## Hearing the note is only half the job

![One G note shown in four places on the fretboard](showcase/four-places.jpg)

These four spots all play the same G. A tab has to say **which one**, and a bad choice makes a song miserable to play.
That choice is the heart of this project.

## How it works

1. **It listens.** A music model (YourMT3+) turns the recording into notes and times.
2. **It guesses the string.** Thick and thin strings sound a little different on the same note. I trained a small neural network to hear that.
3. **It plans your hand.** Every jump, stretch and string change costs points. Dynamic programming looks at the whole song at once and finds the cheapest path.
4. **It finds the beat.** Notes snap to the rhythm, so you get a real sheet with chord names, hammer-ons and strum arrows.

The details, the command line and every experiment are in [`docs/details.md`](docs/details.md).

## How good is it?

**79% of notes land on the exact string and fret** on 9 real YouTube covers, checked against the players' own tabs.
In an experiment that isn't in the app yet, a camera watching the player's hand raised that to 86%.

![The app's tab for a funk solo, with green, red and gray notes](showcase/scored.jpg)

Paste in a real tab and the app grades itself like this. Green is the same spot, red is the right note in a different
spot, and gray is a note the player never played. This solo scored 90%, which is one of the better ones.

Across a test set of recordings it never trained on, the first version averaged 52%. Now it averages 74%.

## What you can do with it

- Use a YouTube link, a file, an iPhone video or your microphone
- Switch between the recording and the tab, slow it down and loop a line
- Pull the guitar out of a full band recording first
- Download the tab as Guitar Pro, PDF or text

## Install

You need a Mac or Linux computer (on Windows, use [WSL](https://learn.microsoft.com/windows/wsl/install) and follow
the Linux steps), about 10 GB of free disk space, and 10-20 minutes for the downloads.

**1. Get the tools it needs**

On a Mac, with [Homebrew](https://brew.sh):

```
brew install git python@3.11 ffmpeg yt-dlp
```

<details>
<summary>On Linux (Ubuntu/Debian)</summary>

```
sudo apt install git curl ffmpeg
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Open a new terminal, then:

```
uv python install 3.11
uv tool install yt-dlp
```

</details>

**2. Download the app and set it up** (one time)

```
git clone https://github.com/Nathansun1971/guitar-tabs.git
cd guitar-tabs
./setup.sh
```

**3. Start it**

```
./run.sh
```

Your browser opens http://127.0.0.1:8000. Scroll down there for a built-in example. Press Ctrl+C in the terminal to
stop the app. Everything runs on your own computer: no account, no cloud AI. A 30 s clip takes about a minute on an M-series Mac.

<details>
<summary>Update to the latest version</summary>

```
git pull
./setup.sh
```

This takes a couple of minutes when the models are already downloaded.

</details>

<details>
<summary>Something went wrong?</summary>

- **`Missing: ...` from setup.sh:** a tool from step 1 isn't installed, or the terminal was open before you installed
  it. Open a new terminal and try again.
- **Setup stopped halfway:** run `./setup.sh` again. It keeps what's already done.
- **A YouTube link stopped working:** YouTube changes often, so update yt-dlp (`brew upgrade yt-dlp`, or
  `uv tool upgrade yt-dlp` on Linux). Uploading a file always works.
- **`address already in use`:** the app is already running in another terminal. Use that one, or stop it with Ctrl+C.

</details>

## What's next

- A difficulty slider, so beginners get an easier version of the same song
- An edit mode for fixing notes by hand
- Slides and harmonics (my first slide detector didn't work)

I wrote down what I learned at every step, including what failed, in [`docs/journal.md`](docs/journal.md).

## Credits

Built on open models and libraries, each under its own license:
[YourMT3+](https://huggingface.co/spaces/mimbres/YourMT3) (note transcription, Apache-2.0),
[Demucs](https://github.com/facebookresearch/demucs) (source separation, MIT),
[Beat This!](https://github.com/CPJKU/beat_this) (beat tracking, MIT),
[Basic Pitch](https://github.com/spotify/basic-pitch) (fast listener, Apache-2.0),
[alphaTab](https://www.alphatab.net) (tab rendering + player, MPL-2.0),
[MediaPipe](https://developers.google.com/mediapipe) (hand tracking experiments).
Training and test data: [GuitarSet](https://guitarset.weebly.com) (CC BY 4.0; also the recordings in the pictures above), EGDB, Guitar-TECHS.
The fingering optimizer, timbre model, rhythm quantizer, chord namer, technique detection, evaluation and
web app are this project's own work. Code was written with an AI pair programmer (Claude Code); the approach,
experiments and decisions are mine. License: MIT (see `LICENSE`).
