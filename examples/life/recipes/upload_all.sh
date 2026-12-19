#!/bin/zsh
# Upload each film to YouTube @d-mass-music as PRIVATE with DAW Pro's publish.py (validate, upload, verify), then its
# Short with the full video's link in the description. v2 (with clips) when it exists and passed the flash check,
# else v1 (static).
# Never re-uploads: the URL goes into out/youtube/uploaded.txt (out/shorts/uploaded.txt) the moment publish.py reports
# "uploaded:", whether or not the later verify passes; verify results are tracked separately in verified.txt.
# Stops the whole run on the first upload that does not report a URL (quota, auth, network), so one failure is not
# repeated for every remaining film. Rerun to resume.
PUB=$HOME/Views/daw-pro/claude-plugin/skills/demo-film/scripts/publish.py
TOK=$HOME/.config/songfilm/youtube-token-d-mass-music.json
L=$HOME/Documents/songfilm/life
PY=$HOME/Views/songfilm/.venv/bin/python
yt() { uv run -q --with google-api-python-client --with google-auth-oauthlib python -u $HOME/Views/life-album/tools/yt_upload.py --token $TOK "$@"; }
url_of() { grep -o "uploaded: https://youtu.be/[A-Za-z0-9_-]*" $1 | head -1 | sed 's/uploaded: //'; }
cd /tmp
for s in "$@"; do
  P=$L/$s; Y=$P/out/youtube; S=$P/out/shorts
  echo "=== $s $(date +%T)"
  V=v1; [ -f $P/out/v2.mp4 ] && V=v2
  grep -q '"ok": true' $P/out/$V-flash.json 2>/dev/null || { echo "$s: $V has no passing flash check, skipped"; continue; }
  if [ -s $Y/uploaded.txt ]; then
    echo "$s: film already up $(cat $Y/uploaded.txt)"
  else
    yt validate --film $P/out/$V.mp4 --meta $Y/publish.json > $Y/validate.log 2>&1 || { echo "$s: VALIDATE FAILED"; cat $Y/validate.log; continue; }
    yt --timeout 900 upload --film $P/out/$V.mp4 --meta $Y/publish.json > $Y/upload.log 2>&1
    grep -E "uploaded:|verified|VERIFY|thumbnail|privacy|duration|✘|⚠" $Y/upload.log
    U=$(url_of $Y/upload.log)
    [ -n "$U" ] || { echo "$s: UPLOAD FAILED, stopping the run"; tail -15 $Y/upload.log; break; }
    echo "$U" > $Y/uploaded.txt; echo "$V" > $Y/uploaded-version.txt
    if grep -q "✔ verified" $Y/upload.log; then echo ok > $Y/verified.txt
    else echo "$s: film is up ($U) but NOT verified, Short held back"; echo failed > $Y/verified.txt; continue; fi
  fi
  [ -f $S/short-1.mp4 ] || { echo "$s: no Short rendered"; continue; }
  if [ -s $S/uploaded.txt ]; then echo "$s: Short already up $(cat $S/uploaded.txt)"; continue; fi
  grep -q '"ok": true' $S/short-1-flash.json 2>/dev/null || { echo "$s: Short has no passing flash check, skipped"; continue; }
  $PY -c "
import json,sys; m=json.load(open('$S/short-1-publish.json')); u=open('$Y/uploaded.txt').read().strip()
m['description']=m['description'].replace('{FULL_URL}',u); json.dump(m,open('$S/short-1-publish.final.json','w'),indent=2,ensure_ascii=False)"
  yt validate --film $S/short-1.mp4 --meta $S/short-1-publish.final.json > $S/validate.log 2>&1 || { echo "$s: Short VALIDATE FAILED"; cat $S/validate.log; continue; }
  yt --timeout 600 upload --film $S/short-1.mp4 --meta $S/short-1-publish.final.json > $S/upload.log 2>&1
  grep -E "uploaded:|verified|VERIFY|privacy|duration|✘|⚠" $S/upload.log
  U=$(url_of $S/upload.log)
  [ -n "$U" ] || { echo "$s: Short UPLOAD FAILED, stopping the run"; tail -15 $S/upload.log; break; }
  echo "$U" > $S/uploaded.txt
  grep -q "✔ verified" $S/upload.log && echo ok > $S/verified.txt || { echo failed > $S/verified.txt; echo "$s: Short up but NOT verified"; }
done
echo UPLOADS DONE $(date +%T)
