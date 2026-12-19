"""check: looking at the render (roadmap.md, "The checks").

    sf.py check sheets  --project P [--draft]            per chapter, each shot's first, middle and last frame
    sf.py check flash   --project P [--video F]          WCAG 2.3.1 general flash on the encoded film
    sf.py check history --project P [--draft]            frames rendered fresh equal frames rendered after others

**sheets** -> render/sheets/NN-<chapter>.jpg, labelled with shot, time, source and treatment. Open every sheet.
**flash** reads the video at 96x54 and 24 fps in linear relative luminance. Per pixel, a transition is a swing of at
least 10% of the range from its last extreme, the darker state under 0.8; a frame carries a transition when a quarter
of the frame swings the same way on it. A flash is a pair of opposing transitions; more than three flashes in any
one-second window fails.
**history** renders frame B fresh, then again right after frame A in one process; any pixel more than 40 levels off
fails. Three pairs per chapter: across the seam into it, a plate frame after a take frame, and two frames of its
busiest shot. Prints HISTORY-INDEPENDENT when all pass.
"""
from __future__ import annotations

import re
import subprocess

import numpy as np

from common import Project, emit, fail, need

FLASH_SIZE, FLASH_SWING, FLASH_DARK, FLASH_AREA, FLASH_MAX = (96, 54), 0.10, 0.80, 0.25, 3
HISTORY_TOL = 40


def _frames_of(edl: dict) -> dict:
    """Shot id -> its frame indices, by the renderer's own rule (a cut leads, never trails)."""
    import bisect
    fps, shots = edl["fps"], edl["shots"]
    t0s = [e["t0"] for e in shots]
    out: dict = {e["id"]: [] for e in shots}
    for f in range(int(round(edl["duration"] * fps))):
        k = max(0, bisect.bisect_left(t0s, (f + 1) / fps - 1e-9) - 1)
        out[shots[k]["id"]].append(f)
    return out


def _comic(p: Project) -> bool:
    return (p.get("edit.style") or "cut") == "comic"


def sheets(p: Project, draft: bool) -> list:
    from PIL import Image, ImageDraw, ImageFont
    edl = p.load("edit/edl.json")
    comic = _comic(p)
    src = p.path("render", ("comic-draft" if draft else "comic") if comic else ("draft" if draft else "frames"))
    frames_of = _frames_of(edl)
    out_dir = p.path("render", "sheets-comic" if comic else "sheets")
    out_dir.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 15)
    big = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 26)
    W, H, CAP, PER_ROW = 320, 180, 22, 4
    written = []
    chapters = list(dict.fromkeys(e.get("chapter") for e in edl["shots"]))
    for n, ch in enumerate(chapters, 1):
        shots = [e for e in edl["shots"] if e.get("chapter") == ch]
        rows = (len(shots) + PER_ROW - 1) // PER_ROW
        sheet = Image.new("RGB", (W * 3 * PER_ROW, 50 + rows * (H + CAP)), (16, 16, 16))
        d = ImageDraw.Draw(sheet)
        d.text((12, 10), f"{ch}  ({shots[0]['t0']:.1f}-{shots[-1]['t1']:.1f} s)", font=big, fill="white")
        for k, e in enumerate(shots):
            fs = frames_of[e["id"]]
            x0, y0 = (k % PER_ROW) * 3 * W, 50 + (k // PER_ROW) * (H + CAP)
            for j, f in enumerate((fs[0], fs[len(fs) // 2], fs[-1]) if fs else ()):
                fp = src / f"f{f:05d}.jpg"
                if fp.exists():
                    sheet.paste(Image.open(fp).convert("RGB").resize((W, H)), (x0 + j * W, y0))
            how = e.get("clip") or e.get("treatment") or e["source"]
            d.text((x0 + 4, y0 + H + 2), f"{e['id']} {e['t0']:.1f}s {e['source']} {how}", font=font, fill=(220, 220, 220))
        name = re.sub(r"[^a-z0-9]+", "-", (ch or "film").lower()).strip("-")
        path = out_dir / f"{n:02d}-{name}.jpg"
        sheet.save(path, quality=85)
        written.append(p.rel(path))
    return written


def _luma(video) -> np.ndarray:
    need("ffmpeg")
    w, h = FLASH_SIZE
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps=24,scale={w}:{h}:flags=area",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    c = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(np.float32) / 255
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)


def flash(p: Project, video) -> dict:
    L = _luma(video)
    n = len(L)
    ext, dirn = L[0].copy(), np.zeros(L[0].shape, np.int8)
    up, down = np.zeros(n), np.zeros(n)
    for i in range(1, n):
        x = L[i]
        rising, falling = dirn >= 0, dirn <= 0
        go_up = falling & (x - ext >= FLASH_SWING) & (np.minimum(x, ext) < FLASH_DARK)
        go_down = rising & (ext - x >= FLASH_SWING) & (np.minimum(x, ext) < FLASH_DARK)
        up[i], down[i] = go_up.mean(), go_down.mean()
        dirn = np.where(go_up, 1, np.where(go_down, -1, dirn)).astype(np.int8)
        ext = np.where(go_up | go_down, x, np.where(dirn > 0, np.maximum(ext, x), np.where(dirn < 0, np.minimum(ext, x), ext)))
    events = [(i, 1) for i in range(n) if up[i] >= FLASH_AREA] + [(i, -1) for i in range(n) if down[i] >= FLASH_AREA]
    events.sort()
    worst, fails = 0, []
    for k, (i, _) in enumerate(events):
        win = [s for j, s in events[k:] if j < i + 24]
        pairs = sum(1 for a, b in zip(win, win[1:]) if a != b)
        flashes = (pairs + 1) // 2
        worst = max(worst, flashes)
        if flashes > FLASH_MAX and (not fails or i / 24 - fails[-1][0] >= 1):
            fails.append((round(i / 24, 2), flashes))
    return {"video": str(video), "frames": n, "transitions": len(events), "worst_flashes_per_s": worst,
            "fails_at": fails, "ok": not fails,
            "transition_times": [round(i / 24, 2) for i, _ in events][:200]}


def history(p: Project, draft: bool) -> dict:
    """In a comic cut also: a frame inside each camera move after a frame before it, and the frame after each page
    turn after a frame from the middle of the turn (the page and turn caches must not leak between frames)."""
    edl = p.load("edit/edl.json")
    scale = 0.5 if draft else 1.0
    if _comic(p):
        from comic import ComicRenderer
        book = p.load("edit/pages.json")

        def Renderer(p_, edl_, scale_):  # noqa: N802 - stands in for the cut's Renderer below
            return ComicRenderer(p_, edl_, book, scale_)
    else:
        from render import Renderer
    frames_of = _frames_of(edl)
    pairs = []
    shots = edl["shots"]
    for ch in dict.fromkeys(e.get("chapter") for e in shots):
        mine = [e for e in shots if e.get("chapter") == ch]
        first = frames_of[mine[0]["id"]][0]
        if first > 0:
            pairs.append((first - 1, first))
        take = next((e for e in mine if e["source"] == "take"), None)
        plate = next((e for e in mine if e["source"] in ("plate", "still")), None)
        if take and plate:
            pairs.append((frames_of[take["id"]][len(frames_of[take["id"]]) // 2], frames_of[plate["id"]][0]))
        busy = max(mine, key=lambda e: (e["source"] in ("plate", "still")) * 2 + (e.get("treatment") in
                                                                                  ("rain-layer", "rack-focus", "slam")))
        fs = frames_of[busy["id"]]
        if len(fs) > 2:
            pairs.append((fs[-1], fs[len(fs) // 3]))
    if _comic(p):
        fps = edl["fps"]
        plan = p.load("edit/pages.json")["plan"]
        for i, r in enumerate(plan[:-1]):
            if r["out"] in (None, "cut"):
                continue
            land, mid = plan[i + 1]["arrive"], 0.5 * (r["freeze"] + plan[i + 1]["arrive"])
            pairs.append((max(0, int((r["freeze"] - 0.5) * fps)), int(mid * fps)))
            pairs.append((int(mid * fps), int(land * fps) + 1))
    worst, failed = 0, []
    for a, b in pairs:
        fresh = Renderer(p, edl, scale).frame(b)
        r = Renderer(p, edl, scale)
        r.frame(a)
        after = r.frame(b)
        diff = int(np.abs(fresh.astype(np.int16) - after.astype(np.int16)).max())
        worst = max(worst, diff)
        if diff > HISTORY_TOL:
            failed.append({"a": a, "b": b, "diff": diff})
    return {"pairs": len(pairs), "worst_diff": worst, "failed": failed,
            "verdict": "HISTORY-INDEPENDENT" if not failed else "HISTORY-DEPENDENT", "ok": not failed}


def cmd_check(a) -> None:
    p = Project(a.project)
    if a.what == "sheets":
        emit({"ok": True, "sheets": sheets(p, a.draft), "next": "open every sheet"})
    elif a.what == "flash":
        video = (str(p.path(a.video)) if a.video else None) or next((str(p.path("out", n)) for n in ("v1-review.mp4", "v1.mp4", "draft-review.mp4",
                                                                  "draft.mp4") if p.path("out", n).exists()), None)
        if not video:
            fail("no encoded film to check", hint="sf render --project P --encode, or pass --video")
        emit(flash(p, video))
    elif a.what == "history":
        emit(history(p, a.draft))
