#!/bin/zsh
# Finish one or more films: picks, depth, edit, render, encode (out/v1*.mp4), flash check, thumbnail + sidecar.
PY=$HOME/Views/songfilm/.venv/bin/python
SF=$HOME/Views/songfilm/scripts/sf.py
T=$HOME/Views/life-album/tools
L=$HOME/Documents/songfilm/life
for s in "$@"; do
  P=$L/$s
  echo "=== $s $(date +%T)"
  picks=()
  for d in $P/plates/cands/*(/); do picks+=(--pick "$(basename $d)=1"); done
  $PY $SF plates pick --project $P $picks > /dev/null 2>&1
  $PY $SF plates prep --project $P 2>/dev/null | grep -o '"prepped": [0-9]*'
  $PY $T/flow_edit.py $P || continue
  $PY $T/flow.py render --project $P --workers 16 2>&1 | grep -E '"rendered"|"seconds"' | tr -d '\n'; echo
done
echo RENDERS DONE $(date +%T)
