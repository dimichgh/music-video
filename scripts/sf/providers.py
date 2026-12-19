"""Paid providers, stdlib only: OpenAI Images, Google Veo (Gemini API), OpenRouter (video + images).

Facts and prices as of 2026-10-10 are in references/providers.md, with their sources. Nothing
here spends on its own: callers go through spend.gate() first and write a ledger line per call.
Keys come from common.get_key() and are only ever placed in a request header.
"""
from __future__ import annotations

import base64
import json
import re
import mimetypes
import time
import urllib.error
import urllib.request
from pathlib import Path

from common import fail, get_key, log

UA = "songfilm/0.1"


class HTTPError(Exception):
    def __init__(self, code: int, body: str):
        super().__init__(f"HTTP {code}: {body[:600]}")
        self.code, self.body = code, body


KEYISH = re.compile(r"\b(sk-[A-Za-z0-9_\-*]{6,}|AIza[A-Za-z0-9_\-*]{6,}|Bearer\s+[A-Za-z0-9_\-.*]{6,})")


def redact(text: str) -> str:
    """Providers echo a masked key in auth errors (sk-proj-****abcd): keep even that out of logs."""
    return KEYISH.sub("[key redacted]", text)


def http(method: str, url: str, headers: dict, body: dict | None = None, timeout: int = 300,
         raw: bool = False):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"User-Agent": UA, **({"Content-Type": "application/json"} if data else {}),
                                          **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = r.read()
    except urllib.error.HTTPError as e:
        raise HTTPError(e.code, redact(e.read().decode("utf-8", "replace"))) from None
    return payload if raw else json.loads(payload or b"{}")


def b64(path: Path) -> tuple[str, str]:
    mime = mimetypes.guess_type(str(path))[0] or "image/png"
    return base64.b64encode(Path(path).read_bytes()).decode(), mime


def data_url(path: Path) -> str:
    data, mime = b64(path)
    return f"data:{mime};base64,{data}"


# ============================================================================ OpenAI Images

OPENAI_IMAGE_MODEL = "gpt-image-2.5-flare"          # everyday generation
OPENAI_EDIT_MODEL = "gpt-image-2.5-sunburst"        # precision edits (also the endpoint default)
# $ per image for gpt-image-2.5, derived from the docs' token calculator at $30/M image-output tokens
OPENAI_PRICE = {("1536x864", "low"): 0.004, ("1536x864", "medium"): 0.008, ("1536x864", "high"): 0.032,
                ("1536x864", "xhigh"): 0.058, ("1536x864", "max"): 0.129,
                ("2048x1152", "low"): 0.005, ("2048x1152", "medium"): 0.011, ("2048x1152", "high"): 0.042,
                ("2048x1152", "xhigh"): 0.075, ("2048x1152", "max"): 0.170,
                ("1024x1536", "high"): 0.041, ("1536x1024", "high"): 0.041, ("1024x1024", "high"): 0.053}


def openai_price(size: str, quality: str) -> float:
    return OPENAI_PRICE.get((size, quality), 0.08)


def openai_usage_usd(usage: dict | None) -> float | None:
    """Cost from the usage the provider returned: $5/M text in, $8/M image in, $30/M image out."""
    if not usage:
        return None
    ind = usage.get("input_tokens_details") or {}
    text_in = ind.get("text_tokens", usage.get("input_tokens", 0) - ind.get("image_tokens", 0))
    img_in = ind.get("image_tokens", 0)
    out = usage.get("output_tokens", 0)
    return round(text_in * 5e-6 + img_in * 8e-6 + out * 30e-6, 4)


def openai_generate(prompt: str, size: str, quality: str, n: int = 1, model: str | None = None) -> tuple[list[bytes], dict]:
    key = get_key("OPENAI_API_KEY")
    body = {"model": model or OPENAI_IMAGE_MODEL, "prompt": prompt, "size": size, "quality": quality, "n": n,
            "output_format": "png", "moderation": "auto"}
    res = http("POST", "https://api.openai.com/v1/images/generations", {"Authorization": f"Bearer {key}"}, body,
               timeout=600)
    return [base64.b64decode(d["b64_json"]) for d in res.get("data", [])], {"usage": res.get("usage"),
                                                                            "model": body["model"]}


def openai_edit(images: list[Path], prompt: str, size: str, quality: str, model: str | None = None,
                mask: Path | None = None, n: int = 1) -> tuple[list[bytes], dict]:
    key = get_key("OPENAI_API_KEY")
    body = {"model": model or OPENAI_EDIT_MODEL, "prompt": prompt, "size": size, "quality": quality, "n": n,
            "images": [{"image_url": data_url(p)} for p in images], "output_format": "png"}
    if mask:
        body["mask"] = {"image_url": data_url(mask)}
    res = http("POST", "https://api.openai.com/v1/images/edits", {"Authorization": f"Bearer {key}"}, body,
               timeout=600)
    return [base64.b64decode(d["b64_json"]) for d in res.get("data", [])], {"usage": res.get("usage"),
                                                                            "model": body["model"]}


# ============================================================================ Google Veo

GEMINI = "https://generativelanguage.googleapis.com/v1beta"
VEO_MODELS = {"veo-3.1-generate-preview": {"720p": 0.40, "1080p": 0.40, "4k": 0.60},
              "veo-3.1-fast-generate-preview": {"720p": 0.10, "1080p": 0.12, "4k": 0.30},
              "veo-3.1-lite-generate-preview": {"720p": 0.05, "1080p": 0.08}}
VEO_DEFAULT = "veo-3.1-fast-generate-preview"


def veo_price(model: str, resolution: str, seconds: float) -> float:
    per = VEO_MODELS.get(model, {}).get(resolution)
    if per is None:
        fail(f"no price for {model} at {resolution}", known=VEO_MODELS)
    return round(per * seconds, 3)


def veo_check(model: str, duration: int, resolution: str, refs: int = 0, last_frame: bool = False) -> list[str]:
    errs = []
    if model not in VEO_MODELS:
        errs.append(f"unknown Veo model {model} (known: {', '.join(VEO_MODELS)})")
    if duration not in (4, 6, 8):
        errs.append("Veo duration must be 4, 6 or 8 s")
    if resolution in ("1080p", "4k") and duration != 8:
        errs.append(f"{resolution} needs an 8 s clip")
    if resolution not in VEO_MODELS.get(model, {}):
        errs.append(f"{model} has no {resolution}")
    if refs and (duration != 8 or "lite" in model):
        errs.append("reference images need 8 s and a non-Lite model")
    return errs


def _veo_image(path: Path, form: str) -> dict:
    data, mime = b64(path)
    if form == "sdk":     # what the official python-genai SDK sends to the Gemini API
        return {"bytesBase64Encoded": data, "mimeType": mime}
    return {"inlineData": {"mimeType": mime, "data": data}}   # the REST docs' examples


def veo_submit(model: str, prompt: str, image: Path | None, duration: int, resolution: str, aspect: str = "16:9",
               last_frame: Path | None = None, refs: list[Path] | None = None, negative: str | None = None) -> dict:
    key = get_key("GEMINI_API_KEY")
    last_err = None
    for form in ("sdk", "rest"):   # Google's own sources disagree on the image encoding; a 400 is not billed
        inst: dict = {"prompt": prompt}
        if image and not refs:
            inst["image"] = _veo_image(image, form)
        if last_frame:
            inst["lastFrame"] = _veo_image(last_frame, form)
        if refs:
            inst["referenceImages"] = [{"image": _veo_image(r, form), "referenceType": "asset"} for r in refs]
        params = {"aspectRatio": aspect, "resolution": resolution, "durationSeconds": int(duration),
                  "personGeneration": "allow_adult"}
        if negative:
            params["negativePrompt"] = negative
        try:
            res = http("POST", f"{GEMINI}/models/{model}:predictLongRunning", {"x-goog-api-key": key},
                       {"instances": [inst], "parameters": params}, timeout=300)
            if not res.get("name"):
                fail("Veo returned no operation name", response=str(res)[:500])
            return {"job": res["name"], "encoding": form}
        except HTTPError as e:
            last_err = e
            if e.code == 400 and any(s in e.body for s in ("Unknown name", "Invalid JSON payload", "inlineData",
                                                           "bytesBase64Encoded", "not supported")):
                log(f"veo: request form '{form}' refused ({e.body[:160]}); trying the other form")
                continue
            raise
    raise last_err


def veo_poll(job: str) -> dict:
    key = get_key("GEMINI_API_KEY")
    res = http("GET", f"{GEMINI}/{job}", {"x-goog-api-key": key}, timeout=120)
    if not res.get("done"):
        return {"status": "running"}
    if res.get("error"):
        return {"status": "failed", "error": res["error"]}
    gvr = (res.get("response") or {}).get("generateVideoResponse") or {}
    samples = gvr.get("generatedSamples") or []
    if not samples:
        return {"status": "declined", "filtered": gvr.get("raiMediaFilteredCount"),
                "reasons": gvr.get("raiMediaFilteredReasons")}
    return {"status": "done", "uri": samples[0]["video"]["uri"]}


def veo_download(uri: str, dst: Path) -> None:
    key = get_key("GEMINI_API_KEY")
    data = http("GET", uri, {"x-goog-api-key": key}, timeout=600, raw=True)   # urllib follows redirects
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)


# ============================================================================ OpenRouter

OPENROUTER = "https://openrouter.ai/api/v1"


def _or_headers() -> dict:
    return {"Authorization": f"Bearer {get_key('OPENROUTER_API_KEY')}", "X-Title": "songfilm"}


def openrouter_video_models() -> list[dict]:
    return http("GET", f"{OPENROUTER}/videos/models", {}, timeout=60).get("data", [])


RES_DIMS = {"480p": (854, 480), "720p": (1280, 720), "768p": (1366, 768), "1080p": (1920, 1080),
            "2k": (2560, 1440), "4k": (3840, 2160)}


def openrouter_video_price(m: dict, resolution: str, seconds: float, audio: bool = False, images: int = 0,
                           video_in_s: float = 0) -> float | None:
    """$ for one clip from a GET /videos/models entry's pricing_skus; None when the SKU shape is unknown.
    Token-priced models (Seedance) bill w x h x 24 / 1024 tokens per second of output. With a reference video
    the rate is the cheaper `video_tokens_with_video_input`, and BytePlus also bills the input's seconds: the
    estimate counts them (OpenRouter may not; a pilot's usage.cost settles it)."""
    sk = {k.lower(): float(v) for k, v in (m.get("pricing_skus") or {}).items()}
    r, au = resolution.lower(), "with_audio" if audio else "without_audio"

    def first(*names):
        return next((sk[n] for n in names if n in sk), None)

    tok = first(f"video_tokens_{r}", "video_tokens" if audio else "video_tokens_without_audio", "video_tokens")
    if video_in_s:
        tok = first(f"video_tokens_{r}_with_video_input", "video_tokens_with_video_input") or tok
    if tok is not None:
        w, h = RES_DIMS.get(r, (1280, 720))
        per_s = tok * w * h * 24 / 1024
        seconds = seconds + video_in_s
    else:
        per_s = first(f"duration_seconds_{au}_{r}", f"duration_seconds_{au}", f"image_to_video_duration_seconds_{r}",
                      f"duration_seconds_{r}", "duration_seconds")
        if per_s is None:
            cents = first(f"cents_per_video_output_second_{r}", f"cents_per_second_output_{r}", "cents_per_second_output")
            per_s = cents / 100 if cents is not None else None
    if per_s is None:
        return None
    return round(per_s * seconds + images * (first("cents_per_image_input") or 0) / 100, 3)


def openrouter_video_body(model: str, prompt: str, duration: int, resolution: str, aspect: str = "16:9",
                          first_frame: str | None = None, image_refs: list[str] | None = None,
                          audio_url: str | None = None, generate_audio: bool | None = None,
                          seed: int | None = None, video_urls: list[str] | None = None) -> dict:
    """The POST /videos body. Sung clips must NOT send `first_frame`: frame_images take precedence and the
    audio reference is then ignored. Send the plate as an image reference plus the clean vocal window as
    audio_url. The same holds for a reference video (a previs): reference mode only, HTTPS only."""
    body: dict = {"model": model, "prompt": prompt, "duration": int(duration), "resolution": resolution,
                  "aspect_ratio": aspect}
    if first_frame:
        body["frame_images"] = [{"type": "image_url", "image_url": {"url": first_frame}, "frame_type": "first_frame"}]
    refs = [{"type": "image_url", "image_url": {"url": u}} for u in image_refs or []]
    if audio_url:
        if not audio_url.startswith("https://"):
            fail("audio references go by HTTPS URL (data: URIs are rejected for audio)")
        if first_frame:
            fail("a first frame drops the audio reference: send the plate as an image reference instead")
        refs.append({"type": "audio_url", "audio_url": {"url": audio_url}})
    for u in video_urls or []:
        if not u.startswith("https://"):
            fail("video references go by HTTPS URL (data: URIs are refused): `sf host put`")
        if first_frame:
            fail("a first frame drops the video reference: send the plate as an image reference instead")
        refs.append({"type": "video_url", "video_url": {"url": u}})
    if refs:
        body["input_references"] = refs
    if generate_audio is not None:
        body["generate_audio"] = generate_audio
    if seed is not None:
        body["seed"] = seed
    return body


def openrouter_video_submit(body: dict) -> dict:
    res = http("POST", f"{OPENROUTER}/videos", _or_headers(), body, timeout=300)
    if not res.get("id"):
        fail("OpenRouter returned no job id", response=str(res)[:500])
    return {"job": res["id"]}


def openrouter_video_status(res: dict) -> dict:
    """A GET /videos/{id} response → running | done | failed | cancelled, with the provider's cost."""
    st = res.get("status")
    cost = (res.get("usage") or {}).get("cost")
    if st in ("pending", "queued", "in_progress"):
        return {"status": "running"}
    if st == "completed":
        return {"status": "done", "real_usd": cost, "generation_id": res.get("generation_id")}
    return {"status": "cancelled" if st == "cancelled" else "failed", "error": res.get("error"), "real_usd": cost}


def openrouter_video_poll(job: str) -> dict:
    return openrouter_video_status(http("GET", f"{OPENROUTER}/videos/{job}", _or_headers(), timeout=120))


def openrouter_video_download(job: str, dst: Path) -> None:
    data = http("GET", f"{OPENROUTER}/videos/{job}/content?index=0", _or_headers(), timeout=600, raw=True)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)


def openrouter_image(model: str, prompt: str, images: list[Path], aspect: str = "16:9") -> tuple[list[bytes], dict]:
    content = [{"type": "text", "text": prompt}] + [{"type": "image_url", "image_url": {"url": data_url(p)}}
                                                     for p in images]
    res = http("POST", f"{OPENROUTER}/chat/completions", _or_headers(),
               {"model": model, "modalities": ["image", "text"], "messages": [{"role": "user", "content": content}],
                "image_config": {"aspect_ratio": aspect}}, timeout=600)
    out = []
    for im in (res.get("choices") or [{}])[0].get("message", {}).get("images", []) or []:
        url = im.get("image_url", {}).get("url", "")
        if url.startswith("data:"):
            out.append(base64.b64decode(url.split(",", 1)[1]))
        elif url:
            out.append(http("GET", url, {}, raw=True))
    return out, {"usage": res.get("usage"), "model": model, "id": res.get("id")}


def openrouter_key_usage() -> dict:
    d = http("GET", f"{OPENROUTER}/key", _or_headers(), timeout=60).get("data", {})
    return {k: d.get(k) for k in ("usage", "usage_daily", "usage_monthly", "limit", "limit_remaining")}


# ============================================================================ reachability

def reachable(url: str) -> str:
    """'ok' (the provider answered, even 401/403 JSON), 'blocked' (a network filter's HTML page),
    or 'unreachable'."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return "ok"
    except urllib.error.HTTPError as e:
        body = e.read()[:4000].decode("utf-8", "replace")
        ctype = e.headers.get("content-type", "")
        if "json" in ctype or body.lstrip().startswith("{"):
            return "ok"
        return "blocked"
    except Exception:
        return "unreachable"


ENDPOINTS = {"openai": "https://api.openai.com/v1/models",
             "google": f"{GEMINI}/models",
             "openrouter": f"{OPENROUTER}/models"}


def wait(poll, job: str, every: float = 15, timeout: float = 1800) -> dict:
    t0 = time.time()
    while True:
        st = poll(job)
        if st["status"] != "running":
            return st
        if time.time() - t0 > timeout:
            return {"status": "timeout"}
        time.sleep(every)
