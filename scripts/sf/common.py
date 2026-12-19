"""Shared helpers: the project folder, locked JSON state, output contract, keys, ffmpeg.

Every command prints exactly ONE JSON object on stdout ({"ok": true, ...} or {"ok": false,
"error": ...}); progress goes to stderr. Commands read and write only inside the project
folder, never the source song.
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parents[2]

# ----------------------------------------------------------------------------- output


def log(*parts: Any) -> None:
    print("[sf]", *parts, file=sys.stderr, flush=True)


LAST_OK = True


def emit(obj: dict) -> None:
    global LAST_OK
    LAST_OK = bool(obj.get("ok", True))
    sys.stdout.write(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    sys.stdout.flush()


class Fail(Exception):
    def __init__(self, message: str, **extra: Any):
        super().__init__(message)
        self.extra = extra


def fail(message: str, **extra: Any) -> None:
    raise Fail(message, **extra)


def now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def today() -> str:
    return _dt.date.today().isoformat()


# ----------------------------------------------------------------------------- json state

def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text())


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)  # atomic: a crash never leaves a torn file


@contextlib.contextmanager
def locked(path: Path):
    """Locked read-modify-write: parallel runs once raced on a picks file and lost picks."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_suffix(path.suffix + ".lock")
    with open(lock, "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def update_json(path: Path, fn, default: Any = None) -> Any:
    with locked(path):
        data = read_json(path, default)
        data = fn(data)
        write_json(path, data)
        return data


def sha(text: str | bytes, n: int = 16) -> str:
    if isinstance(text, str):
        text = text.encode()
    return hashlib.sha256(text).hexdigest()[:n]


def file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------------------- project

class Project:
    """A film folder (layout in references/toolkit.md). Name it on every command."""

    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()
        self.file = self.root / "project.json"
        if not self.file.exists():
            fail(f"no project.json in {self.root}", hint="run `sf.py init` first")
        self.data: dict = json.loads(self.file.read_text())

    def path(self, *parts: str) -> Path:
        return self.root.joinpath(*parts)

    def rel(self, path: Path) -> str:
        try:
            return str(Path(path).resolve().relative_to(self.root))
        except ValueError:
            return str(path)

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.data
        for key in dotted.split("."):
            if not isinstance(node, dict) or key not in node:
                return default
            node = node[key]
        return node

    def save(self) -> None:
        write_json(self.file, self.data)

    def update(self, fn) -> dict:
        self.data = update_json(self.file, fn)
        return self.data

    @property
    def song(self) -> Path:
        return self.path(self.data["song"])

    @property
    def fps(self) -> int:
        return int(self.data.get("fps", 24))

    @property
    def size(self) -> tuple[int, int]:
        w, h = self.data.get("size", [1920, 1080])
        return int(w), int(h)

    def load(self, name: str, required: bool = True) -> Any:
        p = self.path(name)
        if not p.exists():
            if required:
                fail(f"{name} missing in {self.root}", hint="run the command that produces it first")
            return None
        return json.loads(p.read_text())

    def ledger(self, entry: dict) -> None:
        line = json.dumps({"ts": now(), **entry}, ensure_ascii=False)
        with locked(self.path("ledger.jsonl")):
            with open(self.path("ledger.jsonl"), "a") as fh:
                fh.write(line + "\n")

    def ledger_entries(self) -> list[dict]:
        p = self.path("ledger.jsonl")
        if not p.exists():
            return []
        return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


# ----------------------------------------------------------------------------- text

def slugify(text: str, max_len: int = 60) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return text[:max_len].strip("-") or "untitled"


_FOLD = str.maketrans({"’": "'", "‘": "'", "`": "'", "“": '"', "”": '"', "—": " ", "–": " ", "…": " "})


def norm_token(word: str) -> str:
    """Matching form only, never display: "Don’t," -> "dont"."""
    # any script (Latin, Cyrillic, ...): accents and breves dropped, letters and digits kept
    word = unicodedata.normalize("NFKD", word.translate(_FOLD))
    word = "".join(c for c in word if not unicodedata.combining(c)).lower()
    return re.sub(r"[\W_]", "", word)


# ----------------------------------------------------------------------------- media

def need(binary: str) -> str:
    found = shutil.which(binary)
    if not found:
        fail(f"{binary} not found on PATH", hint="brew install ffmpeg")
    return found


def blender() -> str | None:
    """Blender's binary: $SONGFILM_BLENDER, blender on PATH, or the macOS app."""
    for c in (os.environ.get("SONGFILM_BLENDER"), shutil.which("blender"),
              "/Applications/Blender.app/Contents/MacOS/Blender"):
        if c and Path(c).exists():
            return c
    return None


def run(cmd: list, check: bool = True, **kw: Any) -> subprocess.CompletedProcess:
    log("$", " ".join(str(c) for c in cmd)[:300])
    proc = subprocess.run([str(c) for c in cmd], text=True, capture_output=True, **kw)
    if check and proc.returncode != 0:
        fail(f"command failed ({proc.returncode}): {cmd[0]}", stderr_tail=(proc.stderr or "")[-1500:])
    return proc


def ffprobe(path: str | Path) -> dict:
    need("ffprobe")
    proc = run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)])
    return json.loads(proc.stdout)


def loudness(path: str | Path) -> dict:
    need("ffmpeg")
    proc = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
                "-af", "ebur128=peak=true", "-f", "null", "-"], check=False)
    text = proc.stderr or ""
    summary = text[text.rfind("Summary:"):] if "Summary:" in text else ""

    def grab(pattern: str) -> float | None:
        m = re.search(pattern, summary)
        return float(m.group(1)) if m else None
    return {"integrated_lufs": grab(r"I:\s+(-?[\d.]+) LUFS"), "lra_lu": grab(r"LRA:\s+(-?[\d.]+) LU"),
            "true_peak_dbfs": grab(r"Peak:\s+(-?[\d.]+) dBFS")}


class Timer:
    def __init__(self) -> None:
        self.t0 = time.time()

    def __call__(self) -> float:
        return round(time.time() - self.t0, 2)


# ----------------------------------------------------------------------------- keys

KEY_NAMES = ("OPENAI_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY")
KEYCHAIN_SERVICE = "songfilm"
KEYS_FILE = Path("~/.config/songfilm/keys.env").expanduser()


def _keys_file() -> dict:
    if not KEYS_FILE.exists():
        return {}
    out = {}
    for line in KEYS_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip().removeprefix("export ").strip()] = v.strip().strip('"').strip("'")
    return out


def key_source(name: str) -> str | None:
    """Where a key would come from, without reading its value into anything printed."""
    if os.environ.get(name):
        return "env"
    if sys.platform == "darwin" and shutil.which("security"):
        r = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", name],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return "keychain"
    if _keys_file().get(name):
        return str(KEYS_FILE).replace(str(Path.home()), "~")
    if name == "GEMINI_API_KEY" and os.environ.get("GOOGLE_API_KEY"):
        return "env:GOOGLE_API_KEY"
    return None


def get_key(name: str) -> str:
    """The value, for an HTTP header only. Never print, log or write it anywhere."""
    if os.environ.get(name):
        return os.environ[name]
    if sys.platform == "darwin" and shutil.which("security"):
        r = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", name, "-w"],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    v = _keys_file().get(name)
    if v:
        return v
    if name == "GEMINI_API_KEY" and os.environ.get("GOOGLE_API_KEY"):
        return os.environ["GOOGLE_API_KEY"]
    fail(f"{name} is not set", hint="see references/providers.md#keys (env var, Keychain item "
         f"service={KEYCHAIN_SERVICE} account={name}, or {KEYS_FILE})")
