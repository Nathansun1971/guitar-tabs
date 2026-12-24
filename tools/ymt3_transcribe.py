"""Run YourMT3+ (YPTF.MoE+Multi, noPS) on wav files -> one CSV of (start_s, midi) per file.

Runs in its own venv (third_party/ymt3-venv) because YourMT3 pins old library versions:
  third_party/ymt3-venv/bin/python tools/ymt3_transcribe.py OUT_DIR file1.wav file2.wav ...
Skips files whose CSV already exists. Model + code: huggingface.co/spaces/mimbres/YourMT3 (Apache-2.0).
"""
import csv
import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "third_party", "YourMT3"))
sys.path[:0] = [ROOT, os.path.join(ROOT, "amt", "src")]

import soundfile
import torch
import torchaudio

out_dir, wavs = os.path.abspath(sys.argv[1]), [os.path.abspath(w) for w in sys.argv[2:]]
todo = [w for w in wavs if not os.path.exists(os.path.join(out_dir, os.path.basename(w)[:-4] + ".csv"))]
if not todo:
    sys.exit()
os.makedirs(out_dir, exist_ok=True)
os.chdir(ROOT)  # its config finds checkpoints at amt/logs/... relative to here
from model_helper import load_model_checkpoint
from utils.audio import slice_padded_array
from utils.note2event import mix_notes
from utils.event2note import merge_zipped_note_events_and_ties_to_notes

args = ["mc13_256_g4_all_v7_mt3f_sqr_rms_moe_wf4_n8k2_silu_rope_rp_b36_nops@last.ckpt", "-p", "2024",
        "-tk", "mc13_full_plus_256", "-dec", "multi-t5", "-nl", "26", "-enc", "perceiver-tf", "-sqr", "1",
        "-ff", "moe", "-wf", "4", "-nmoe", "8", "-kmoe", "2", "-act", "silu", "-epe", "rope", "-rp", "1",
        "-ac", "spec", "-hop", "300", "-atc", "1", "-pr", "32"]
model = load_model_checkpoint(args=args, device="cpu")
cfg = model.audio_cfg

for wav in todo:
    t0 = time.time()
    data, sr = soundfile.read(wav, dtype="float32", always_2d=True)  # newer torchaudio.load needs torchcodec
    audio = torch.from_numpy(data.T).mean(0, keepdim=True)
    audio = torchaudio.functional.resample(audio, sr, cfg["sample_rate"])
    segs = torch.from_numpy(slice_padded_array(audio, cfg["input_frames"], cfg["input_frames"]).astype("float32")).unsqueeze(1)
    with torch.no_grad():
        tokens, _ = model.inference_file(bsz=8, audio_segments=segs)
    starts = [cfg["input_frames"] * i / cfg["sample_rate"] for i in range(segs.shape[0])]
    per_channel = []
    for ch in range(model.task_manager.num_decoding_channels):
        zipped, _, _ = model.task_manager.detokenize_list_batches([a[:, ch, :] for a in tokens], starts, return_events=True)
        per_channel.append(merge_zipped_note_events_and_ties_to_notes(zipped)[0])
    mixed = mix_notes(per_channel)
    notes = [n for n in mixed if not n.is_drum]
    with open(os.path.join(out_dir, os.path.basename(wav)[:-4] + ".csv"), "w", newline="") as f:
        csv.writer(f).writerows(sorted((round(n.onset, 4), n.pitch, n.program) for n in notes))
    # drums go to their own file (pitch = General MIDI drum key: 36 kick, 38 snare, 42 hi-hat, ...): on a guitar
    # recording these are slaps / taps on the body (percussion.py)
    with open(os.path.join(out_dir, os.path.basename(wav)[:-4] + "_drums.csv"), "w", newline="") as f:
        csv.writer(f).writerows(sorted((round(n.onset, 4), n.pitch) for n in mixed if n.is_drum))
    print(f"{os.path.basename(wav)}: {len(notes)} notes in {time.time() - t0:.1f}s", flush=True)
