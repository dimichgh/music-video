#!/bin/zsh
# The approved batch: every track's remaining stills, then its zoom chain.
PY=$HOME/Views/songfilm/.venv/bin/python
T=$HOME/Views/life-album/tools
YES='"Yes, make all 9 (Recommended)": I generate the remaining stills and zoom chains, render and check all 9 full-length videos, then upload them private'
run_track() {
  $PY $T/plates_run.py $1 --text "$YES" --jobs 5
  $PY $T/zoomchain.py $1 --usd 0.5 --text "$YES"
}
for s in 01-without-warning 02-beneath-the-weight 03-into-the-unknown; do run_track $s; done > $T/batch-a.log 2>&1 &
for s in 04-not-yet 05-the-first-light 055-i-keep-me; do run_track $s; done > $T/batch-b.log 2>&1 &
for s in 06-more-than-before 07-what-a-life 045-i-come-to-me; do run_track $s; done > $T/batch-c.log 2>&1 &
wait
echo BATCH DONE
