#!/bin/zsh
# First cut of each film (stills only): picks, depth prep, edit, render (render/flow), encode out/v1*.mp4, flash check,
# then thumbnails and YouTube sidecars.
#   MV_ALBUM=<album> zsh finish.sh [slug ...]
source "$(dirname $0)/_env.sh"
for s in $(tracks "$@"); do
  P=$L/$s; echo "=== $s $(date +%T)"
  picks=(); for d in $P/plates/cands/*(/); do picks+=(--pick "$(basename $d)=1"); done
  $PY $SF plates pick --project $P $picks > /dev/null 2>&1
  $PY $SF plates prep --project $P 2>/dev/null | grep -o '"prepped": [0-9]*'
  $PY $A/flow_edit.py $P || continue
  $PY $A/flow.py render --project $P --workers 16 2>&1 | grep -E '"rendered"|"seconds"' | tr -d '\n'; echo
  $PY $A/flow.py encode --project $P --name v1 > $P/out/v1-encode.json 2>&1
  $PY $SF check flash --project $P --video out/v1-review.mp4 > $P/out/v1-flash.json 2>/dev/null
  echo "$s encode ok=$(grep -c '"ok": true' $P/out/v1-encode.json)/4 flash=$(grep -o '"ok": [a-z]*' $P/out/v1-flash.json | head -1)"
done
$PY $A/publish_prep.py $(tracks "$@")
echo FINISH DONE $(date +%T)
