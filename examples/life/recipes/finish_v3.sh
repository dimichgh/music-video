#!/bin/zsh
# Film 01 v3 (v2 + the Georgian dance in 1:59.5-2:29.5) and its dance Short. v2 stays untouched: v3 has its own edit
# (edit/flow-v3.json), frames (render/flow-v3), films (out/v3*.mp4) and Short (out/shorts/short-dance.mp4).
#
# Frames outside 113-154 s are the same pure function of time as v2's (same shots, same title and end cards), so they
# are copied from render/flow-v2; 113-154 s (f013 shortened, the dance, f017 moved) is rendered fresh.
set -e
PY=$HOME/Views/songfilm/.venv/bin/python
SF=$HOME/Views/songfilm/scripts/sf.py
T=$HOME/Views/life-album/tools
P=$HOME/Documents/songfilm/life/01-without-warning
export FLOW_EDL=flow-v3.json
echo "=== v3 $(date +%T)"
$PY $T/clip_prep.py $P | cut -c1-100
$PY $T/dance/edl_v3.py $P
rm -rf $P/render/flow-v3 && mkdir -p $P/render/flow-v3
N=$(ls $P/render/flow-v2 | grep -c '^f.*\.jpg$')
A=$((113 * 24)); B=$((154 * 24))
for f in $P/render/flow-v2/f*.jpg; do
  i=${${f:t:r}#f}; i=$((10#$i))
  (( i < A || i >= B )) && cp $f $P/render/flow-v3/
done
$PY $T/flow.py render --project $P --frames flow-v3 --from 113 --to 154 --workers 16 2>&1 | grep -E '"rendered"|"seconds"' | tr -d '\n'; echo
M=$(ls $P/render/flow-v3 | grep -c '^f.*\.jpg$')
echo "frames: v2 $N, v3 $M"
[ "$N" = "$M" ] || { echo "frame count differs"; exit 1; }
$PY $T/flow.py encode --project $P --frames flow-v3 --name v3 > $P/out/v3-encode.json 2>&1
$PY $SF check flash --project $P --video out/v3-review.mp4 > $P/out/v3-flash.json 2>/dev/null || true
echo "encode ok=$(grep -c '"ok": true' $P/out/v3-encode.json) flash=$(grep -o '"ok": [a-z]*' $P/out/v3-flash.json | head -1)"
$PY - <<'EOF'
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path("~/Views/life-album/tools").expanduser()))
import shorts
sys.path.insert(0, str(Path("~/Views/life-album/tools/dance").expanduser()))
import follow                                   # the crop follows her crimson dress (she leads)
P = Path("~/Documents/songfilm/life/01-without-warning").expanduser()
e = json.loads((P / "edit/flow-v3.json").read_text())
mp4, ver, pk = shorts.render("01-without-warning", name="short-dance",
                             window={"t0": 119.5283, "t1": 149.5242, "clip_s": 30.0},
                             src=(P / "render/flow-v3", e, "v3"), track=follow.track)
print("short:", mp4, json.loads((P / "out/shorts/short-dance-flash.json").read_text() or "{}").get("ok"))
EOF
echo V3 DONE $(date +%T)
