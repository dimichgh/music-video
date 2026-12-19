"""doctor: what this machine can do right now. Keys are reported by where they come from, never by value.

    sf.py doctor
"""
from __future__ import annotations

import importlib
import shutil
import socket
import subprocess
import sys
from pathlib import Path

from common import KEY_NAMES, KEYS_FILE, SKILL_ROOT, emit, key_source

PACKAGES = ["numpy", "scipy", "soundfile", "librosa", "cv2", "PIL", "torch", "torchaudio", "demucs", "mlx_audio"]
HF = Path("~/.cache/huggingface/hub").expanduser()


def _version(name: str) -> str:
    try:
        m = importlib.import_module(name)
        return getattr(m, "__version__", "ok")
    except Exception as e:  # noqa: BLE001
        return f"MISSING ({type(e).__name__})"


def _port(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def cmd_doctor(a) -> None:
    from providers import ENDPOINTS, reachable
    import remote
    out: dict = {"ok": True, "python": sys.version.split()[0], "venv": sys.prefix.startswith(str(SKILL_ROOT))}
    out["packages"] = {n: _version(n) for n in PACKAGES}
    out["ffmpeg"] = bool(shutil.which("ffmpeg")) and bool(shutil.which("ffprobe"))
    out["keys"] = {k: key_source(k) or "missing" for k in KEY_NAMES}
    out["network"] = {name: reachable(url) for name, url in ENDPOINTS.items()}
    relay = None
    if remote.via_ssh():
        try:
            relay = {"host": remote.settings().get("host"), **remote.call("ping", timeout=40)}
        except Exception as e:  # noqa: BLE001
            relay = {"host": remote.settings().get("host"), "ok": False, "error": str(e)[:300]}
    out["openrouter_relay"] = relay or "not configured (settings.local.json)"
    or_key = None     # a management (provisioning) key reads /key and /credits but every model request gets 401
    if relay and relay.get("ok") and (relay.get("key") or out["keys"]["OPENROUTER_API_KEY"] != "missing"):
        try:
            k = remote.call("key", timeout=60)
            k = k.get("data", k) if isinstance(k, dict) else {}
            or_key = "management key: cannot run models" if (k.get("is_management_key") or k.get("is_provisioning_key")) \
                else "ok" + (f", ${round(k['limit_remaining'], 2)} left of its limit" if k.get("limit_remaining") is not None else "")
        except Exception as e:  # noqa: BLE001
            or_key = f"check failed: {str(e)[:160]}"
        out["openrouter_key"] = or_key
    out["models"] = {
        "whisper (word timing)": (HF / "models--mlx-community--whisper-large-v3-turbo-asr-fp16").exists(),
        "htdemucs (stems)": any(Path("~/.cache/torch/hub/checkpoints").expanduser().glob("955717e8-*.th")),
    }
    out["daw_pro"] = "running" if _port(17600) else "not running (optional: tempo checks, ACE-Step songs)"
    from common import blender
    bl = blender()
    out["blender"] = (subprocess.run([bl, "--version"], text=True, capture_output=True, timeout=60).stdout.split("\n")[0]
                      if bl else "not found (optional: grey-box previs for camera-led clips)")
    pk = out["packages"]
    listen_ok = out["venv"] and out["ffmpeg"] and not any(str(v).startswith("MISSING") for v in pk.values())
    or_direct = out["network"]["openrouter"] == "ok" and out["keys"]["OPENROUTER_API_KEY"] != "missing"
    or_relay = bool(relay and relay.get("ok") and (relay.get("key") or out["keys"]["OPENROUTER_API_KEY"] != "missing")
                    and not (or_key or "").startswith("management"))
    out["ready"] = {
        "listen (stems, words, beats)": listen_ok,
        "plates: Midjourney (by hand)": True,
        "plates: gpt-image": out["network"]["openai"] == "ok" and out["keys"]["OPENAI_API_KEY"] != "missing",
        "clips: Veo (Gemini API)": out["network"]["google"] == "ok" and out["keys"]["GEMINI_API_KEY"] != "missing",
        "clips: OpenRouter (Seedance lip sync, Kling, …)": or_direct or or_relay,
    }
    hints = []
    if not out["venv"]:
        hints.append(f"run with {SKILL_ROOT}/.venv/bin/python (bash {SKILL_ROOT}/setup.sh makes it)")
    from common import get_key
    for k, v in out["keys"].items():
        if v == "keychain" and len(get_key(k)) == 128:
            out["keys"][k] = "keychain (128 characters: probably cut short by the password prompt)"
            hints.append(f"{k} is exactly 128 characters, the limit of macOS's password prompt: copy the whole key, "
                         f"then `security add-generic-password -U -s songfilm -a {k} -w \"$(pbpaste)\"` and "
                         "`pbcopy < /dev/null`")
    missing = [k for k, v in out["keys"].items() if v == "missing"]
    if missing:
        hints.append("keys: copy the key, then `security add-generic-password -U -s songfilm -a NAME -w \"$(pbpaste)\"` (macOS Keychain), "
                     f"a line NAME=... in {KEYS_FILE}, or an environment variable "
                     f"(missing: {', '.join(missing)})")
    if out["network"]["openrouter"] == "blocked" and not relay:
        hints.append("openrouter.ai is blocked here: run OpenRouter jobs from another machine over SSH "
                     "(references/providers.md#openrouter-through-another-machine)")
    if or_key and or_key.startswith("management"):
        hints.append("the OpenRouter key is a management (provisioning) key: it can read credits but every model "
                     "request gets 401 'User not found.'; create a regular API key (Settings > Keys) and store it")
    if relay and relay.get("ok") and not relay.get("key") and out["keys"]["OPENROUTER_API_KEY"] == "missing":
        hints.append("the relay works but no OpenRouter key: put it on this machine (it travels on SSH stdin) "
                     "or in ~/.config/songfilm/keys.env on the relay host")
    out["hints"] = hints
    emit(out)
