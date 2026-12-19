# music-video setup: a private Python for the toolkit in <skill>/.venv, and the Vision mask tool in <skill>/bin.
#   bash setup.sh            (run from anywhere; no chmod needed)
# Needs uv (https://docs.astral.sh/uv/), ffmpeg (brew install ffmpeg) and the Xcode command-line tools (swiftc).
# Models download on first use: see references/toolkit.md for which ones and where they live.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$here"

command -v uv >/dev/null || { echo "uv not found: brew install uv  (or see https://docs.astral.sh/uv/)"; exit 1; }
command -v ffmpeg >/dev/null || echo "warning: ffmpeg not found (brew install ffmpeg); listening, encoding and windows need it"

if [ ! -x .venv/bin/python ]; then
  uv venv --python 3.11 .venv
fi
uv pip install --python .venv/bin/python -r requirements.txt

# person_masks: Apple Vision person + subject masks for the dance reference (scripts/dance). Runs on this Mac only.
mkdir -p bin
if command -v swiftc >/dev/null; then
  [ bin/person_masks -nt scripts/dance/person_masks.swift ] || swiftc -O scripts/dance/person_masks.swift -o bin/person_masks
else
  echo "warning: swiftc not found (xcode-select --install); the dance reference masks need it"
fi

.venv/bin/python scripts/sf.py doctor
echo
echo "Ready. Run commands as: $here/.venv/bin/python $here/scripts/sf.py <command> ..."
