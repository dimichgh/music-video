#!/bin/zsh
# Upload film 01 v3 and its dance Short to @d-mass-music as PRIVATE, verified. v2's records (uploaded.txt) stay; v3
# writes uploaded-v3.txt and the Short uploaded-dance.txt. Each upload runs in a loop: if the network interception
# kills or sticks to the process, the next run continues the same saved upload session (no second video).
P=$HOME/Documents/songfilm/life/01-without-warning
Y=$P/out/youtube; S=$P/out/shorts
TOK=$HOME/.config/songfilm/youtube-token-d-mass-music.json
export YT_RETRY_BUDGET=3600
yt() { uv run -q --with google-api-python-client --with google-auth-oauthlib python -u $HOME/Views/life-album/tools/yt_upload.py --token $TOK "$@"; }
url_of() { grep -o "uploaded: https://youtu.be/[A-Za-z0-9_-]*" $1 | head -1 | sed 's/uploaded: //'; }

up() {   # film meta log  -> prints the URL or nothing
  local film=$1 meta=$2 log=$3 u
  for attempt in 1 2 3 4 5 6; do
    echo "=== attempt $attempt $(date +%T)" >> $log
    yt --timeout 2400 upload --film $film --meta $meta >> $log 2>&1
    u=$(url_of $log)
    [ -n "$u" ] && { echo $u; return; }
    [ -f $film.yt-session.json ] || { echo "no resumable session, stopping" >> $log; return; }
  done
}

cd /tmp
grep -q '"ok": true' $P/out/v3-flash.json || { echo "v3 flash check not passing"; exit 1; }
if [ -s $Y/uploaded-v3.txt ]; then V=$(cat $Y/uploaded-v3.txt); echo "v3 already up: $V"
else
  yt validate --film $P/out/v3.mp4 --meta $Y/publish-v3.json > $Y/v3-validate.log 2>&1 || { cat $Y/v3-validate.log; exit 1; }
  V=$(up $P/out/v3.mp4 $Y/publish-v3.json $Y/v3-upload.log)
  [ -n "$V" ] || { echo "v3 UPLOAD FAILED"; tail -8 $Y/v3-upload.log; exit 1; }
  echo $V > $Y/uploaded-v3.txt
  grep -q "✔ verified" $Y/v3-upload.log && echo ok > $Y/verified-v3.txt || echo failed > $Y/verified-v3.txt
  echo "v3: $V verify=$(cat $Y/verified-v3.txt)"
fi

grep -q '"ok": true' $S/short-dance-flash.json || { echo "dance Short flash check not passing"; exit 1; }
if [ -s $S/uploaded-dance.txt ]; then echo "dance Short already up: $(cat $S/uploaded-dance.txt)"; exit 0; fi
sed "s#{FULL_URL}#$V#" $S/short-dance-publish.json > $S/short-dance-publish.final.json
yt validate --film $S/short-dance.mp4 --meta $S/short-dance-publish.final.json > $S/dance-validate.log 2>&1 || { cat $S/dance-validate.log; exit 1; }
D=$(up $S/short-dance.mp4 $S/short-dance-publish.final.json $S/dance-upload.log)
[ -n "$D" ] || { echo "dance Short UPLOAD FAILED"; tail -8 $S/dance-upload.log; exit 1; }
echo $D > $S/uploaded-dance.txt
grep -q "✔ verified" $S/dance-upload.log && echo ok > $S/verified-dance.txt || echo failed > $S/verified-dance.txt
echo "dance Short: $D verify=$(cat $S/verified-dance.txt)"
grep -hE "thumbnail|duration|privacy|⟳|⟲|↻" $Y/v3-upload.log $S/dance-upload.log | cut -c1-140
