#!/bin/zsh
# Upload each film to YouTube as PRIVATE (validate, upload, verify), then its Short with the film's link filled in.
#   MV_ALBUM=<album> zsh upload.sh [slug ...]          CUT=v1|v2|... picks the film (default: v2 when it exists, else v1)
#
# - Never re-uploads. The URL is recorded the moment publish.py reports "uploaded:", verified or not:
#   out/youtube/uploaded.txt for a film's first upload. A film that already has one is skipped, unless NEW_CUT=1:
#   then this cut goes up as a new video and records uploaded-<cut>.txt, and the earlier upload stays as it is.
#   (Repoint links afterwards: youtube/relink.py, then youtube/find_links.py <old id> must find nothing.)
# - Survives a dropped or intercepted connection: yt_upload.py saves the resumable session next to the film
#   (<film>.yt-session.json) and retries on it; if the interception sticks to the process it exits 75 and the loop
#   here starts a fresh process that continues the same session (no second video). Never turn off TLS checks.
# - Stops the whole run on the first upload with no URL and no session to resume (quota, auth), so one failure is not
#   repeated for every film. Rerun to resume.
# - Uploads only a film or Short whose flash check passed.
source "$(dirname $0)/_env.sh"
TOK=$($PY -c "import sys; sys.path.insert(0, '$K/scripts'); import kit; print(kit.yt_token())") || exit 1
export YT_RETRY_BUDGET=${YT_RETRY_BUDGET:-3600}
yt() { $PY -u $K/scripts/youtube/yt_upload.py --token $TOK "$@"; }
url_of() { grep -o "uploaded: https://youtu.be/[A-Za-z0-9_-]*" $1 | head -1 | sed 's/uploaded: //'; }
up() {   # film meta log timeout -> prints the URL, or nothing
  local film=$1 meta=$2 log=$3 u
  for attempt in 1 2 3 4 5 6; do
    echo "=== attempt $attempt $(date +%T)" >> $log
    yt --timeout $4 upload --film $film --meta $meta >> $log 2>&1
    u=$(url_of $log); [ -n "$u" ] && { echo $u; return; }
    [ -f $film.yt-session.json ] || { echo "no resumable session, stopping" >> $log; return; }
  done
}
cd /tmp
for s in $(tracks "$@"); do
  P=$L/$s; Y=$P/out/youtube; S=$P/out/shorts
  echo "=== $s $(date +%T)"
  V=${CUT:-v1}; [ -z "$CUT" ] && [ -f $P/out/v2.mp4 ] && V=v2
  grep -q '"ok": true' $P/out/$V-flash.json 2>/dev/null || { echo "$s: $V has no passing flash check, skipped"; continue; }
  REC=$Y/uploaded.txt
  if [ -s $Y/uploaded.txt ]; then
    if [ "$NEW_CUT" = 1 ] && [ "$(cat $Y/uploaded-version.txt 2>/dev/null)" != "$V" ]; then REC=$Y/uploaded-$V.txt
    else REC=""; echo "$s: film already up $(cat $Y/uploaded.txt)"; fi
  fi
  [ -s "${REC:-/nonexistent}" ] && { echo "$s: $V already up $(cat $REC)"; REC=""; }
  if [ -n "$REC" ]; then
    yt validate --film $P/out/$V.mp4 --meta $Y/publish.json > $Y/validate.log 2>&1 || { echo "$s: VALIDATE FAILED"; cat $Y/validate.log; continue; }
    U=$(up $P/out/$V.mp4 $Y/publish.json $Y/upload-$V.log 2400)
    [ -n "$U" ] || { echo "$s: UPLOAD FAILED, stopping the run"; tail -15 $Y/upload-$V.log; break; }
    echo "$U" > $REC; [ "$REC" = "$Y/uploaded.txt" ] && echo "$V" > $Y/uploaded-version.txt
    grep -hE "uploaded:|verified|thumbnail|privacy|duration|✘|⚠|⟲|↻" $Y/upload-$V.log | cut -c1-140
    VF=$Y/verified.txt; [ "$REC" = "$Y/uploaded.txt" ] || VF=$Y/verified-$V.txt
    grep -q "✔ verified" $Y/upload-$V.log && echo ok > $VF || { echo failed > $VF; echo "$s: film is up ($U) but NOT verified, Short held back"; continue; }
  fi
  [ -f $S/short-1.mp4 ] || { echo "$s: no Short rendered"; continue; }
  [ -s $S/uploaded.txt ] && { echo "$s: Short already up $(cat $S/uploaded.txt)"; continue; }
  grep -q '"ok": true' $S/short-1-flash.json 2>/dev/null || { echo "$s: Short has no passing flash check, skipped"; continue; }
  $PY - "$K/scripts" "$P" "$S" <<'PYEOF'
import json, sys
sys.path.insert(0, sys.argv[1]); import kit
p, s = sys.argv[2], sys.argv[3]
m = json.load(open(f"{s}/short-1-publish.json"))
m["description"] = m["description"].replace("{FULL_URL}", kit.uploads(p)[0])       # the newest cut: the public film
json.dump(m, open(f"{s}/short-1-publish.final.json", "w"), indent=2, ensure_ascii=False)
PYEOF
  yt validate --film $S/short-1.mp4 --meta $S/short-1-publish.final.json > $S/validate.log 2>&1 || { echo "$s: Short VALIDATE FAILED"; cat $S/validate.log; continue; }
  U=$(up $S/short-1.mp4 $S/short-1-publish.final.json $S/upload.log 1200)
  [ -n "$U" ] || { echo "$s: Short UPLOAD FAILED, stopping the run"; tail -15 $S/upload.log; break; }
  echo "$U" > $S/uploaded.txt
  grep -q "✔ verified" $S/upload.log && echo ok > $S/verified.txt || { echo failed > $S/verified.txt; echo "$s: Short up but NOT verified"; }
done
echo UPLOADS DONE $(date +%T)
