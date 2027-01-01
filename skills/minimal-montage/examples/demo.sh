#!/usr/bin/env bash
# One command to see a result before using your own footage:
#   bash skills/minimal-montage/examples/demo.sh [output folder]
# Makes a 6 s test clip (ffmpeg test picture + quiet tone, nothing is downloaded) and edits it with montage.py and the
# ready transcript demo-words.json, so no speech recognition and no key are needed.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL="$(dirname "$HERE")"
OUT="${1:-out/demo}"

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  PY="python3"
  for cand in "$SKILL/.venv/bin/python" "$SKILL/../../.venv/bin/python" "$SKILL/../reel-montage/.venv/bin/python"; do
    if [ -x "$cand" ]; then PY="$cand"; break; fi
  done
fi
command -v ffmpeg >/dev/null || { echo "demo: install ffmpeg first" >&2; exit 2; }
"$PY" -c "import PIL" 2>/dev/null || { echo "demo: $PY has no Pillow: pip install -r $SKILL/requirements.txt" >&2; exit 2; }

mkdir -p "$OUT"
echo "demo: making the test clip $OUT/demo-source.mp4"
ffmpeg -v error -y -f lavfi -i "testsrc=size=720x1280:rate=30" -f lavfi -i "sine=frequency=330" \
  -af "volume=0.2" -t 6 -c:v libx264 -preset veryfast -pix_fmt yuv420p -c:a aac "$OUT/demo-source.mp4"

echo "demo: montage"
"$PY" "$SKILL/scripts/montage.py" --input "$OUT/demo-source.mp4" --out "$OUT/demo-montage.mp4" \
  --transcript "$HERE/demo-words.json" --title 'Пример монтажа\nзаголовок над головой' --head-top-px 640 \
  --workdir "$OUT/work"
echo "demo: done -> $OUT/demo-montage.mp4"
