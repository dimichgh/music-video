#!/bin/zsh
# A new cut of one film with real-speed clips spliced in (a dance), and a vertical Short of the spliced span.
#   MV_ALBUM=<album> CUTS=119.5283,134.5223,149.5242 CLIPS=c-dance-a,c-dance-b [SKIP=c-dance-b:4:2.0] [STYLE_FROM=f014] \
#     zsh dance.sh <slug> <cut, e.g. v3> [base frames, default flow-v2] [base edit, default flow.json]
#
# The base cut is never touched: the new cut gets edit/flow-<cut>.json, render/flow-<cut>, out/<cut>*.mp4 and
# out/shorts/short-dance-<cut>.mp4 (+ -publish.json; give it its own title before uploading).
# Frames are a pure function of time, so only the shots the splice changed (and their transitions) are rendered;
# every other frame is copied from the base render. The Short's crop follows the lead dancer (dance/follow.py).
# Measure the result against the beat before showing it (references/dance-reference.md); fix drift with SKIP.
source "$(dirname $0)/_env.sh"
set -e
SLUG=${1:?slug}; CUT=${2:?cut name}; BASE=${3:-flow-v2}; FROM=${4:-flow.json}
P=$L/$SLUG; export FLOW_EDL=flow-$CUT.json
[ -e $P/render/flow-$CUT ] && { echo "render/flow-$CUT exists: pick a new cut name (earlier cuts are kept)"; exit 1; }
args=(--cuts ${CUTS:?CUTS} --clips ${CLIPS:?CLIPS} --out flow-$CUT.json --from $FROM)
[ -n "$SKIP" ] && args+=(--skip $SKIP); [ -n "$STYLE_FROM" ] && args+=(--style-from $STYLE_FROM)
$PY $A/clip_prep.py $P | cut -c1-100
$PY $K/scripts/dance/splice.py $P $args
SPAN=$($PY -c 'import json, math, sys
p, a, b = sys.argv[1:]
A = {json.dumps(s, sort_keys=True) for s in json.load(open(p + "/edit/" + a))["shots"]}
ch = [s for s in json.load(open(p + "/edit/" + b))["shots"] if json.dumps(s, sort_keys=True) not in A]
print(max(0, math.floor((min(s["t0"] for s in ch) - 1) * 24)), math.ceil((max(s["t1"] for s in ch) + 1) * 24))' $P $FROM flow-$CUT.json)
F0=${SPAN% *}; F1=${SPAN#* }
echo "changed span: frames $F0-$F1 ($((F0 / 24))-$((F1 / 24)) s)"
mkdir -p $P/render/flow-$CUT
for f in $P/render/$BASE/f*.jpg; do i=${${f:t:r}#f}; i=$((10#$i)); (( i < F0 || i >= F1 )) && cp -c $f $P/render/flow-$CUT/; done
$PY $A/flow.py render --project $P --frames flow-$CUT --from $((F0 / 24.0)) --to $((F1 / 24.0)) --workers 16 2>&1 | grep -E '"rendered"|"seconds"' | tr -d '\n'; echo
N=$(ls $P/render/$BASE | grep -c '^f.*\.jpg$'); M=$(ls $P/render/flow-$CUT | grep -c '^f.*\.jpg$')
echo "frames: $BASE $N, flow-$CUT $M"; [ "$N" = "$M" ] || { echo "frame count differs"; exit 1; }
$PY $A/flow.py encode --project $P --frames flow-$CUT --name $CUT > $P/out/$CUT-encode.json 2>&1
$PY $SF check flash --project $P --video out/$CUT-review.mp4 > $P/out/$CUT-flash.json 2>/dev/null || true
echo "encode ok=$(grep -c '"ok": true' $P/out/$CUT-encode.json) flash=$(grep -o '"ok": [a-z]*' $P/out/$CUT-flash.json | head -1)"
$PY - "$K" "$P" "$SLUG" "$CUT" "$CUTS" <<'PYEOF'
import json, sys
from pathlib import Path
k, p, slug, cut, cuts = sys.argv[1:]
sys.path.insert(0, f"{k}/scripts/album"); sys.path.insert(0, f"{k}/scripts/dance")
import shorts, follow
P = Path(p); t = [float(x) for x in cuts.split(",")]
e = json.loads((P / f"edit/flow-{cut}.json").read_text())
mp4, ver, pk = shorts.render(slug, name=f"short-dance-{cut}", window={"t0": t[0], "t1": t[-1], "clip_s": t[-1] - t[0]},
                             src=(P / f"render/flow-{cut}", e, cut), track=follow.track)
print("short:", mp4, json.loads((P / f"out/shorts/short-dance-{cut}-flash.json").read_text() or "{}").get("ok"))
PYEOF
echo "DANCE CUT $CUT DONE $(date +%T)"
