#!/usr/bin/env python3
"""Meta Muse (and OpenAI image, for comparison) client for a songfilm project. Standard library only.

    muse.py upload FILE                                   upload once, cached by sha256 -> file_id
    muse.py image  --prompt-file P --out OUT [--size WxH] [--ref IMG ...] [--n N] --item ID --approved TEXT
    muse.py oimage --prompt-file P --out OUT --model M [--size WxH] [--quality q] [--ref IMG ...] --item ID --approved TEXT
    muse.py video submit --clip ID --approved TEXT        submit clips/<ID>.json (the spec) as a new take
    muse.py video poll   --clip ID [--wait]               poll the newest take, download it when done
    muse.py spend                                         ledger totals

Clip spec, film/clips/<ID>.json:
    {"id", "shot", "prompt", "duration", "ratio": "16:9",
     "images": [paths], "audios": [paths or {"path", "t0", "t1"}], "videos": [paths], "previous_video": null,
     "takes": [...]}   (takes are appended by this tool)

Rules kept here: the key is read from <root>/.env (META_API_KEY) or the songfilm Keychain (OPENAI_API_KEY) and goes
only into a request header; every paid call needs --approved with the director's words and must fit under
project.json budget.usd_cap; every paid call writes one ledger line.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILM = ROOT / "film"
API = "https://api.meta.ai/v1"
VIDEO_MODEL = "muse-video-2.0"
IMAGE_MODEL = "muse-image-2.0"
VIDEO_USD_S = 0.08          # generated and input video, per second (pricing page, 2026-12-17)
IMAGE_USD = 0.01            # Muse Image 2 per image
OPENAI_EST = 0.18           # measured: gpt-image-2 2048x1152 high = $0.17-0.18; real cost from usage
UA = "songfilm-muse/0.1"
OR_MODEL = "meta/muse-video-2"            # the same model on OpenRouter, reached through the skill's SSH relay
MIMAGE_MODEL = "meta/muse-image-2"        # Muse Image 2 on OpenRouter, through the same relay
MIMAGE_USD = 0.01
BEAT = "https://api.beatapi.io/v1"        # reseller, 720p; docs.beatapi.io, read 2026-12-22; see references/providers.md first
BEAT_USD_S = 0.01                         # generated seconds only; references are free by its docs
SKILL = Path(os.environ.get("MUSIC_VIDEO_SKILL", "~/.claude/skills/music-video")).expanduser().resolve()
SKILL_PY = SKILL / ".venv" / "bin" / "python"


def out(obj: dict, code: int = 0) -> None:
    print(json.dumps(obj, indent=1, ensure_ascii=False))
    sys.exit(code)


def fail(msg: str, **kw) -> None:
    out({"ok": False, "error": msg, **kw}, 1)


def meta_key() -> str:
    if os.environ.get("META_API_KEY"):
        return os.environ["META_API_KEY"]
    for line in (ROOT / ".env").read_text().splitlines():
        if line.strip().startswith("META_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    fail("META_API_KEY not found in .env")


def openai_key() -> str:
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    r = subprocess.run(["security", "find-generic-password", "-s", "songfilm", "-a", "OPENAI_API_KEY", "-w"],
                       capture_output=True, text=True)
    if r.returncode or not r.stdout.strip():
        fail("OPENAI_API_KEY not found (env or Keychain service songfilm)")
    return r.stdout.strip()


def beat_key() -> str:
    if os.environ.get("BEATAPI_API_KEY"):
        return os.environ["BEATAPI_API_KEY"]
    r = subprocess.run(["security", "find-generic-password", "-s", "songfilm", "-a", "BEATAPI_API_KEY", "-w"],
                       capture_output=True, text=True)
    if r.returncode or not r.stdout.strip():
        fail("BEATAPI_API_KEY is not in the Keychain (service songfilm)",
             hint="how to store a key without typing it: references/providers.md, Keys")
    return r.stdout.strip()


def redact(s: str) -> str:
    import re
    return re.sub(r"(sk-[A-Za-z0-9_\-*]{6,}|Bearer\s+\S{6,})", "[key redacted]", s)


def http(method: str, url: str, key: str, body=None, raw: bool = False, timeout: int = 600, ctype=None):
    data = None
    headers = {"Authorization": f"Bearer {key}", "User-Agent": UA}
    if body is not None:
        if isinstance(body, bytes):
            data = body
            headers["Content-Type"] = ctype
        else:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                payload = r.read()
            return payload if raw else json.loads(payload or b"{}")
        except urllib.error.HTTPError as e:
            text = redact(e.read().decode("utf-8", "replace"))
            if e.code == 429 and attempt < 5:
                time.sleep(float(e.headers.get("Retry-After") or 2 ** attempt))
                continue
            raise RuntimeError(f"HTTP {e.code}: {text[:1500]}") from None
        except urllib.error.URLError as e:
            if attempt < 3:
                time.sleep(3)
                continue
            raise RuntimeError(f"network: {e}") from None


# ---------------------------------------------------------------- project, ledger, gate

def project() -> dict:
    return json.loads((FILM / "project.json").read_text())


def ledger_entries() -> list[dict]:
    p = FILM / "ledger.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def ledger(entry: dict) -> None:
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **entry}
    with open(FILM / "ledger.jsonl", "a") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def spent() -> float:
    tot = 0.0
    for e in ledger_entries():
        if e.get("status") in ("failed", "refused"):
            continue
        v = e.get("real_usd")
        tot += float(v if v is not None else e.get("est_usd") or 0)
    return round(tot, 4)


def gate(est: float, approved: str | None, item: str) -> None:
    if not approved:
        fail("no approval: pass --approved with the director's words", item=item)
    b = project().get("budget") or {}
    if b.get("frozen"):
        fail("spending is frozen (budget.frozen)")
    cap = b.get("usd_cap")
    if cap is None:
        fail("no budget cap set in project.json")
    if spent() + est > float(cap) + 1e-9:
        fail(f"over the cap: spent {spent():.2f} + {est:.2f} > {cap}", item=item)


# ---------------------------------------------------------------- files

def multipart(fields: list[tuple[str, str]], file_field: str, path: Path) -> tuple[bytes, str]:
    b = uuid.uuid4().hex
    parts = []
    for k, v in fields:
        parts.append(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    mime = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    parts.append(f"--{b}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{path.name}\"\r\n"
                 f"Content-Type: {mime}\r\n\r\n".encode() + path.read_bytes() + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={b}"


def upload(path: Path) -> str:
    path = Path(path).resolve()
    cache_p = FILM / "muse" / "files.json"
    cache_p.parent.mkdir(parents=True, exist_ok=True)
    cache = json.loads(cache_p.read_text()) if cache_p.exists() else {}
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    hit = cache.get(h)
    if hit and hit.get("expires_at", 0) > time.time() + 3600:
        return hit["file_id"]
    body, ctype = multipart([("purpose", "user_data"), ("expires_after[anchor]", "created_at"),
                             ("expires_after[seconds]", "2592000")], "file", path)
    res = http("POST", f"{API}/files", meta_key(), body, ctype=ctype)
    cache[h] = {"file_id": res["id"], "name": str(path.relative_to(ROOT)) if ROOT in path.parents else path.name,
                "expires_at": res.get("expires_at") or time.time() + 2592000}
    cache_p.write_text(json.dumps(cache, indent=1))
    return res["id"]


def audio_window(spec: dict | str, clip_dir: Path, k: int) -> Path:
    """A WAV cut of a song file: {"path", "t0", "t1"} -> clips/<id>/audio-k.wav (48 kHz stereo PCM)."""
    if isinstance(spec, str):
        return (ROOT / spec) if not Path(spec).is_absolute() else Path(spec)
    src = Path(spec["path"]) if Path(spec["path"]).is_absolute() else ROOT / spec["path"]
    dst = clip_dir / f"audio-{k}.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{spec['t0']:.3f}", "-to", f"{spec['t1']:.3f}",
                    "-i", str(src), "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", str(dst)], check=True)
    return dst


# ---------------------------------------------------------------- images

def save_images(res: dict, outp: Path, fmt: str) -> list[str]:
    outp = Path(outp).resolve()
    outp.parent.mkdir(parents=True, exist_ok=True)
    files = []
    for i, d in enumerate(res.get("data") or []):
        f = outp if i == 0 else outp.with_name(f"{outp.stem}-{i + 1}{outp.suffix}")
        f.write_bytes(base64.b64decode(d["b64_json"]))
        files.append(str(f.relative_to(ROOT)))
    return files


def cmd_image(a) -> None:
    prompt = Path(a.prompt_file).read_text().strip()
    est = IMAGE_USD * a.n
    gate(est, a.approved, a.item)
    body = {"model": IMAGE_MODEL, "prompt": prompt, "n": a.n, "output_format": "png"}
    if a.size:
        body["size"] = a.size
    url = f"{API}/images/generations"
    if a.ref:
        url = f"{API}/images/edits"
        body["images"] = [{"file_id": upload(Path(r))} for r in a.ref]
    t = time.time()
    try:
        res = http("POST", url, meta_key(), body)
    except RuntimeError as e:
        ledger({"provider": "muse", "model": IMAGE_MODEL, "scope": "plates", "item": a.item, "est_usd": 0,
                "real_usd": 0, "status": "refused" if "content_policy" in str(e) else "failed", "error": str(e)[:300]})
        fail(str(e), item=a.item)
    files = save_images(res, Path(a.out), "png")
    ledger({"provider": "muse", "model": IMAGE_MODEL, "scope": "plates", "item": a.item, "est_usd": est,
            "real_usd": IMAGE_USD * len(files), "status": "delivered", "files": files, "approved": a.approved})
    out({"ok": True, "files": files, "size": res.get("size"), "seconds": round(time.time() - t, 1)})


def cmd_oimage(a) -> None:
    prompt = Path(a.prompt_file).read_text().strip()
    gate(OPENAI_EST * a.n, a.approved, a.item)
    body = {"model": a.model, "prompt": prompt, "n": a.n, "size": a.size or "2048x1152", "quality": a.quality,
            "output_format": "png"}
    url = "https://api.openai.com/v1/images/generations"
    if a.ref:
        url = "https://api.openai.com/v1/images/edits"
        body["images"] = [{"image_url": "data:image/png;base64," + base64.b64encode(Path(r).read_bytes()).decode()}
                          for r in a.ref]
    else:
        body["moderation"] = "auto"
    t = time.time()
    try:
        res = http("POST", url, openai_key(), body)
    except RuntimeError as e:
        ledger({"provider": "openai", "model": a.model, "scope": "plates", "item": a.item, "est_usd": 0,
                "real_usd": 0, "status": "refused" if "moderation" in str(e) else "failed", "error": str(e)[:300]})
        fail(str(e), item=a.item)
    files = save_images(res, Path(a.out), "png")
    u = res.get("usage") or {}
    ind = u.get("input_tokens_details") or {}
    text_in = ind.get("text_tokens", u.get("input_tokens", 0) - ind.get("image_tokens", 0))
    real = round(text_in * 5e-6 + ind.get("image_tokens", 0) * 8e-6 + u.get("output_tokens", 0) * 30e-6, 4) if u else None
    ledger({"provider": "openai", "model": a.model, "scope": "plates", "item": a.item, "est_usd": OPENAI_EST * a.n,
            "real_usd": real, "status": "delivered", "files": files, "usage": u, "approved": a.approved})
    out({"ok": True, "files": files, "real_usd_from_usage": real, "seconds": round(time.time() - t, 1)})


def cmd_mimage(a) -> None:
    """Muse Image 2 on OpenRouter's /images endpoint, always through the SSH relay (references/providers.md). References go inline as data URLs (use the JPG sheets, not 3 MB PNGs)."""
    prompt = Path(a.prompt_file).read_text().strip()
    gate(MIMAGE_USD * a.n, a.approved, a.item)
    body = {"model": MIMAGE_MODEL, "prompt": prompt, "aspect_ratio": a.aspect}
    if a.size:
        body["resolution"] = a.size
    if a.ref:
        body["input_references"] = [{"type": "image_url", "image_url": {"url": data_url(Path(r))}} for r in a.ref]
    remote = or_remote()
    outp = Path(a.out).resolve()
    outp.parent.mkdir(parents=True, exist_ok=True)
    files, costs, t = [], [], time.time()

    def shape(x):
        if isinstance(x, dict):
            return {k: shape(v) for k, v in x.items()}
        if isinstance(x, list):
            return [shape(v) for v in x[:2]]
        return (x[:60] + "...") if isinstance(x, str) and len(x) > 60 else x

    for k in range(a.n):
        try:
            res = remote.call("images", body=body, timeout=600)
        except Exception as e:  # noqa: BLE001  (the relay raises the skill's HTTPError)
            ledger({"provider": "openrouter", "model": MIMAGE_MODEL, "scope": "plates", "item": a.item, "est_usd": 0,
                    "real_usd": 0, "status": "failed", "error": str(e)[:300]})
            fail(f"muse image refused: {str(e)[:800]}", item=a.item, delivered=files)
        items = res.get("data") or []
        cost = (res.get("usage") or {}).get("cost")
        costs.append(cost if cost is not None else MIMAGE_USD)
        if not items:
            ledger({"provider": "openrouter", "model": MIMAGE_MODEL, "scope": "plates", "item": a.item,
                    "est_usd": MIMAGE_USD, "real_usd": cost, "status": "unparsed", "shape": shape(res)})
            fail("unexpected response shape", shape=shape(res), item=a.item)
        for j, d in enumerate(items):
            if d.get("b64_json"):
                raw = base64.b64decode(d["b64_json"])
            elif str(d.get("url", "")).startswith("data:"):
                raw = base64.b64decode(d["url"].split(",", 1)[1])
            elif str(d.get("url", "")).startswith("https://"):
                tmp = outp.with_name(outp.stem + f".part{k}{j}")
                remote.download_url(d["url"], tmp) if hasattr(remote, "download_url") else fail("image is a link; relay has no fetch", url=d["url"][:120])
                raw = tmp.read_bytes(); tmp.unlink()
            else:
                fail("no image data in item", shape=shape(d), item=a.item)
            ext = ".png" if raw[:4] == b"\x89PNG" else ".jpg" if raw[:2] == b"\xff\xd8" else ".webp"
            f = outp.with_suffix(ext) if (k == 0 and j == 0) else outp.with_name(f"{outp.stem}-{k + 1}{'' if j == 0 else f'-{j + 1}'}{ext}")
            f.write_bytes(raw)
            files.append(str(f.relative_to(ROOT)))
    real = round(sum(costs), 4)
    ledger({"provider": "openrouter", "model": MIMAGE_MODEL, "scope": "plates", "item": a.item,
            "est_usd": MIMAGE_USD * a.n, "real_usd": real, "status": "delivered", "files": files, "approved": a.approved})
    out({"ok": True, "files": files, "real_usd": real, "seconds": round(time.time() - t, 1)})


# ---------------------------------------------------------------- video

def clip_path(cid: str) -> Path:
    return FILM / "clips" / f"{cid}.json"


def load_clip(cid: str) -> dict:
    p = clip_path(cid)
    if not p.exists():
        fail(f"no clip spec {p}")
    return json.loads(p.read_text())


def save_clip(c: dict) -> None:
    clip_path(c["id"]).write_text(json.dumps(c, indent=1, ensure_ascii=False))


def ffdur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def refs(c: dict, clip_dir: Path) -> tuple[str, list[Path], list[Path], list[Path]]:
    import re
    prompt = c["prompt"].strip()
    ims = [Path(x) if Path(x).is_absolute() else ROOT / x for x in c.get("images") or []]
    vids = [Path(x) if Path(x).is_absolute() else ROOT / x for x in c.get("videos") or []]
    auds = [audio_window(x, clip_dir, k + 1) for k, x in enumerate(c.get("audios") or [])]
    for tag, n in (("Image", len(ims)), ("Video", len(vids)), ("Audio", len(auds))):
        used = {int(m) for m in re.findall(rf"@{tag}(\d+)", prompt)}
        if used and max(used) > n:
            fail(f"prompt names @{tag}{max(used)} but only {n} attached")
        if n and not used:
            fail(f"{n} {tag.lower()}(s) attached but the prompt never names them")
    return prompt, ims, vids, auds


def data_url(p: Path) -> str:
    mime = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
    if p.suffix.lower() == ".wav":
        mime = "audio/wav"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


def host_url(p: Path, name: str) -> str:
    """A direct HTTPS link through the skill's secret-gist host (only for files the director agreed to host)."""
    r = subprocess.run([str(SKILL_PY), str(SKILL / "scripts" / "sf.py"), "host", "put", "--file", str(p), "--name", name],
                       capture_output=True, text=True)
    try:
        d = json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        d = {}
    if not d.get("ok"):
        fail("host put failed", detail=(r.stdout or r.stderr)[-600:])
    return d["url"]


def or_remote():
    if str(SKILL / "scripts" / "sf") not in sys.path:
        sys.path.insert(0, str(SKILL / "scripts" / "sf"))
    import remote  # the skill's SSH relay to OpenRouter (settings.local.json)
    return remote


def or_body(c: dict, clip_dir: Path, audio_mode: str) -> tuple[dict, float]:
    prompt, ims, vids, auds = refs(c, clip_dir)
    body = {"model": OR_MODEL, "prompt": prompt, "duration": int(c["duration"]), "resolution": "720p",
            "aspect_ratio": c.get("ratio", "16:9")}
    rs = [{"type": "image_url", "image_url": {"url": data_url(p)}} for p in ims]
    input_s = 0.0
    for k, p in enumerate(vids):
        url = data_url(p) if audio_mode == "data" else host_url(p, f"{c['id']}-v{k + 1}{p.suffix}")
        rs.append({"type": "video_url", "video_url": {"url": url}})
        input_s += ffdur(p)
    for k, p in enumerate(auds):
        url = data_url(p) if audio_mode == "data" else host_url(p, f"{c['id']}-a{k + 1}.wav")
        rs.append({"type": "audio_url", "audio_url": {"url": url}})
    if rs:
        body["input_references"] = rs
    return body, round((int(c["duration"]) + input_s) * VIDEO_USD_S, 4)


def video_body(c: dict, clip_dir: Path) -> tuple[dict, float]:
    prompt, ims, vids, auds = refs(c, clip_dir)
    body = {"model": VIDEO_MODEL, "prompt": prompt, "duration": int(c["duration"]), "ratio": c.get("ratio", "16:9")}
    if ims:
        body["reference_images"] = [{"file_id": upload(p)} for p in ims]
    if auds:
        body["reference_audios"] = [{"file_id": upload(p)} for p in auds]
    input_s = 0.0
    if vids:
        body["reference_videos"] = [{"file_id": upload(p)} for p in vids]
        input_s += sum(ffdur(p) for p in vids)
    if c.get("previous_video"):
        pv = c["previous_video"]
        body["previous_video"] = {"video_id": pv} if str(pv).startswith("video_") else {"file_id": upload(ROOT / pv)}
        input_s += float(c.get("previous_seconds") or 10)
    est = round((int(c["duration"]) + input_s) * VIDEO_USD_S, 4)
    return body, est


def beat_body(c: dict, clip_dir: Path, send: bool) -> tuple[dict, float]:
    prompt, ims, vids, auds = refs(c, clip_dir)
    if ims + vids + auds and not (c.get("reseller_ok") or project().get("reseller_ok")):
        fail("pictures, video and sound go to a reseller only with the director's words in reseller_ok (the clip's json or project.json)")
    if len(prompt) > 5000:
        fail(f"prompt is {len(prompt)} characters; BeatAPI takes 5000")
    if len(ims) + len(vids) + len(auds) > 20:
        fail("BeatAPI takes 20 references in all")

    def put(p: Path) -> str:
        if not send:
            return f"(upload) {p.name}"
        mime = "audio/wav" if p.suffix.lower() == ".wav" else mimetypes.guess_type(str(p))[0]
        # a neutral name: nothing about the film goes out with the file
        q = Path(clip_dir) / f"ref-{hashlib.sha256(p.read_bytes()).hexdigest()[:10]}{p.suffix.lower()}"
        q.write_bytes(p.read_bytes())
        try:
            d = http("POST", f"{BEAT}/files", beat_key(), q.read_bytes(), ctype=mime)
        finally:
            q.unlink()
        url = (d.get("data") or {}).get("url")
        return url or fail("BeatAPI upload returned no url", response=str(d)[:400])
    body = {"model": "muse-video-2", "prompt": prompt, "duration": int(c["duration"]), "resolution": "720p",
            "aspect_ratio": c.get("ratio", "16:9")}
    for k, ps in (("reference_images", ims), ("reference_videos", vids), ("reference_audios", auds)):
        if ps:
            body[k] = [put(p) for p in ps]
    return body, round(int(c["duration"]) * BEAT_USD_S, 4)


def beat_poll(a, c: dict, take: dict) -> None:
    while True:
        d = http("GET", f"{BEAT}/tasks/{take['job']}", beat_key()).get("data") or {}
        st = d.get("status")
        if st in ("succeeded", "failed", "cancelled") or not a.wait:
            break
        time.sleep(max(8, d.get("poll_after_seconds") or 8))
    take["status"] = st
    if st == "succeeded":
        dst = FILM / "clips" / c["id"] / f"take-{take['n']}.mp4"
        url = d["output"]["media"][0]["url"]
        if not url.startswith("https://"):
            fail("result link is not https", url=url[:120])
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r:  # no key goes here
            dst.write_bytes(r.read())
        take.update({"status": "delivered", "file": str(dst.relative_to(FILM)), "usage": d.get("usage")})
    elif st in ("failed", "cancelled"):
        take["error"] = f"{d.get('error_code')}: {d.get('error_message')}"
        ledger({"provider": "beatapi", "model": "muse-video-2", "scope": "clips", "item": c["id"], "take": take["n"],
                "job": take["job"], "est_usd": -take["est_usd"], "real_usd": None, "status": "credit", "error": take["error"]})
    save_clip(c)
    out({"ok": st not in ("failed", "cancelled"), "clip": c["id"], "take": take["n"], "status": take["status"],
         "file": take.get("file"), "usage": d.get("usage"), "error": take.get("error")})


def cmd_video_submit(a) -> None:
    c = load_clip(a.clip)
    clip_dir = FILM / "clips" / c["id"]
    clip_dir.mkdir(parents=True, exist_ok=True)
    via = a.via
    if via == "beat":
        body, est = beat_body(c, clip_dir, send=False)
        if not a.dry:
            gate(est, a.approved, c["id"])
            body, est = beat_body(c, clip_dir, send=True)
    else:
        body, est = video_body(c, clip_dir) if via == "meta" else or_body(c, clip_dir, a.audio)
    if a.dry:
        short = json.loads(json.dumps(body))
        for r in short.get("input_references") or []:
            for k in ("image_url", "audio_url", "video_url"):
                if k in r and r[k]["url"].startswith("data:"):
                    r[k]["url"] = r[k]["url"][:40] + f"...({len(r[k]['url']) // 1024} KB)"
        out({"ok": True, "dry": True, "via": via, "est_usd": est, "body": short})
    gate(est, a.approved, c["id"])
    if via == "meta":
        res = http("POST", f"{API}/videos", meta_key(), body)
        provider, model = "muse", VIDEO_MODEL
    elif via == "beat":
        res = http("POST", f"{BEAT}/videos/tasks", beat_key(), body).get("data") or {}
        if not res.get("id"):
            fail("BeatAPI returned no task id", response=str(res)[:600])
        provider, model = "beatapi", "muse-video-2"
    else:
        try:
            res = or_remote().call("submit", body=body)
        except Exception as e:  # noqa: BLE001  (the relay raises the skill's HTTPError)
            fail(f"openrouter submit refused: {str(e)[:1200]}")
        if not res.get("id"):
            fail("openrouter returned no job id", response=str(res)[:800])
        provider, model = "openrouter", OR_MODEL
    n = len(c.get("takes") or []) + 1
    take = {"n": n, "job": res["id"], "via": via, "status": res.get("status"), "est_usd": est,
            "submitted": time.time(), "prompt_sha": hashlib.sha256(body["prompt"].encode()).hexdigest()[:12],
            "approved": a.approved}
    c.setdefault("takes", []).append(take)
    save_clip(c)
    ledger({"provider": provider, "model": model, "scope": "clips", "item": c["id"], "take": n,
            "job": res["id"], "est_usd": est, "real_usd": None, "status": "submitted", "approved": a.approved})
    out({"ok": True, "clip": c["id"], "take": n, "job": res["id"], "est_usd": est, "spent_so_far": spent()})


def cmd_video_poll(a) -> None:
    c = load_clip(a.clip)
    take = (c.get("takes") or [None])[-1]
    if not take:
        fail("no take submitted")
    if take.get("via") == "openrouter":
        return or_poll(a, c, take)
    if take.get("via") == "beat":
        return beat_poll(a, c, take)
    key = meta_key()
    while True:
        res = http("GET", f"{API}/videos/{take['job']}", key)
        st = res.get("status")
        if st in ("completed", "failed") or not a.wait:
            break
        time.sleep(15)
    take["status"] = st
    if st == "completed":
        dst = FILM / "clips" / c["id"] / f"take-{take['n']}.mp4"
        dst.write_bytes(http("GET", f"{API}/videos/{take['job']}/content", key, raw=True))
        take.update({"status": "delivered", "file": str(dst.relative_to(FILM)), "seconds": res.get("seconds"),
                     "size": res.get("size")})
        ledger({"provider": "muse", "model": VIDEO_MODEL, "scope": "clips", "item": c["id"], "take": take["n"],
                "job": take["job"], "est_usd": 0, "real_usd": 0, "status": "delivered-note",
                "note": "cost counted on the submitted line"})
    elif st == "failed":
        take["error"] = res.get("error")
        # a failed render is not billed: zero the submitted line's estimate by a correcting entry
        ledger({"provider": "muse", "model": VIDEO_MODEL, "scope": "clips", "item": c["id"], "take": take["n"],
                "job": take["job"], "est_usd": -take["est_usd"], "real_usd": None, "status": "credit",
                "error": res.get("error")})
    save_clip(c)
    out({"ok": st != "failed", "clip": c["id"], "take": take["n"], "status": take["status"],
         "file": take.get("file"), "error": take.get("error")})


def or_poll(a, c: dict, take: dict) -> None:
    rem = or_remote()
    while True:
        res = rem.call("poll", take["job"])
        st = res.get("status")
        if st in ("completed", "failed", "cancelled") or not a.wait:
            break
        time.sleep(20)
    cost = (res.get("usage") or {}).get("cost")
    take["status"] = st
    if st == "completed":
        dst = FILM / "clips" / c["id"] / f"take-{take['n']}.mp4"
        rem.download(take["job"], dst)
        take.update({"status": "delivered", "file": str(dst.relative_to(FILM)), "real_usd": cost})
    elif st in ("failed", "cancelled"):
        take["error"] = res.get("error")
    if st in ("completed", "failed", "cancelled"):
        # settle: replace the estimate with the provider's reported cost (0 when it reports none on a failure)
        real = float(cost) if cost is not None else (None if st == "completed" else 0.0)
        if real is not None:
            ledger({"provider": "openrouter", "model": OR_MODEL, "scope": "clips", "item": c["id"],
                    "take": take["n"], "job": take["job"], "est_usd": round(real - take["est_usd"], 4),
                    "real_usd": None, "status": "settle", "provider_cost": cost})
    save_clip(c)
    out({"ok": st not in ("failed", "cancelled"), "clip": c["id"], "take": take["n"], "status": take["status"],
         "file": take.get("file"), "provider_cost": cost, "error": take.get("error")})


def cmd_spend(a) -> None:
    by = {}
    for e in ledger_entries():
        if e.get("status") in ("failed", "refused", "delivered-note"):
            continue
        k = e.get("provider")
        v = e.get("real_usd") if e.get("real_usd") is not None else e.get("est_usd") or 0
        by[k] = round(by.get(k, 0) + float(v), 4)
    b = project().get("budget") or {}
    out({"ok": True, "by_provider": by, "total": round(sum(by.values()), 4), "cap": b.get("usd_cap"),
         "note": "Muse video cost = duration x $0.08 (the documented billing); OpenAI from returned usage"})


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("upload"); u.add_argument("file")
    for name in ("image", "oimage"):
        i = sub.add_parser(name)
        i.add_argument("--prompt-file", required=True); i.add_argument("--out", required=True)
        i.add_argument("--size"); i.add_argument("--ref", action="append"); i.add_argument("--n", type=int, default=1)
        i.add_argument("--item", required=True); i.add_argument("--approved")
        if name == "oimage":
            i.add_argument("--model", default="gpt-image-2.6-flare"); i.add_argument("--quality", default="high")
    mi = sub.add_parser("mimage", help="Muse Image 2 on OpenRouter through the SSH relay")
    mi.add_argument("--prompt-file", required=True); mi.add_argument("--out", required=True)
    mi.add_argument("--ref", action="append"); mi.add_argument("--n", type=int, default=1)
    mi.add_argument("--aspect", default="16:9"); mi.add_argument("--size", help="image_config.image_size, e.g. 2K")
    mi.add_argument("--item", required=True); mi.add_argument("--approved")
    v = sub.add_parser("video"); v.add_argument("action", choices=["submit", "poll"])
    v.add_argument("--clip", required=True); v.add_argument("--approved"); v.add_argument("--wait", action="store_true")
    v.add_argument("--dry", action="store_true")
    v.add_argument("--via", choices=["openrouter", "meta", "beat"], default="openrouter")
    v.add_argument("--audio", choices=["data", "host"], default="data",
                   help="audio references as data: URLs, or HTTPS links on the secret-gist host (needs the director's ok)")
    sub.add_parser("spend")
    a = ap.parse_args()
    try:
        if a.cmd == "upload":
            out({"ok": True, "file_id": upload(Path(a.file))})
        elif a.cmd == "image":
            cmd_image(a)
        elif a.cmd == "oimage":
            cmd_oimage(a)
        elif a.cmd == "mimage":
            cmd_mimage(a)
        elif a.cmd == "video":
            cmd_video_submit(a) if a.action == "submit" else cmd_video_poll(a)
        else:
            cmd_spend(a)
    except RuntimeError as e:
        fail(str(e))


if __name__ == "__main__":
    main()
