# Shared by the recipes: the skill's folders, its Python, and the album (MV_ALBUM, required).
K="$(cd "$(dirname "${(%):-%x}")/../.." && pwd)"
PY=$K/.venv/bin/python
SF=$K/scripts/sf.py
A=$K/scripts/album
L="${MV_ALBUM:?set MV_ALBUM to the album folder (album.json + one project folder per track)}"
[ -x $PY ] || { echo "no venv: bash $K/setup.sh"; exit 1; }
[ -f $L/album.json ] || { echo "$L has no album.json"; exit 1; }
tracks() { [ $# -gt 0 ] && print -l -- "$@" || $PY -c "import json,sys; print('\n'.join(json.load(open(sys.argv[1]))['tracks']))" $L/album.json; }
