#!/usr/bin/env bash
# One-time setup: builds the Python environments and downloads the models (~4 GB, 10-20 minutes).
# Works on macOS (Apple Silicon) and Linux. Windows: use WSL.
set -euo pipefail
cd "$(dirname "$0")"

say() { printf "\n\033[1;33m==> %s\033[0m\n" "$1"; }

PY=${PYTHON:-python3.11}
MAIN=requirements/main.txt
HELP="Mac: brew install python@3.11 ffmpeg yt-dlp"
if [ "$(uname)" = Linux ]; then
  MAIN=requirements/main-linux.txt
  HELP="Ubuntu/Debian: see 'On Linux' in README.md"
  # Linux gets PyTorch with ~4 GB of Nvidia GPU libraries by default. The app runs on the CPU, so take the small build.
  export PIP_EXTRA_INDEX_URL=https://download.pytorch.org/whl/cpu
fi
for tool in "$PY" ffmpeg yt-dlp; do
  command -v "$tool" >/dev/null || { echo "Missing: $tool. $HELP"; exit 1; }
done

make_env() {  # make_env <folder> <requirements file>
  if [ ! -x "$1/bin/python" ]; then "$PY" -m venv "$1"; fi
  "$1/bin/python" -m pip install -q --upgrade pip
  "$1/bin/python" -m pip install -q -r "$2"
}

say "1/5 main app environment (.venv)"
make_env .venv "$MAIN"

# The three models below pin library versions that clash with each other, so each gets its own environment.
say "2/5 YourMT3+ (hears the notes)"
make_env third_party/ymt3-venv requirements/ymt3.txt
third_party/ymt3-venv/bin/python - <<'PYEOF'
from huggingface_hub import snapshot_download
CKPT = "amt/logs/2024/mc13_256_g4_all_v7_mt3f_sqr_rms_moe_wf4_n8k2_silu_rope_rp_b36_nops/checkpoints/last.ckpt"
snapshot_download("mimbres/YourMT3", repo_type="space", revision="5e66c1ea173a8186e0d20432b841d3180cc015b5", local_dir="third_party/YourMT3",
                  allow_patterns=["*.py", "**/*.py", "requirements.txt", CKPT])
PYEOF

say "3/5 Beat This! (finds the beat)"
make_env third_party/beat-venv requirements/beat.txt

say "4/5 Demucs (Full song mode: pulls the guitar out of a band)"
make_env third_party/demucs-venv requirements/demucs.txt

say "5/5 first-run model downloads (Beat This!, Demucs)"
third_party/beat-venv/bin/python -c "from beat_this.inference import File2Beats; File2Beats(checkpoint_path='final0', device='cpu', dbn=False)"
third_party/demucs-venv/bin/python -c "from demucs.pretrained import get_model; get_model('htdemucs_6s')"

say "Done. Start the app with:  ./run.sh"
