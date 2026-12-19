"""host: put a file at a direct HTTPS link a model provider can fetch (previs videos, vocal windows).

    sf.py host put  --file F [--name N]     upload; prints the pinned link (raw/<commit>/<name>)
    sf.py host rm   --name N                remove it from the latest version
    sf.py host list                         what the latest version holds

The host is one secret (unlisted) GitHub gist, set once in settings.local.json at the skill root:

    {"host": {"kind": "gist", "gist": "<id>", "user": "<github user>", "gh_host": "github.com"}}

Create it with `GH_HOST=github.com gh gist create --desc "songfilm refs" README.md` (secret by default). Git does the
upload, with gh's login for that one command (no global git settings change). A secret gist has no public listing,
but anyone with a link can fetch it, and its history keeps removed files: delete the whole gist when the film is
done (`gh gist delete <id>`). Upload only what the person agreed to host.
"""
from __future__ import annotations

import os
import shutil
import urllib.request
from pathlib import Path

from common import SKILL_ROOT, emit, fail, file_sha, log, read_json, run

CRED = ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]


def settings() -> dict:
    h = (read_json(SKILL_ROOT / "settings.local.json", {}) or {}).get("host") or {}
    if h.get("kind") != "gist" or not h.get("gist") or not h.get("user"):
        fail("no host configured", hint="settings.local.json: {\"host\": {\"kind\": \"gist\", \"gist\": \"<id>\", "
                                        "\"user\": \"<github user>\"}} (see scripts/sf/host.py)")
    return h


def _git(args: list, cwd: Path, h: dict):
    env = {**os.environ, "GH_HOST": h.get("gh_host", "github.com")}
    return run(["git", *CRED, *args], cwd=str(cwd), env=env, timeout=600)


def checkout(h: dict) -> Path:
    d = SKILL_ROOT / ".cache" / "host" / h["gist"]
    if not (d / ".git").exists():
        d.parent.mkdir(parents=True, exist_ok=True)
        _git(["clone", "-q", f"https://gist.github.com/{h['gist']}.git", str(d)], d.parent, h)
    else:
        _git(["pull", "-q", "--ff-only"], d, h)
    return d


def link(h: dict, commit: str, name: str) -> str:
    return f"https://gist.githubusercontent.com/{h['user']}/{h['gist']}/raw/{commit}/{name}"


def check(url: str, size: int) -> bool:
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            n = r.headers.get("Content-Length")
            return r.status == 200 and (n is None or int(n) == size)
    except Exception:  # noqa: BLE001
        return False


def put(src: Path, name: str | None = None) -> dict:
    """Upload `src`; return {url, name, sha}. An identical file already there is not uploaded again."""
    h = settings()
    src = Path(src)
    if not src.exists():
        fail(f"no file {src}")
    name = name or src.name
    if "/" in name:
        fail("a gist is flat: the name can't contain '/'")
    d = checkout(h)
    dst = d / name
    if not (dst.exists() and file_sha(dst) == file_sha(src)):
        shutil.copyfile(src, dst)
        _git(["add", name], d, h)
        _git(["-c", "user.name=songfilm", "-c", "user.email=songfilm@localhost", "commit", "-q", "-m", f"add {name}"],
             d, h)
        _git(["push", "-q"], d, h)
        log(f"hosted {name}")
    commit = _git(["log", "-1", "--format=%H", "--", name], d, h).stdout.strip()
    url = link(h, commit, name)
    if not check(url, src.stat().st_size):
        fail("uploaded, but the link doesn't serve the file yet", url=url, hint="try `host list` in a minute")
    return {"url": url, "name": name, "sha": file_sha(src)}


def cmd_host(a) -> None:
    h = settings()
    if a.what == "put":
        if not a.file:
            fail("--file is required")
        emit({"ok": True, **put(Path(a.file).expanduser(), a.name)})
    elif a.what == "rm":
        if not a.name:
            fail("--name is required")
        d = checkout(h)
        if not (d / a.name).exists():
            fail(f"{a.name} is not hosted")
        _git(["rm", "-q", a.name], d, h)
        _git(["-c", "user.name=songfilm", "-c", "user.email=songfilm@localhost", "commit", "-q", "-m",
              f"remove {a.name}"], d, h)
        _git(["push", "-q"], d, h)
        emit({"ok": True, "removed": a.name,
              "note": "gone from the latest version; old links still work until the gist is deleted"})
    else:
        d = checkout(h)
        emit({"ok": True, "gist": f"https://gist.github.com/{h['user']}/{h['gist']}",
              "files": sorted(f.name for f in d.iterdir() if f.is_file() and not f.name.startswith("."))})
