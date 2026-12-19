#!/bin/zsh
# Every track's remaining stills, then its zoom chain, in three parallel lanes. Paid: pass the director's yes verbatim.
#   MV_ALBUM=<album> zsh stills.sh "<the director's yes, verbatim>" [slug ...]
source "$(dirname $0)/_env.sh"
YES="${1:?the director's yes, verbatim}"; shift
run_track() { $PY $A/plates_run.py $1 --text "$YES" --jobs 5; $PY $A/zoomchain.py $1 --usd 0.5 --text "$YES"; }
mkdir -p $L/logs
i=0; typeset -a lane0 lane1 lane2
for s in $(tracks "$@"); do eval "lane$((i % 3))+=($s)"; i=$((i + 1)); done
for n in 0 1 2; do (for s in ${(P)${:-lane$n}}; do run_track $s; done > $L/logs/stills-$n.log 2>&1) & done
wait
echo STILLS DONE $(date +%T)
