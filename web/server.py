"""Local web app around the pipeline (runs on your Mac only, nothing is published).

    .venv/bin/python web/server.py      then open http://127.0.0.1:8000

POST /api/transcribe  audio file or YouTube link (+ capo, start/end, quality) -> notes with string+fret
POST /api/score       our notes + the real tab as text -> heard/placement/end-to-end/precision + per-note colors
GET  /api/audio/<id>  the clip we transcribed, for playback in the page
"""
import json
import os
import statistics
import subprocess
import sys
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)  # the pipeline uses paths relative to the project folder
os.environ["PATH"] = "/opt/homebrew/bin:" + os.environ.get("PATH", "")  # yt-dlp, ffmpeg

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import notation
import percussion
import chords
import layers
import rhythm
import tab
from score_clip import align, flatten_tab
from tabparse import capo_of, parse

app = FastAPI()


@app.middleware("http")
async def no_cache(request, call_next):
    # the browser must always fetch fresh page files: a cached old app.js once broke the Make tab button
    response = await call_next(request)
    if not request.url.path.startswith("/api/audio"):
        response.headers["Cache-Control"] = "no-store"
    return response
BEAT_PY = "third_party/beat-venv/bin/python"  # Beat This! lives in its own venv (its torchaudio)


def find_beats(wav):
    """Beat This! on the clip -> (beats, downbeats) in seconds, cached in audio/beats. ([], []) if unavailable."""
    out = os.path.join("audio/beats", os.path.splitext(os.path.basename(wav))[0] + ".json")
    if not os.path.exists(out) and os.path.exists(BEAT_PY):
        subprocess.run([BEAT_PY, "tools/beat_this_run.py", "audio/beats", wav], capture_output=True)
    if not os.path.exists(out):
        return [], []
    b = json.load(open(out))
    return b["beats"], b["downbeats"]

UPLOADS = "audio/uploads"
CLIPS = {}  # clip id -> wav path (lives until the server restarts)
VIDEOS = {}  # clip id -> small mp4 of an uploaded video, cut like the audio


def has_video(path):
    """True if the file has a real video track (not just cover art in an audio file)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,nb_frames",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    info = r.stdout.strip()
    return bool(info) and not info.startswith(("mjpeg", "png"))


def title_of(file, url):
    if file is not None and file.filename:
        name = os.path.splitext(file.filename)[0]
        return "Mic recording" if name == "recording" else name.replace("_", " ")
    return "YouTube clip"


@app.post("/api/transcribe")
def transcribe(file: UploadFile | None = File(None), url: str = Form(""), capo: int = Form(0),
               start: str = Form(""), end: str = Form(""), quality: str = Form("best"),
               hint_fret: str = Form(""), hint_whole: bool = Form(False), percussive: bool = Form(False),
               full_song: bool = Form(False)):
    # a plain def (not async): FastAPI runs it in a worker thread, so a slow transcription doesn't freeze the server
    if file is not None and file.filename:
        os.makedirs(UPLOADS, exist_ok=True)
        cid = uuid.uuid4().hex[:10]
        raw = os.path.join(UPLOADS, cid + "_upload" + os.path.splitext(file.filename)[1].lower())
        with open(raw, "wb") as f:
            f.write(file.file.read())
        source = os.path.join(UPLOADS, cid + ".wav")  # phone formats (.m4a, .mov) -> wav once
        # -map 0:a:0 = the first audio track. iPhone videos can also carry a spatial-audio track (Apple APAC) that
        # ffmpeg can't decode, and ffmpeg would pick it by default because it has more channels.
        if subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", raw, "-map", "0:a:0", "-ac", "1", source]).returncode:
            raise HTTPException(400, "Couldn't read that file as audio.")
        raw_video = raw if has_video(raw) else None
    elif url.strip():
        if not url.strip().startswith(("http://", "https://")):
            raise HTTPException(400, "That doesn't look like a link (it should start with https://).")
        source = url.strip()
    else:
        raise HTTPException(400, "Give an audio file or a YouTube link.")
    if not (file is not None and file.filename):
        cid, raw_video = uuid.uuid4().hex[:10], None
    try:
        s = tab.seconds(start) if start.strip() else 0
        e = tab.seconds(end) if end.strip() else None
    except ValueError:
        raise HTTPException(400, "Start/End should look like 0:30 or 30.")
    if e is not None and e <= s:
        raise HTTPException(400, "End must be after start.")
    try:
        wav = tab.get_audio(source, s, None if e is None else e - s)
    except subprocess.CalledProcessError:
        raise HTTPException(400, "Couldn't download or read that audio.")
    best = quality == "best"
    hint = None
    if hint_fret.strip():
        if not hint_fret.strip().isdigit() or int(hint_fret) > 20:
            raise HTTPException(400, "Hand position should be a fret number from 0 to 20.")
        hint = (int(hint_fret), None if hint_whole else tab.HINT_SECONDS)  # capo-relative, like the tab
    # the video for the page: small H.264 mp4 (any browser plays it), cut like the audio so times line up.
    # Runs at the same time as the transcription.
    video_job = None
    if raw_video:
        video_out = os.path.join(UPLOADS, cid + "_web.mp4")
        video_job = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(s), "-i", raw_video]
                                     + (["-t", str(e - s)] if e is not None else [])
                                     + ["-map", "0:v:0", "-map", "0:a:0", "-vf", "scale=-2:540", "-c:v", "libx264",
                                        "-preset", "veryfast", "-crf", "28", "-c:a", "aac", "-movflags", "+faststart",
                                        video_out])
    notes, spots = tab.make_tab(wav, listener="ymt3" if best else "basic-pitch", timbre=best, capo=capo, hint=hint,
                                separate=full_song)  # full song: pull the guitar out of the band first (Demucs)
    beats, downbeats = find_beats(wav)
    all_beats, beats = beats, rhythm.fold_tempo(beats, downbeats)  # 214 BPM -> 107: tracker counted eighths
    hits = []
    if percussive:  # the player says there are slaps: find them, drop "notes" that were really a slap
        hits, fake = percussion.find_hits(wav, notes, beats=all_beats)  # on-beat check: every beat the tracker heard
        notes = [n for k, n in enumerate(notes) if k not in fake]
        spots = [sp for k, sp in enumerate(spots) if k not in fake]
    snapped = {}  # note index -> position in beats (from the first beat of beats_used), via rhythm.quantize
    beats_used = beats
    hit_pos = {}
    if len(beats) >= 2 and (notes or hits):
        groups = tab.group_notes(notes)  # a chord = one onset
        onsets = sorted([(notes[g[0]][0], "note", g) for g in groups] + [(t, "hit", h) for h, t in enumerate(hits)],
                        key=lambda x: x[0])
        pos, beats_used, _ = rhythm.quantize([t for t, *_ in onsets], beats)
        for (t, kind, ref), p in zip(onsets, pos):
            if kind == "note":
                for k in ref:
                    snapped[k] = p
            else:
                hit_pos[ref] = p
    bpm = round(60 / statistics.median([b - a for a, b in zip(beats, beats[1:])])) if len(beats) > 2 else None
    leg = tab.legato(notes, spots)  # {i: "h"/"p"}: note i is hammered on / pulled off from note i-1
    ham = lambda i: ("h",) if i + 1 in leg else ()  # alphaTex marks the note the slur starts from
    layer = layers.split_layers(notes)  # "strum" (3+ notes at once) or "line" (single notes in between)
    way = layers.strum_directions(notes, spots, layer)  # {i: "d"/"u"}: down or up strum, from the timing
    strum_at = {snapped[i]: w for i, w in way.items() if i in snapped}
    hit_notes = [(p, s, "x") for p in hit_pos.values() for s in notation.HIT_STRINGS]  # a slap = dead notes "x"
    tex_notes = [(snapped[i], *spots[i]) for i in snapped if spots[i]] + hit_notes
    chord_names = []  # [(position in beats, "Cmaj7")] at each change
    if snapped:
        n_beats = int(max(p for p, *_ in tex_notes)) + 1
        strum = [i for i in snapped if spots[i] and layer[i] == "strum"]
        named_from = strum if len(strum) >= 8 else [i for i in snapped if spots[i]]  # the chords live in the strums
        chord_names = chords.name_chords([(snapped[i], notes[i][1]) for i in named_from],
                                         notation.bars_from(n_beats, beats_used, downbeats))
    # one sheet per part: Both / Strums / Single notes (a part only exists if it has a real share of the notes)
    texes = {}
    for part in ("both", "strum", "line"):
        keep = [(snapped[i], *spots[i], *ham(i)) for i in snapped if spots[i] and part in ("both", layer[i])]
        if keep and (part == "both" or len(keep) >= 0.1 * len(snapped)):
            texes[part] = notation.alphatex(keep + hit_notes, beats_used, downbeats, bpm, capo,
                                            title=title_of(file, url), chords=dict(chord_names), strums=strum_at)
    if len(texes) < 3:  # only one kind of playing: no point offering parts
        texes = {k: v for k, v in texes.items() if k == "both"}
    tex = texes.get("both")
    CLIPS[cid] = wav
    video = None
    if video_job and video_job.wait() == 0:
        VIDEOS[cid] = video_out
        video = f"/api/video/{cid}"
    out = [{"i": i, "t": round(t, 3), "midi": m, "string": sp[0], "fret": sp[1], "layer": layer[i], "legato": leg.get(i), "dir": way.get(i),
            "pos": str(snapped[i]) if i in snapped else None,
            "ts": round(rhythm.to_seconds([snapped[i]], beats_used)[0], 3) if i in snapped else None}
           for i, ((t, m), sp) in enumerate(zip(notes, spots)) if sp is not None]
    out += [{"i": len(notes) + h, "t": round(t, 3), "midi": None, "string": 1, "fret": "x", "hit": True,
             "pos": str(hit_pos[h]) if h in hit_pos else None,
             "ts": round(rhythm.to_seconds([hit_pos[h]], beats_used)[0], 3) if h in hit_pos else None}
            for h, t in enumerate(hits)]
    columns = [[spots[i] for i in g if spots[i]] for g in tab.group_notes(notes)]
    text = "\n\n".join(tab.render(columns[k:k + 32]) for k in range(0, len(columns), 32))
    return {"id": cid, "title": title_of(file, url), "audio": f"/api/audio/{cid}", "capo": capo, "notes": out, "text": text,
            "quality": quality, "full_song": full_song, "beats": beats, "downbeats": downbeats,
            "bpm": bpm, "alphatex": tex, "texes": texes, "video": video, "beats_used": [round(b, 4) for b in beats_used],
            "chords": [{"pos": str(p), "ts": round(rhythm.to_seconds([p], beats_used)[0], 3), "name": n}
                       for p, n in chord_names]}


@app.get("/api/video/{cid}")
def video_file(cid: str):
    if cid not in VIDEOS:
        raise HTTPException(404, "Video not found (server restarted?)")
    return FileResponse(VIDEOS[cid], media_type="video/mp4")


@app.get("/api/audio/{cid}")
def audio(cid: str):
    if cid not in CLIPS:
        raise HTTPException(404, "Clip not found (server restarted?)")
    return FileResponse(CLIPS[cid], media_type="audio/wav")


class ScoreIn(BaseModel):
    notes: list[dict]  # as returned by /api/transcribe (midi is capo-relative)
    tab_text: str
    capo: int = 0


@app.post("/api/score")
def score(body: ScoreIn):
    truth = flatten_tab(parse(body.tab_text))
    if not truth:
        raise HTTPException(400, "Couldn't find a tab in that text (6 lines like e|--0--|).")
    warning = ""
    if capo_of(body.tab_text) and capo_of(body.tab_text) != body.capo:
        warning = f"The tab says capo {capo_of(body.tab_text)} but the tab was made with capo {body.capo}."
    notes = [n for n in body.notes if not n.get("hit")]  # slaps aren't notes; the scorer skips x in tabs too
    # same order as score_clip: playing order, chords low to high
    order = [k for g in tab.group_notes([(n["t"], n["midi"]) for n in notes])
             for k in sorted(g, key=lambda k: notes[k]["midi"])]
    pairs = align([m for m, _ in truth], [notes[k]["midi"] for k in order])
    labels = {notes[k]["i"]: {"status": "extra"} for k in order}
    right = 0
    for ti, oj in pairs:
        n = notes[order[oj]]
        s, f = truth[ti][1]
        ok = (n["string"], n["fret"]) == (s, f)
        right += ok
        labels[n["i"]] = {"status": "right" if ok else "wrong", "expected": [s, f]}
    t = len(truth)
    return {"tab_notes": t, "our_notes": len(notes), "heard": len(pairs) / t,
            "placement": right / max(1, len(pairs)), "end_to_end": right / t,
            "precision": len(pairs) / max(1, len(notes)), "labels": labels, "warning": warning}


app.mount("/", StaticFiles(directory=os.path.join(ROOT, "web", "static"), html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)  # 127.0.0.1 = only this Mac can open it
