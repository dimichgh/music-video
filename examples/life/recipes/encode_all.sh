#!/bin/zsh
PY=$HOME/Views/songfilm/.venv/bin/python
SF=$HOME/Views/songfilm/scripts/sf.py
T=$HOME/Views/life-album/tools
L=$HOME/Documents/songfilm/life
enc() {
  P=$L/$1
  $PY $T/flow.py encode --project $P --name v1 > $P/out/v1-encode.json 2>&1
  $PY $SF check flash --project $P --video out/v1-review.mp4 > $P/out/v1-flash.json 2>/dev/null
  echo "$1 encode ok=$(grep -c '"ok": true' $P/out/v1-encode.json)/4 flash=$(grep -o '"ok": [a-z]*' $P/out/v1-flash.json | head -1)"
}
for s in "$@"; do enc $s & while [ $(jobs -r | wc -l) -ge 3 ]; do sleep 5; done; done
wait
$PY $T/publish_prep.py "$@"
echo ENCODES DONE $(date +%T)
