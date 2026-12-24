"""OpenRouter through another machine, over SSH, when this one can't reach openrouter.ai.

settings.local.json at the skill root (machine-local):
  {"openrouter": {"via": "ssh", "host": "user@host.local", "identity": "~/.ssh/key", "python": "/opt/homebrew/bin/python3.12"}}
The relay script is sent with every call and runs from memory: nothing is written on the remote
machine. The request (and the key, when this machine holds it) travel on stdin over SSH. Videos
stream back on stdout straight into the film folder.
"""
from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path

from common import SKILL_ROOT, fail, key_source, get_key, log, read_json

RUNNER = SKILL_ROOT / "scripts" / "remote" / "or_runner.py"


def settings() -> dict:
    return (read_json(SKILL_ROOT / "settings.local.json", {}) or {}).get("openrouter", {}) or {}


def via_ssh() -> bool:
    return settings().get("via") == "ssh"


def _cmd(op: str, arg: str | None = None) -> list[str]:
    s = settings()
    if not s.get("host"):
        fail("settings.local.json has no openrouter.host", hint="see references/providers.md#openrouter-through-another-machine")
    code = base64.b64encode(RUNNER.read_bytes()).decode()
    py = s.get("python", "python3")
    remote = f"{py} -c \"import base64;exec(base64.b64decode('{code}'))\" {op}" + (f" {arg}" if arg else "")
    ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
    if s.get("identity"):
        ssh += ["-i", str(Path(s["identity"]).expanduser()), "-o", "IdentitiesOnly=yes"]
    return ssh + [s["host"], remote]


def _payload(body: dict | None = None) -> bytes:
    p: dict = {}
    if key_source("OPENROUTER_API_KEY"):
        p["key"] = get_key("OPENROUTER_API_KEY")
    if body is not None:
        p["body"] = body
    return json.dumps(p).encode()


def call(op: str, arg: str | None = None, body: dict | None = None, timeout: int = 900) -> dict:
    r = subprocess.run(_cmd(op, arg), input=_payload(body), capture_output=True, timeout=timeout)
    if r.returncode != 0:
        fail(f"remote {op} failed (ssh exit {r.returncode})", stderr=r.stderr.decode("utf-8", "replace")[-800:])
    out = json.loads(r.stdout.decode() or "{}")
    if isinstance(out, dict) and out.get("http_error"):
        from providers import HTTPError
        raise HTTPError(out["http_error"], out.get("body", ""))
    return out


def download(job: str, dst: Path, timeout: int = 1800) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".part")
    with open(tmp, "wb") as fh:
        r = subprocess.run(_cmd("download", job), input=_payload(), stdout=fh, stderr=subprocess.PIPE, timeout=timeout)
    if r.returncode != 0 or tmp.stat().st_size < 1000:
        tmp.unlink(missing_ok=True)
        fail(f"remote download of {job} failed", stderr=r.stderr.decode("utf-8", "replace")[-800:])
    tmp.replace(dst)
    log(f"downloaded {dst.name} ({dst.stat().st_size / 1e6:.1f} MB) over ssh")


def download_url(url: str, dst: Path, timeout: int = 600) -> None:
    """Fetch an https URL (a provider's image link) on the relay machine and stream it into dst."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(dst, "wb") as fh:
        r = subprocess.run(_cmd("fetch", url), input=_payload(), stdout=fh, stderr=subprocess.PIPE, timeout=timeout)
    if r.returncode != 0 or dst.stat().st_size < 1000:
        dst.unlink(missing_ok=True)
        fail("remote fetch failed", stderr=r.stderr.decode("utf-8", "replace")[-800:])
