#!/bin/zsh
# Version 2 of a film (with generated clips): decode clips, rebuild the edit, render every frame fresh into
# render/flow-v2 (never reusing v1 frames), encode out/v2*.mp4, flash check out/v2-review.mp4.
PY=$HOME/Views/songfilm/.venv/bin/python
SF=$HOME/Views/songfilm/scripts/sf.py
T=$HOME/Views/life-album/tools
L=$HOME/Documents/songfilm/life
for s in "$@"; do
  P=$L/$s
  echo "=== $s $(date +%T)"
  $PY $T/clip_prep.py $P | cut -c1-90
  $PY $T/flow_edit.py $P || continue
  rm -rf $P/render/flow-v2
  $PY $T/flow.py render --project $P --frames flow-v2 --workers 16 2>&1 | grep -E '"rendered"|"seconds"' | tr -d '\n'; echo
  $PY $T/flow.py encode --project $P --frames flow-v2 --name v2 > $P/out/v2-encode.json 2>&1
  $PY $SF check flash --project $P --video out/v2-review.mp4 > $P/out/v2-flash.json 2>/dev/null
  echo "$s encode ok=$(grep -c '"ok": true' $P/out/v2-encode.json)/4 flash=$(grep -o '"ok": [a-z]*' $P/out/v2-flash.json | head -1)"
  $PY $T/shorts.py pick $s && $PY $T/shorts.py render $s
done
$PY $T/publish_prep.py "$@"
echo V2 DONE $(date +%T)
