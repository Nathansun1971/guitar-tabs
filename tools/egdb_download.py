"""Download EGDB folders (electric guitar, per-string MIDI labels) from its public Google Drive.
  third_party/demucs-venv/bin/python tools/egdb_download.py audio_label audio_DI audio_Marshall
Source: https://ss12f32v.github.io/Guitar-Transcription/ (Chen et al., ICASSP 2022). No license stated: research use."""
import os
import sys
import gdown

FOLDER = "https://drive.google.com/drive/folders/1h9DrB4dk4QstgjNaHh7lL7IMeKdYw82_"
from concurrent.futures import ThreadPoolExecutor


def fetch(f):
    out = os.path.join("data/egdb", f.path)
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        try:
            gdown.download(id=f.id, output=out + ".part", quiet=True)
            os.rename(out + ".part", out)  # a half-downloaded file never looks finished
        except Exception as e:  # Drive rate-limits big folders: skip, rerun the script later to fill gaps
            print(f"skipped {f.path}: {type(e).__name__}", flush=True)


files = gdown.download_folder(FOLDER, skip_download=True, quiet=True)
for d in sys.argv[1:]:  # one folder at a time, in the order given, 2 files in parallel
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(fetch, [f for f in files if f.path.split("/")[0] == d]))
    print(d, "done", flush=True)
for d in sys.argv[1:]:
    print(d, len(os.listdir(os.path.join("data/egdb", d))), flush=True)
