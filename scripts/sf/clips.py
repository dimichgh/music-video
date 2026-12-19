"""clips: moving shots, one file per clip (clips/<id>.json), from draft to delivered.

    sf.py clips models   [--refresh]                         OpenRouter's video models: price/s, durations, inputs
    sf.py clips new      --project P --shot s012 [--kind motion|sung] [--provider veo|openrouter] [--model M]
                         [--duration N] [--clip ID] [--start IMAGE] [--previs] [--ref IMAGE ...]
    sf.py clips window   --project P --clip w-s031          the clean vocal window (sung clips)
    sf.py clips lock     --project P --clip c-s012 [--prompt-file F] [--audio-url URL]
    sf.py clips estimate --project P                        planned seconds x price (budget x2 for retakes)
    sf.py clips submit   --project P [--only ids] [--dry-run] [--wait]   behind the spend gate
    sf.py clips poll     --project P [--wait]               downloads finished takes to clips/<id>/take-N.mp4
    sf.py clips list     --project P

Providers: `veo` (Gemini API, direct; motion clips only: Veo takes no audio, so it cannot lip
sync) and `openrouter` (Seedance, Kling, Veo, Wan …; through settings.local.json's SSH relay when
this machine can't reach openrouter.ai). Sung clips need Seedance 2.x in REFERENCE mode: the plate
as an image reference plus the clean vocal window as an HTTPS audio URL; a first frame would drop
the audio. One approval pays for one take; never resubmit a request that got a job id.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import time
from pathlib import Path

import numpy as np

from common import SKILL_ROOT, Fail, Project, emit, fail, file_sha, log, norm_token, now, read_json, sha, write_json
from spend import gate

OR_CACHE = SKILL_ROOT / ".cache" / "or_video_models.json"
OR_PRICE_PER_S = {  # fallback only, 720p $/s on 2026-10-10; the live list (`clips models`) wins
    "bytedance/seedance-2.5": 0.231, "bytedance/seedance-2.0": 0.151, "bytedance/seedance-2.0-fast": 0.091,
    "google/veo-3.1-fast": 0.08, "kwaivgi/kling-v3.0-pro": 0.112, "alibaba/wan-3.0": 0.10}
OR_DEFAULT = {"motion": "bytedance/seedance-2.5", "sung": "bytedance/seedance-2.5"}
LIPSYNC = re.compile(r"^bytedance/seedance-2")   # copies an audio reference into its soundtrack

MOTION_TEMPLATE = """[Story beat] TODO: who, where, which moment of the story, in one sentence.
[First frame] The image is the first frame. It defines the people, their faces and wardrobe, the set, the light and the camera direction; keep all of them exactly.
[Timeline]
0-2s: TODO blocking at 0 s, then the main action, tied to what the music does here.
2-4s: TODO the reaction, and the end state.
[Camera] TODO shot size, angle, one move with a start, a direction and an end.
[Performance] Nobody speaks or sings; mouths stay closed or relaxed.
[Requirements] The same people throughout, natural anatomy, five fingers, normal eyes. No subtitles, captions, signs, letters, logos, watermarks or any on-screen text."""

SHOTS_TEMPLATE = """[Story beat] TODO: who, where, which moment of the story, in one sentence.
[Look] Every shot keeps the people, wardrobe, set, light and style of the first frame: TODO the style in a few words.
{s1} TODO one camera move (handheld, locked, tracking …), then the action from the first frame: body parts, speed, force, contact, and where it ends.
{s2} Cut to TODO a new angle (an insert, a reaction, a POV or a reverse), one camera move, the action and its end.
[Requirements] Real-time speed. Facial and body proportions stable, limb anatomy natural, motion continuous, with no stiffness, clipping, stuttering or distorted limbs; all movement follows real-world physics. Nobody speaks or sings. No subtitles, captions, signs, letters, logos, watermarks or any on-screen text."""   # references/action-and-camera.md


def motion_template(provider: str, model: str, dur: int) -> str:
    """Seedance cuts inside one clip on shot labels: 2.0 follows `Shot N:` but not timestamps, 2.5 takes whole-second
    ranges. Other models get the timeline template."""
    if provider != "openrouter" or not str(model).startswith("bytedance/seedance-2"):
        return MOTION_TEMPLATE
    if str(model).startswith("bytedance/seedance-2.5"):
        h = max(1, dur // 2)
        return SHOTS_TEMPLATE.format(s1=f"Shot 1 | 0-{h}s:", s2=f"Shot 2 | {h}-{dur}s:")
    return SHOTS_TEMPLATE.format(s1="Shot 1:", s2="Shot 2:")


PREVIS_TEMPLATE = """Opening frame is [Image 1]: keep its composition, people, wardrobe, set, light, colours and materials exactly. Refer to the camera movement and the subject paths in [Video 1] to generate the shot, matching its path, speed and timing. [Video 1] is a grey-box previs that supplies only camera, framing and blocking; every surface, material and light comes from [Image 1]. TODO map each stand-in to [Image 1]: the light grey figure is ...; the grey blocks are ...
[Story beat] TODO: who, where, which moment of the story, in one sentence.
[Performance] Nobody speaks or sings; mouths stay closed or relaxed.
[Requirements] The same people throughout, natural anatomy, five fingers. One continuous shot, no cuts. No subtitles, captions, signs, letters, logos, watermarks or any on-screen text."""
PREVIS_MODEL = "bytedance/seedance-2.0"

SUNG_TEMPLATE = """Use @Image1 as the first frame. @Image1 sings @Audio1: TODO who, where, the performance in one line. The output soundtrack is @Audio1 itself, copied sample for sample: do not re-sing it, and add no music, harmonies or sound effects. In @Audio1 the singer sings "{words}"; the lips form each word exactly when it sounds. TODO one line of framing and light. One continuous shot, no cuts. Only the singer sings. No text, letters or logos."""


def clip_path(p: Project, cid: str) -> Path:
    return p.path("clips", f"{cid}.json")


def load_clip(p: Project, cid: str) -> dict:
    c = read_json(clip_path(p, cid))
    if not c:
        fail(f"no clip {cid}")
    return c


def all_clips(p: Project) -> list[dict]:
    return [json.loads(f.read_text()) for f in sorted(p.path("clips").glob("*.json"))]


def say(ws: list) -> str:
    """The words as sung, for a prompt: sheet punctuation kept, quote marks dropped."""
    return " ".join(w["w"].strip('“”"«»') for w in ws)


# ============================================================================ models and prices

def or_models(refresh: bool = False) -> dict:
    """{model id: entry} from OpenRouter's GET /videos/models (no key needed), cached for a week."""
    d = read_json(OR_CACHE)
    if refresh or not d or time.time() - d.get("fetched", 0) > 7 * 86400:
        try:
            import remote
            if remote.via_ssh():
                data = remote.call("models", timeout=120).get("data")
            else:
                from providers import openrouter_video_models
                data = openrouter_video_models()
            if data:
                d = {"fetched": time.time(), "data": data}
                write_json(OR_CACHE, d)
        except Exception as e:  # noqa: BLE001 - offline: an old list beats none
            log(f"could not refresh OpenRouter's model list: {e}")
    return {m["id"]: m for m in (d or {}).get("data", [])}


def price(provider: str, model: str, resolution: str, seconds: float, audio: bool = False, images: int = 0,
          video_in_s: float = 0) -> float:
    if provider == "veo":
        from providers import veo_price
        return veo_price(model, resolution, seconds)
    from providers import openrouter_video_price
    m = or_models().get(model)
    usd = openrouter_video_price(m, resolution, seconds, audio, images, video_in_s) if m else None
    if usd is None:
        per = OR_PRICE_PER_S.get(model)
        if per is None:
            fail(f"no price for {model} at {resolution}", hint="sf.py clips models --refresh")
        usd = round(per * seconds * (0.45 if resolution == "480p" else 1), 3)
    return usd


def cmd_models(a) -> dict:
    from providers import openrouter_video_price
    rows = []
    for mid, m in sorted(or_models(a.refresh).items()):
        per = openrouter_video_price(m, "720p", 1) or openrouter_video_price(m, (m.get("supported_resolutions") or ["720p"])[0], 1)
        d = m.get("supported_durations") or []
        rows.append(f"{mid:<36} ${per if per is not None else float('nan'):.3f}/s  "
                    f"{(str(min(d)) + '-' + str(max(d)) + 's') if d else '?':<7} {','.join(m.get('supported_resolutions') or [])}"
                    f"  frames:{','.join(m.get('supported_frame_images') or []) or '-'}"
                    f"{'  lip-sync' if LIPSYNC.match(mid) else ''}")
    d = read_json(OR_CACHE) or {}
    return {"models": rows, "fetched": time.strftime("%Y-%m-%d", time.localtime(d.get("fetched", 0))),
            "veo_direct": "veo-3.1-generate-preview $0.40/s · veo-3.1-fast-generate-preview $0.10/s (720p) · "
                          "veo-3.1-lite-generate-preview $0.05/s (720p); 4, 6 or 8 s; no audio input"}


# ============================================================================ new

def sung_window(words: list, t_first: float, t_last_end: float) -> tuple[float, int]:
    """Start in the word gap 0.3-0.7 s before the first word; 4-8 whole seconds."""
    prev_end = max((w["t1"] for w in words if w["t1"] <= t_first + 1e-3), default=0.0)
    start = max(t_first - 0.5, prev_end + 0.05, 0.0)
    dur = int(min(8, max(4, math.ceil(t_last_end - start + 0.3))))
    return round(start, 3), dur


def sung_phrases(words: list) -> list[list]:
    """Phrases as sung, not as written: a gap over 0.6 s (0.35 s across a line break) starts a new one."""
    out: list[list] = []
    for w in words:
        if out:
            gap = w["t0"] - out[-1][-1]["t1"]
            if gap <= 0.35 or (gap <= 0.6 and w["line"] == out[-1][-1]["line"]):
                out[-1].append(w)
                continue
        out.append([w])
    return out


def cmd_new(p: Project, a) -> dict:
    b = read_json(p.path("board", "shots.json"))
    shot = next((s for s in b["shots"] if s["id"] == a.shot), None) if b else None
    if not shot:
        fail(f"no shot {a.shot}")
    kind = a.kind or ("sung" if shot.get("motion_tier") == "sung" else "motion")
    previs = None
    if getattr(a, "previs", False):
        if kind == "sung":
            fail("a previs drives a motion clip; sung clips take the vocal window as their reference")
        previs = p.path("previs", f"{a.shot}.mp4")
        if not previs.exists():
            fail(f"no previs for {a.shot}", hint=f"write previs/{a.shot}.json, then `sf previs --shot {a.shot}`")
        a.provider = "openrouter"
        a.model = a.model or p.get("motion.previs_model") or PREVIS_MODEL
    provider = a.provider or ("openrouter" if kind == "sung" else p.get("motion.provider", "veo"))
    if kind == "sung" and provider == "veo":
        fail("Veo takes no audio, so it cannot lip sync: sung clips go to Seedance on OpenRouter")
    from providers import VEO_DEFAULT
    if a.model:
        model = a.model
    elif provider == "veo":
        model = p.get("motion.veo_model") or VEO_DEFAULT
    else:
        model = (p.get("motion.openrouter_model") if kind == "motion" else None) or OR_DEFAULT[kind]
    picks = read_json(p.path("plates", "picks.json"), {}) or {}
    start = a.start or (picks.get(shot.get("plate") or "", {}) or {}).get("file")
    if not start:
        fail(f"{a.shot}: no picked plate for '{shot.get('plate')}'", hint="plates pick first, or --start <image>")
    wj = p.load("analysis/words.json", required=False) or {"words": []}
    words = [w for w in wj["words"] if w["t0"] is not None]
    L = shot["t1"] - shot["t0"]
    cid = a.clip or f"{'w' if kind == 'sung' else 'c'}-{a.shot}"
    if clip_path(p, cid).exists():
        fail(f"{cid} exists", hint=f"edit clips/{cid}.json, or name another clip of this shot with --clip")
    parent = None
    mm = re.match(r"^(.+)-c\d+$", cid)
    if mm and clip_path(p, mm.group(1)).exists():
        parent = mm.group(1)
        if not a.start:
            fail(f"{cid} is a cover of {parent}: it starts from {parent}'s take at the cut, not from the plate",
                 hint="ffmpeg -ss <clip time of the cut> -i clips/<parent>/take-N.mp4 -frames:v 1 "
                      "clips/<parent>/cut-N.png, then pass --start clips/<parent>/cut-N.png")
    resolution = a.resolution or p.get("motion.resolution", "720p")
    alt = getattr(a, "alt_of", None)
    if alt and (load_clip(p, alt).get("shot") != a.shot):
        fail(f"{alt} is not a clip of {a.shot}")
    c = {"id": cid, "shot": a.shot, "kind": kind, "provider": provider, "model": model, "start": start,
         "status": "draft", "resolution": resolution, "aspect": "16:9" if p.size[0] >= p.size[1] else "9:16",
         "takes": [], "covers": [], "parent": parent, "created": now(), **({"alt_of": alt} if alt else {}),
         **({"sound": True} if getattr(a, "sound", False) else {})}
    notes = []
    if kind == "sung":
        needed = [ph for ph in sung_phrases(words) if any(shot["t0"] - 0.02 <= w["t0"] < shot["t1"] for w in ph)]
        if not needed:
            fail(f"{a.shot} has no sung words")
        t0, dur = sung_window(words, needed[0][0]["t0"], needed[-1][-1]["t1"])
        dur = a.duration or dur
        win = [w for ph in needed for w in ph if w["t0"] < t0 + dur - 0.08]   # other phrases stay muted
        if win[-1]["t1"] > t0 + dur or len(win) < sum(len(ph) for ph in needed):
            notes.append(f"the phrase runs past the window's end (at '{win[-1]['w']}'): split the shot")
        if len(needed) > 1:
            notes.append(f"the shot holds {len(needed)} sung phrases: two phrases are two windows")
        c.update(song_t0=t0, duration=dur, needed=[round(shot["t0"], 3), round(shot["t1"], 3)],
                 word_ids=[w["i"] for w in win], words=say(win),
                 window={"t0": t0, "t1": round(t0 + dur, 3), "mode": "clean", "file": f"audio/windows/{cid}.wav",
                         "url": a.audio_url},
                 prompt=SUNG_TEMPLATE.format(words=say(win)))
    else:
        if provider == "veo":
            allowed = [4, 6, 8]
        else:
            allowed = sorted((or_models().get(model) or {}).get("supported_durations") or range(4, 16))
        dur = a.duration or next((d for d in allowed if d >= L - 1e-3), allowed[-1])
        c.update(song_t0=round(shot["t0"], 3), duration=int(dur), words=None, window=None,
                 prompt=motion_template(provider, model, int(dur)))
        if previs:
            from common import ffprobe
            pdur = float(ffprobe(previs)["format"]["duration"])
            c.update(prompt=PREVIS_TEMPLATE, ref_video={"file": p.rel(previs), "sha": file_sha(previs), "url": None,
                                                        "seconds": round(pdur, 2)})
            if abs(pdur - dur) > 0.1:
                notes.append(f"the previs runs {pdur:.1f} s, the clip {dur} s: render the previs at the clip's length")
        if L > dur + 0.05:
            notes.append(f"the shot runs {L:.1f} s, the clip {dur} s: hold the last frame, slow it, or split the shot")
        if provider == "veo" and shot.get("framing") in ("CU", "ECU", "MCU") and any(
                shot["t0"] <= w["t0"] < shot["t1"] for w in words):
            notes.append("words are sung over this close shot; Veo can't lip sync, so keep mouths out of frame or closed")
    if getattr(a, "ref", None):
        if not (kind == "sung" or c.get("ref_video")):
            fail("--ref needs reference mode (--previs, or a sung clip): a first frame takes no other images")
        refs = [Path(r).expanduser() if Path(r).expanduser().is_absolute() else p.path(r) for r in a.ref]
        if missing := [str(r) for r in refs if not r.exists()]:
            fail("no such image", files=missing)
        c["refs"] = [{"file": p.rel(r), "sha": file_sha(r)} for r in refs]
    if notes:
        c["notes"] = notes
    c["est_usd"] = price(provider, model, resolution, c["duration"], audio=(kind == "sung" or bool(c.get("sound"))),
                         images=1 + len(c.get("refs", [])) if provider == "openrouter" else 0,
                         video_in_s=(c.get("ref_video") or {}).get("seconds", 0))
    write_json(clip_path(p, cid), c)
    _link_shot(p, a.shot, cid)
    if parent:
        from common import update_json
        update_json(clip_path(p, parent), lambda x: {**x, "covers": sorted(set(x.get("covers", []) + [cid]))})
    return {"clip": cid, "file": str(clip_path(p, cid)), "duration": c["duration"], "est_usd": c["est_usd"],
            "notes": notes, "next": "write the prompt (replace every TODO), then `clips lock`"
            + (" (sung: `clips window` first)" if kind == "sung" else "")}


def _link_shot(p: Project, sid: str, cid: str) -> None:
    from common import update_json

    def fn(b):
        for s in b["shots"]:
            if s["id"] == sid and not s.get("clip"):
                s["clip"] = cid
        return b
    update_json(p.path("board", "shots.json"), fn)


# ============================================================================ the clean vocal window

def cmd_window(p: Project, a) -> dict:
    """Only the words sung in the window: gated, ramped, normalised (method in references/motion-clips.md)."""
    import soundfile as sf
    from scipy.signal import resample_poly
    c = load_clip(p, a.clip)
    if c["kind"] != "sung":
        fail("only sung clips have a vocal window")
    y, sr = sf.read(str(p.path("audio", "stems", "vocals.wav")), always_2d=True)
    y = y.mean(axis=1)
    if sr != 44100:
        g = math.gcd(44100, sr)
        y = resample_poly(y, 44100 // g, sr // g)
        sr = 44100
    t0, dur = c["song_t0"], c["duration"]
    seg = y[int(t0 * sr): int((t0 + dur) * sr)].copy()
    seg = np.pad(seg, (0, max(0, int(dur * sr) - len(seg))))
    wj = p.load("analysis/words.json")
    ids = set(c.get("word_ids") or [])
    ws = [w for w in wj["words"] if w["t0"] is not None and t0 - 0.02 <= w["t0"] < t0 + dur - 0.08
          and (not ids or w["i"] in ids)]
    if not ws:
        fail("no placed words in this window")
    phrases: list[list] = []
    for w in ws:
        if phrases and w["t0"] - phrases[-1][-1]["t1"] <= 0.35:
            phrases[-1].append(w)
        else:
            phrases.append([w])
    hop = int(0.01 * sr)
    env = np.sqrt(np.convolve(seg ** 2, np.ones(hop) / hop, mode="same") + 1e-12)
    keep = np.zeros(len(seg))
    for k, ph in enumerate(phrases):
        a_ = max(0.0, ph[0]["t0"] - t0 - 0.05)                 # 50 ms lead for the consonant
        b_ = ph[-1]["t1"] - t0
        i0, i1 = int(a_ * sr), min(int(b_ * sr), len(seg))
        peak = env[i0:max(i0 + 1, i1)].max()
        nxt = (phrases[k + 1][0]["t0"] - t0 - 0.05) if k + 1 < len(phrases) else dur
        lim = min(int((b_ + 0.40) * sr), int(nxt * sr), len(seg))   # release tail: up to 0.4 s, until -24 dB
        j = i1
        while j < lim and env[j] > peak * 10 ** (-24 / 20):
            j += hop
        keep[i0:min(j, len(seg))] = 1.0
    ramp = int(0.015 * sr)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], keep, [0]])))
    for e0, e1 in zip(edges[::2], edges[1::2]):
        r = min(ramp, (e1 - e0) // 2)
        if r > 0:
            win = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, r))   # 15 ms raised-cosine ramps
            keep[e0:e0 + r] *= win
            keep[e1 - r:e1] *= win[::-1]
    out = seg * keep
    kept = out[keep > 0.5]
    if len(kept):
        rms = np.sqrt((kept ** 2).mean()) + 1e-12
        out *= 10 ** (-16 / 20) / rms                           # -16 dBFS RMS over the kept audio
        pk = np.abs(out).max()
        if pk > 10 ** (-1 / 20):
            out *= 10 ** (-1 / 20) / pk                         # peaks at most -1 dBFS
    dst = p.path(c["window"]["file"])
    dst.parent.mkdir(parents=True, exist_ok=True)
    sf.write(dst, out.astype(np.float32), sr, subtype="PCM_16")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(dst), "-b:a", "192k", str(dst.with_suffix(".mp3"))],
                   check=True)
    c["window"]["sha"] = file_sha(dst)
    c["window"]["words"] = say(ws)
    c["words"] = say(ws)
    write_json(clip_path(p, a.clip), c)
    return {"window": str(dst), "mp3": str(dst.with_suffix(".mp3")), "phrases": len(phrases), "words": say(ws),
            "next": "listen to it; host the WAV over HTTPS and pass --audio-url to `clips lock` "
                    "(OpenRouter rejects data: URIs for audio)"}


# ============================================================================ lock, estimate

def _prep_start(p: Project, c: dict) -> Path:
    """The start image at the output resolution, PNG (full-size stills cause fingerprint textures)."""
    from PIL import Image
    w, h = {"480p": (854, 480), "720p": (1280, 720), "1080p": (1920, 1080)}.get(c["resolution"], (1280, 720))
    if c["aspect"] == "9:16":
        w, h = h, w
    src = Path(c["start"]) if Path(c["start"]).is_absolute() else p.path(c["start"])
    im = Image.open(src).convert("RGB")
    s = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    dst = p.path("clips", c["id"], "start.png")
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.crop((x, y, x + w, y + h)).save(dst)
    return dst


def _prep_ref(p: Project, c: dict, k: int, r: dict) -> Path:
    """An extra image reference, fitted inside the output size uncropped (a sheet keeps all its views), PNG."""
    from PIL import Image
    w, h = {"480p": (854, 480), "720p": (1280, 720), "1080p": (1920, 1080)}.get(c["resolution"], (1280, 720))
    if c["aspect"] == "9:16":
        w, h = h, w
    im = Image.open(p.path(r["file"])).convert("RGB")
    s = min(w / im.width, h / im.height, 1.0)
    dst = p.path("clips", c["id"], f"ref-{k}.png")
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS).save(dst)
    return dst


def _ref_files(p: Project, c: dict) -> list[Path]:
    return [p.path("clips", c["id"], f"ref-{k}.png") for k in range(1, len(c.get("refs", [])) + 1)]


def _contains(hay: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return n == 0 or any(hay[i:i + n] == needle for i in range(len(hay) - n + 1))


def cmd_lock(p: Project, a) -> dict:
    c = load_clip(p, a.clip)
    if c["status"] not in ("draft", "locked"):
        fail(f"{c['id']} is {c['status']}", hint="a clip with a take is history; make a new clip (--clip) for a new request")
    if a.prompt_file:
        c["prompt"] = Path(a.prompt_file).read_text().strip()
    if a.audio_url and c.get("window"):
        c["window"]["url"] = a.audio_url
    probs = []
    if re.search(r"\bTODO\b", c["prompt"]):
        probs.append("the prompt still has TODO")
    if c["provider"] == "veo":
        from providers import veo_check
        probs += veo_check(c["model"], int(c["duration"]), c["resolution"])
    else:
        m = or_models().get(c["model"])
        if not m:
            probs.append(f"{c['model']} is not in OpenRouter's video list (sf.py clips models --refresh)")
        else:
            if m.get("supported_durations") and int(c["duration"]) not in m["supported_durations"]:
                probs.append(f"{c['model']} takes {min(m['supported_durations'])}-{max(m['supported_durations'])} s")
            if m.get("supported_resolutions") and c["resolution"] not in m["supported_resolutions"]:
                probs.append(f"{c['model']} renders {', '.join(m['supported_resolutions'])}")
            if c.get("ref_video"):
                if not LIPSYNC.match(c["model"]):
                    probs.append("only Seedance 2.x takes a reference video")
            elif c["kind"] == "motion" and "first_frame" not in (m.get("supported_frame_images") or []):
                probs.append(f"{c['model']} takes no first frame")
    if c["kind"] == "sung":
        if c["provider"] != "openrouter" or not LIPSYNC.match(c["model"]):
            probs.append("only Seedance 2.x (OpenRouter) copies an audio reference, which lip sync needs")
        if not 4 <= c["duration"] <= 8:
            probs.append("a sung window runs 4-8 s")
        quoted = [norm_token(x) for x in " ".join(re.findall(r'"([^"]+)"', c["prompt"])).split()]
        want = [norm_token(x) for x in (c["window"].get("words") or c["words"] or "").split()]
        if not _contains(quoted, [x for x in want if x]):
            probs.append(f"quote the window's words exactly: \"{c['window'].get('words') or c['words']}\"")
        if len(c["prompt"].split()) > 110:
            probs.append(f"{len(c['prompt'].split())} words: short prompts copy the voice, long ones re-sing it (~90)")
        if not c["window"].get("sha"):
            probs.append("make the clean vocal window first (`clips window`)")
        elif file_sha(p.path(c["window"]["file"])) != c["window"]["sha"]:
            probs.append("the window file changed since `clips window`; run it again")
        if not (c["window"].get("url") or "").startswith("https://"):
            probs.append("the window needs an HTTPS URL (--audio-url)")
    def holds(o):   # a clip whose only takes were declined is over on that service: its frame is free again
        return not (o.get("takes") and all(t.get("status") == "declined" for t in o["takes"]))
    def alts(o):    # A/B takes of one shot (--alt-of) share a frame; the edit keeps one
        fam = {c["id"], c.get("alt_of")} - {None}
        return o["id"] in fam or o.get("alt_of") in fam
    others = [o for o in all_clips(p) if o["id"] != c["id"] and o.get("start") == c["start"] and holds(o) and not alts(o)
              and c["id"] not in (o.get("parent"), *o.get("covers", [])) and o["id"] != c.get("parent")]
    if others:
        probs.append(f"{others[0]['id']} starts from the same frame: use a sibling candidate or the previous clip's last frame")
    rv = c.get("ref_video")
    if rv and file_sha(p.path(rv["file"])) != rv["sha"]:
        probs.append(f"{rv['file']} changed since `clips new`: make the clip again")
    for r in c.get("refs", []):
        if not p.path(r["file"]).exists() or file_sha(p.path(r["file"])) != r["sha"]:
            probs.append(f"{r['file']} changed since `clips new`: make the clip again")
    if probs:
        fail("not locked", problems=probs)
    if rv:                                                  # the previs goes up to the host the person agreed to
        from host import put
        rv["url"] = put(p.path(rv["file"]), f"{p.data.get('slug') or p.root.name}-{Path(rv['file']).name}")["url"]
    start = _prep_start(p, c)
    refs = [_prep_ref(p, c, k, r) for k, r in enumerate(c.get("refs", []), 1)]
    request = {"provider": c["provider"], "model": c["model"], "prompt": c["prompt"], "duration": int(c["duration"]),
               "resolution": c["resolution"], "aspect": c["aspect"], "start_sha": file_sha(start),
               "audio": (c.get("window") or {}).get("sha"), "audio_url": (c.get("window") or {}).get("url"),
               **({"ref_video": {"sha": rv["sha"], "url": rv["url"]}} if rv else {}),
               **({"refs": [file_sha(f) for f in refs]} if refs else {})}
    c.update(status="locked", request=request, hash=sha(json.dumps(request, sort_keys=True)),
             est_usd=price(c["provider"], c["model"], c["resolution"], c["duration"], audio=(c["kind"] == "sung" or bool(c.get("sound"))),
                           images=1 + len(refs) if c["provider"] == "openrouter" else 0,
                           video_in_s=(rv or {}).get("seconds", 0)), locked=now())
    write_json(clip_path(p, a.clip), c)
    return {"locked": c["id"], "hash": c["hash"], "est_usd": c["est_usd"],
            "next": "show the person the prompt and the price; `spend approve --scope clips` takes their yes"}


def cmd_estimate(p: Project, a) -> dict:
    rows, total, secs = [], 0.0, 0
    for c in all_clips(p):
        if c["status"] in ("draft", "locked"):
            rows.append(f"{c['id']:<14} {c['status']:<7} {c['provider']}/{c['model']} {c['duration']}s "
                        f"{c['resolution']} ${c['est_usd']:.2f}")
            total += c["est_usd"]
            secs += c["duration"]
    return {"clips": rows, "planned_s": secs, "est_usd": round(total, 2), "budget_usd": round(total * 2, 2),
            "note": "generated seconds ran ~2x the seconds that reached the cut: budget x2, and more for sung covers"}


# ============================================================================ submit, poll

def cmd_submit(p: Project, a) -> dict:
    only = set(a.only.split(",")) if a.only else None
    from providers import (HTTPError, data_url, openrouter_video_body, openrouter_video_submit, veo_submit)
    import remote
    out = []
    for c in all_clips(p):
        if c["status"] != "locked" or (only and c["id"] not in only):
            continue
        if any(t["status"] == "submitted" for t in c["takes"]):
            out.append({"clip": c["id"], "skipped": "a take is running; never resubmit a request that got a job id"})
            continue
        used = sum(1 for t in c["takes"] if t.get("hash") == c["hash"] and t["status"] not in ("declined", "failed"))
        try:
            gate(p, "clips", c["id"], c["hash"], c["est_usd"], used=used)
        except Fail as e:
            if not a.dry_run:
                raise
            out.append({"clip": c["id"], "est_usd": c["est_usd"], "blocked": str(e)})
            continue
        if a.dry_run:
            out.append({"clip": c["id"], "est_usd": c["est_usd"], "approved": True, "model": c["model"]})
            continue
        start = p.path("clips", c["id"], "start.png")
        if file_sha(start) != c["request"]["start_sha"]:
            fail(f"{c['id']}: the start image changed since lock; lock again")
        refs = _ref_files(p, c)
        if [file_sha(f) if f.exists() else None for f in refs] != c["request"].get("refs", []):
            fail(f"{c['id']}: a reference image changed since lock; lock again")
        n = len(c["takes"]) + 1
        try:
            if c["provider"] == "veo":
                job = veo_submit(c["model"], c["prompt"], start, int(c["duration"]), c["resolution"], c["aspect"],
                                 negative="text, subtitles, captions, watermark, logo, extra fingers, deformed hands")["job"]
            else:
                sung = c["kind"] == "sung"
                ref = sung or bool(c.get("ref_video"))               # reference mode: no first frame
                m = or_models().get(c["model"]) or {}
                body = openrouter_video_body(
                    c["model"], c["prompt"], int(c["duration"]), c["resolution"], c["aspect"],
                    first_frame=None if ref else data_url(start),
                    image_refs=[data_url(f) for f in [start, *refs]] if ref else None,
                    audio_url=c["window"]["url"] if sung else None,
                    video_urls=[c["request"]["ref_video"]["url"]] if c.get("ref_video") else None,
                    generate_audio=True if sung or c.get("sound") else (False if m.get("generate_audio") else None))
                if remote.via_ssh():
                    res = remote.call("submit", body=body)
                    if not res.get("id"):
                        fail(f"{c['id']}: OpenRouter returned no job id", response=str(res)[:400])
                    job = res["id"]
                else:
                    job = openrouter_video_submit(body)["job"]
        except HTTPError as e:
            status = "declined" if e.code in (400, 403, 422) else "failed"
            c["takes"].append({"n": n, "provider": c["provider"], "hash": c["hash"], "status": status,
                               "error": e.body[:500], "at": now()})
            write_json(clip_path(p, c["id"]), c)
            p.ledger({"provider": c["provider"], "model": c["model"], "kind": "video", "item": c["id"],
                      "units": c["duration"], "est_usd": 0, "status": status, "error": e.body[:300]})
            out.append({"clip": c["id"], "status": status, "error": e.body[:300]})
            continue
        c["takes"].append({"n": n, "provider": c["provider"], "job": job, "hash": c["hash"], "status": "submitted",
                           "at": now(), "est_usd": c["est_usd"], "file": f"clips/{c['id']}/take-{n}.mp4"})
        c["status"] = "submitted"
        write_json(clip_path(p, c["id"]), c)                  # manifest first: an interrupt never loses a job
        p.ledger({"provider": c["provider"], "model": c["model"], "kind": "video", "item": c["id"], "job": job,
                  "units": c["duration"], "est_usd": c["est_usd"], "status": "submitted"})
        out.append({"clip": c["id"], "take": n, "submitted": True})
        log(f"submitted {c['id']} take {n}")
    res = {"submitted": out}
    if a.wait and not a.dry_run and any(o.get("submitted") for o in out):
        res["poll"] = cmd_poll(p, a)
    return res


def cmd_poll(p: Project, a) -> dict:
    from providers import openrouter_video_download, openrouter_video_poll, openrouter_video_status, veo_download, veo_poll
    import remote
    deadline = time.time() + (3600 if a.wait else 0)
    results = []
    while True:
        pending = 0
        for c in all_clips(p):
            changed = False
            for t in c["takes"]:
                if t["status"] != "submitted":
                    continue
                if t["provider"] == "veo":
                    st = veo_poll(t["job"])
                elif remote.via_ssh():
                    st = openrouter_video_status(remote.call("poll", t["job"]))
                else:
                    st = openrouter_video_poll(t["job"])
                if st["status"] == "running":
                    pending += 1
                    continue
                if st["status"] == "done":
                    dst = p.path(t["file"])
                    if t["provider"] == "veo":
                        veo_download(st["uri"], dst)
                    elif remote.via_ssh():
                        remote.download(t["job"], dst)
                    else:
                        openrouter_video_download(t["job"], dst)
                    t["status"] = "delivered"
                    c["status"] = "delivered"
                else:
                    t["status"] = st["status"]
                    t["error"] = st.get("error") or st.get("reasons")
                    c["status"] = "locked"                    # look at why before any retry
                t["real_usd"] = st.get("real_usd")
                t["done_at"] = now()
                p.ledger({"provider": t["provider"], "model": c["model"], "kind": "video", "item": c["id"],
                          "job": t["job"], "est_usd": 0, "real_usd": st.get("real_usd"), "status": t["status"],
                          "final": True})
                results.append({"clip": c["id"], "take": t["n"], "status": t["status"],
                                **({"file": t["file"]} if t["status"] == "delivered" else {"why": t.get("error")})})
                changed = True
            if changed:
                write_json(clip_path(p, c["id"]), c)
        if not pending or time.time() > deadline:
            return {"results": results, "still_running": pending}
        time.sleep(20)


def cmd_list(p: Project) -> dict:
    return {"clips": [f"{c['id']:<14} {c['status']:<10} {c['kind']:<6} {c['provider']}/{c['model']} {c['duration']}s "
                      f"${c.get('est_usd', 0):.2f} takes {len(c['takes'])}" for c in all_clips(p)]}


def cmd_clips(a) -> None:
    if a.what == "models":
        emit({"ok": True, **cmd_models(a)})
        return
    if not a.project:
        fail("--project is required")
    p = Project(a.project)
    if a.what in ("window", "lock") and not a.clip:
        fail("--clip is required")
    if a.what == "new" and not a.shot:
        fail("--shot is required")
    fn = {"new": lambda: cmd_new(p, a), "window": lambda: cmd_window(p, a), "lock": lambda: cmd_lock(p, a),
          "estimate": lambda: cmd_estimate(p, a), "submit": lambda: cmd_submit(p, a), "poll": lambda: cmd_poll(p, a),
          "list": lambda: cmd_list(p)}[a.what]
    emit({"ok": True, **fn()})
