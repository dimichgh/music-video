"""Where things are, for the album and YouTube tools: the skill's own folders, the album being worked on, its
album.json, and the YouTube channel token. Nothing here is specific to one album or one machine.

The album is a folder holding album.json plus one songfilm project folder per track (named by slug, in album order),
and optionally `album/` (the continuous album video), `prompts/` (plates, chains, clips) and `review/` (contact
sheets). It is found from, in order: the MV_ALBUM environment variable, then the current folder or the nearest parent
holding album.json, then the parent of a project folder passed in.

The YouTube token (OAuth JSON written by publish.py's first interactive login) is found from: YT_TOKEN, then album.json
`youtube.token`, then settings.local.json `youtube.token`.
"""
import json
import os
import sys
import types
from functools import lru_cache
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"
SF_DIR = SCRIPTS / "sf"
YOUTUBE_DIR = SCRIPTS / "youtube"
BIN = SKILL / "bin"
_venv = SKILL / ".venv" / "bin" / "python"
PY = str(_venv) if _venv.exists() else sys.executable
SF = [PY, str(SCRIPTS / "sf.py")]          # the songfilm CLI, as a subprocess command


def _find_album(start=None):
    env = os.environ.get("MV_ALBUM")
    if env:
        d = Path(env).expanduser().resolve()
        if not (d / "album.json").exists():
            sys.exit(f"MV_ALBUM={d} has no album.json")
        return d
    for base in [Path(start).resolve()] if start else [Path.cwd().resolve()]:
        for d in [base, *base.parents]:
            if (d / "album.json").exists():
                return d
    return None


def album_root(start=None) -> Path:
    d = _find_album(start)
    if d is None:
        sys.exit("No album found: set MV_ALBUM=<album folder> (the folder holding album.json and one project folder "
                 "per track), or run from inside it. examples/life/album.json shows the format.")
    return d


@lru_cache(maxsize=None)
def _load(path: str) -> dict:
    return json.loads(Path(path).read_text())


def album(start=None) -> dict:
    """album.json: album, artist, channel, style lines, the tracks (one world per slug, in album order) and the text
    templates for titles, descriptions and tags."""
    return _load(str(album_root(start) / "album.json"))


def order(start=None) -> list:
    return list(album(start)["tracks"])


def review_dir(start=None) -> Path:
    d = album_root(start) / album(start).get("review_dir", "review")
    d.mkdir(parents=True, exist_ok=True)
    return d


def prompts(kind: str, slug: str, start=None) -> Path:
    """<album>/prompts/<kind>/<slug>.json, kind = plates | chains."""
    return album_root(start) / "prompts" / kind / f"{slug}.json"


def fill(template, **values):
    """Fill an album.json text template ({title}, {artist}, {album}, ...). Lists are filled item by item."""
    if isinstance(template, list):
        return [fill(t, **values) for t in template]
    return template.format(**values)


def text(key: str, start=None, **values):
    a = album(start)
    base = {"album": a["album"], "artist": a["artist"], "channel": a.get("channel", ""),
            "channel_handle": a.get("channel_handle", ""), "album_video": a.get("album_video", ""),
            "n_tracks": len(a["tracks"])}
    return fill(a["text"][key], **{**base, **values})


def hashtag(title: str) -> str:
    """'Beneath the Weight' -> '#BeneathTheWeight'."""
    return "#" + "".join(w.capitalize() for w in title.replace("'", "").split())


def settings() -> dict:
    f = SKILL / "settings.local.json"
    return json.loads(f.read_text()) if f.exists() else {}


def yt_token(start=None) -> str:
    if os.environ.get("YT_TOKEN"):
        return str(Path(os.environ["YT_TOKEN"]).expanduser())
    d = _find_album(start)
    if d and album(d).get("youtube", {}).get("token"):
        return str(Path(album(d)["youtube"]["token"]).expanduser())
    tok = settings().get("youtube", {}).get("token")
    if tok:
        return str(Path(tok).expanduser())
    sys.exit("No YouTube token: set YT_TOKEN, album.json youtube.token, or settings.local.json youtube.token")


def youtube(start=None):
    """An authorised YouTube Data API client (publish.py's own login code, never interactive here), with uploads and
    calls that retry through dropped or intercepted connections (yt_upload_patch)."""
    sys.path.insert(0, str(YOUTUBE_DIR))
    import yt_upload_patch  # noqa: F401
    import publish
    return publish.service(types.SimpleNamespace(token=yt_token(start), client_secret=None))


def uploads(project) -> list:
    """A film's YouTube uploads, newest first. The first cut records out/youtube/uploaded.txt; every later cut gets its
    own uploaded-<cut>.txt (uploaded-v3.txt, ...), so earlier cuts keep their record. The newest is the public film:
    the one the album, the Shorts and the release record link to."""
    y = Path(project) / "out" / "youtube"
    # only records holding a link: uploaded-version.txt (the cut's name, "v2") sits beside them
    fs = [f for f in y.glob("uploaded*.txt") if f.read_text().strip().startswith("http")]
    return [f.read_text().strip() for f in sorted(fs, key=lambda f: f.stat().st_mtime, reverse=True)]
