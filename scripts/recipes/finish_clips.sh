#!/bin/zsh
# Second cut of each film, with its generated clips: decode clips, rebuild the edit, render every frame fresh into
# render/flow-v2 (never over v1), encode out/v2*.mp4, flash check, pick and render the Short, sidecars.
#   MV_ALBUM=<album> zsh finish_clips.sh [slug ...]
source "$(dirname $0)/_env.sh"
for s in $(tracks "$@"); do
  P=$L/$s; echo "=== $s $(date +%T)"
  $PY $A/clip_prep.py $P | cut -c1-90
  $PY $A/flow_edit.py $P || continue
  rm -rf $P/render/flow-v2
  $PY $A/flow.py render --project $P --frames flow-v2 --workers 16 2>&1 | grep -E '"rendered"|"seconds"' | tr -d '\n'; echo
  $PY $A/flow.py encode --project $P --frames flow-v2 --name v2 > $P/out/v2-encode.json 2>&1
  $PY $SF check flash --project $P --video out/v2-review.mp4 > $P/out/v2-flash.json 2>/dev/null
  echo "$s encode ok=$(grep -c '"ok": true' $P/out/v2-encode.json)/4 flash=$(grep -o '"ok": [a-z]*' $P/out/v2-flash.json | head -1)"
  $PY $A/shorts.py pick $s && $PY $A/shorts.py render $s
done
$PY $A/publish_prep.py $(tracks "$@")
echo CLIPS CUT DONE $(date +%T)
