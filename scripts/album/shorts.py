"""Vertical Shorts (1080x1920) cut from each film's strongest moment.

    MV_ALBUM=<album> python shorts.py pick   <slug ...>    -> the chosen window per film (out/shorts/pick.json)
    MV_ALBUM=<album> python shorts.py render <slug ...>    -> out/shorts/short-1.mp4, short-1-publish.json, review/<slug>-short.jpg

Wording comes from album.json `text` (short_title, short_intro, short_hashtags, short_tags, and short_album_link once
`album_video` is set). "{FULL_URL}" stays in the description until the film is uploaded; the upload step fills it.

The window is 16 bars on the track's phrase grid, so it starts on a downbeat and ends on one: YouTube loops a Short,
and the loop lands back on the "one". It is scored on energy, vocals, the release after a breakdown, and the generated
clips it contains. The picture is the film's own rendered frames (v2 with clips when it exists, else v1), reframed to
9:16 by a saliency centroid per shot (held for stills, followed for clips, eased through transitions), upscaled with
Lanczos. The title sits in the upper third, clear of the Shorts UI along the bottom and the right edge.
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow import FONT_LIGHT, FONT_REG, FONT_TITLE, font, kit  # noqa: E402

L = kit.album_root()
R = kit.review_dir()
W = kit.album()
FPS, OW, OH = 24, 1080, 1920
CW = 608                                   # crop width out of 1920x1080 for 9:16
BARS = 16


def source(proj: Path):
    """(frames dir, edit) of the newest complete render: v2 with clips, else v1."""
    v2 = proj / "render/flow-v2"
    e2 = json.loads((proj / "edit/flow.json").read_text())
    if v2.exists() and len(list(v2.glob("f*.jpg"))) >= int(e2["duration"] * FPS) - 2:
        return v2, e2, "v2"
    e1 = proj / "edit/flow-v1.json"
    return proj / "render/flow", json.loads(e1.read_text()) if e1.exists() else e2, "v1"


def pick(proj: Path) -> dict:
    h = json.loads((proj / "analysis/house.json").read_text())
    _, e, ver = source(proj)
    bars = h["bars"]
    en = np.array([b["energy"] for b in bars], float)
    en = (en - en.min()) / (np.ptp(en) or 1)
    vo = np.array([b["vocals"] for b in bars], float)
    vo = np.clip((vo - np.percentile(vo, 20)) / (np.ptp(vo) or 1), 0, 1)
    lo = e["title_window"][1] + 1.0
    hi = e["end_window"][0] - 1.0
    cands = []
    secs = h["sections"]
    for k, s in enumerate(secs):
        if s["kind"] not in ("drop", "groove", "vocal"):
            continue
        release = k > 0 and secs[k - 1]["kind"] in ("breakdown", "build")
        for b0 in range(s["bar0"], s["bar1"], 8):
            b1 = b0 + BARS
            if b1 > len(bars):
                continue
            t0, t1 = bars[b0]["t0"], bars[b1 - 1]["t1"]
            if t0 < lo or t1 > hi:
                continue
            clip_s = sum(max(0, min(t1, x["t1"]) - max(t0, x["t0"])) for x in e["shots"] if x["kind"] == "clip")
            kal = any(x["kind"] == "kaleido" and x["t0"] < t1 and x["t1"] > t0 for x in e["shots"])
            score = (en[b0:b1].mean() + 0.35 * vo[b0:b1].mean() + 0.6 * clip_s / (t1 - t0)
                     + (0.3 if release and b0 == s["bar0"] else 0) + (0.1 if kal else 0))
            cands.append({"bar0": b0, "t0": round(t0, 3), "t1": round(t1, 3), "score": round(float(score), 3),
                          "section": s["name"], "release": bool(release and b0 == s["bar0"]),
                          "clip_s": round(clip_s, 1), "kaleido": kal})
    if not cands:
        raise SystemExit(f"{proj.name}: no window fits")
    best = max(cands, key=lambda c: c["score"])
    out = proj / "out/shorts"
    out.mkdir(parents=True, exist_ok=True)
    (out / "pick.json").write_text(json.dumps({"version": ver, "best": best,
                                               "others": sorted(cands, key=lambda c: -c["score"])[:5]}, indent=1))
    return {"version": ver, **best}


def saliency_x(img: np.ndarray) -> float:
    """Spectral-residual saliency (Hou & Zhang 2007) of a 160x90 grey frame -> weighted x centroid in [0, 1]."""
    g = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (160, 90), interpolation=cv2.INTER_AREA).astype(np.float32)
    F = np.fft.fft2(g)
    A = np.log(np.abs(F) + 1e-6)
    P = np.angle(F)
    Rr = A - cv2.blur(A, (3, 3))
    S = np.abs(np.fft.ifft2(np.exp(Rr + 1j * P))) ** 2
    S = cv2.GaussianBlur(S.astype(np.float32), (0, 0), 3)
    S[:6] = 0; S[-6:] = 0                               # ignore the frame's top and bottom edges (grain, vignette)
    S = np.clip(S - np.percentile(S, 90), 0, None) ** 2
    tot = S.sum()
    if tot <= 0:
        return 0.5
    return float((S.sum(0) * np.arange(160)).sum() / tot / 159)


def crop_track(frames: Path, e: dict, t0: float, t1: float) -> np.ndarray:
    """Crop centre (pixels in 1920) for every output frame."""
    n = int(round((t1 - t0) * FPS))
    fis = [int(round(t0 * FPS)) + i for i in range(n)]
    sx = np.array([saliency_x(cv2.imread(str(frames / f"f{fi:05d}.jpg"))) for fi in fis])
    shots = [s for s in e["shots"] if s["t1"] > t0 and s["t0"] < t1]
    target = np.full(n, 0.5)
    for s in shots:
        idx = [i for i, fi in enumerate(fis) if s["t0"] <= fi / FPS < s["t1"]]
        if not idx:
            continue
        if s["kind"] in ("kaleido", "zoom"):
            target[idx] = 0.5
        elif s["kind"] == "clip":                        # follow the action, slowly (about 1 s)
            v, a = sx[idx[0]], 1 / (FPS * 0.9)
            for i in idx:
                v += a * (sx[i] - v)
                target[i] = v
        else:                                            # a still: one framing for the whole shot
            target[idx] = float(np.median(sx[idx]))
    cx = target.copy()
    for s in shots:                                       # ease from the previous framing through the transition
        d = max(s["tin"].get("dur", 0), 0.25)
        i0 = int(round((s["t0"] - t0) * FPS))
        if i0 <= 0 or i0 >= n:
            continue
        prev = cx[i0 - 1]
        for k in range(int(d * FPS)):
            i = i0 + k
            if i >= n:
                break
            u = (k + 1) / (d * FPS)
            u = u * u * (3 - 2 * u)
            cx[i] = prev + (target[i] - prev) * u
    px = cx * 1920
    return np.clip(px, CW / 2, 1920 - CW / 2)


def overlay(slug: str, title: str):
    """RGBA layers: the opening title block, the small running caption."""
    n = W["tracks"][slug]["n"]

    def layer(lines):
        im = Image.new("L", (OW, OH), 0)
        d = ImageDraw.Draw(im)
        for text, f, cy, track in lines:
            ws = [d.textlength(ch, font=f) for ch in text]
            x = (OW - (sum(ws) + track * (len(text) - 1))) / 2
            for ch, w in zip(text, ws):
                d.text((x, cy), ch, font=f, fill=255)
                x += w + track
        glow = im.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(18))
        return np.asarray(im, np.float32) / 255, np.asarray(glow, np.float32) / 255

    size = 92
    tf = font(FONT_TITLE, size)
    while ImageDraw.Draw(Image.new("L", (1, 1))).textlength(title, font=tf) > OW * 0.84 and size > 56:
        size -= 4
        tf = font(FONT_TITLE, size)
    y = int(OH * 0.13)
    head = layer([(f"{n}   ·   {W['album'].upper()}", font(FONT_REG, 28), y, 12),
                  (title, tf, y + 52, 2),
                  (W["artist"].upper(), font(FONT_REG, 30), y + 84 + size, 18)])
    cap = layer([(f"{title}  ·  {W['artist']}", font(FONT_REG, 32), int(OH * 0.095), 3)])
    tail = layer([("full track on the channel", font(FONT_REG, 32), int(OH * 0.095) + 52, 4)])
    return head, cap, tail


def render(slug: str, name: str = "short-1", window: dict | None = None, src: tuple | None = None, track=None):
    """name: output stem in out/shorts (short-1 is the film's Short); window: {"t0", "t1", "clip_s"} instead of the
    pick; src: (frames dir, edit, version) instead of the newest render (a later cut such as v3); track: a function
    (frames, edit, t0, t1) -> crop centres, instead of the saliency track."""
    proj = L / slug
    frames, e, ver = src or source(proj)
    pk = window or (json.loads((proj / "out/shorts/pick.json").read_text())["best"]
                    if (proj / "out/shorts/pick.json").exists() else pick(proj))
    t0, t1 = pk["t0"], pk["t1"]
    dur = t1 - t0
    cxs = (track or crop_track)(frames, e, t0, t1)
    title = json.loads((proj / "project.json").read_text())["title"]
    (hm, hg), (cm, cg), (tm, tg) = overlay(slug, title)
    song = json.loads((proj / "project.json").read_text()).get("song") or ""
    audio = proj / song if song and (proj / song).exists() else None
    if audio is None:
        raise SystemExit(f"{slug}: no song audio at {song!r}")
    out = proj / "out/shorts"
    out.mkdir(parents=True, exist_ok=True)
    mp4 = out / f"{name}.mp4"
    n = len(cxs)
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}", "-r", str(FPS),
         "-i", "-", "-ss", f"{t0:.6f}", "-t", f"{dur:.6f}", "-i", str(audio),
         "-map", "0:v", "-map", "1:a", "-af", f"afade=t=in:d=0.012,afade=t=out:st={dur - 0.08:.3f}:d=0.08",
         "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
         "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-shortest", str(mp4)], stdin=subprocess.PIPE)
    sheet = []
    f0 = int(round(t0 * FPS))

    def vertical(fi, cx):
        im = cv2.cvtColor(cv2.imread(str(frames / f"f{fi:05d}.jpg")), cv2.COLOR_BGR2RGB)
        x0 = int(round(cx - CW / 2))
        c = cv2.resize(im[:, x0:x0 + CW], (OW, OH), interpolation=cv2.INTER_LANCZOS4).astype(np.float32) / 255
        blur = cv2.GaussianBlur(c, (0, 0), 1.3)
        return np.clip(c + 0.35 * (c - blur), 0, 1)                   # restore a little edge after the upscale

    # The window opens on a shot boundary whose transition comes from a shot the Short never shows. A Short loops, so
    # build that opening transition from the Short's own last frame instead: a light burst into the first clean frame.
    first = next(x for x in e["shots"] if x["t0"] <= t0 + 0.02 < x["t1"])
    dN = 0
    if abs(first["t0"] - t0) < 0.02 and first["tin"].get("kind") != "cut" and first["tin"].get("dur", 0) > 0.05:
        dN = min(int(round(first["tin"]["dur"] * FPS)), n // 4)
        last_v, clean_v = vertical(f0 + n - 1, cxs[n - 1]), vertical(f0 + dN, cxs[dN])
    rows = {}
    for key, (m, g) in (("head", (hm, hg)), ("cap", (cm, cg)), ("tail", (tm, tg))):
        ys = np.where(g.max(1) > 0.02)[0]
        rows[key] = (ys.min(), ys.max() + 1) if len(ys) else (0, 1)
    for i in range(n):
        tt = i / FPS
        if i < dN:
            u = (i + 1) / dN
            u = u * u * (3 - 2 * u)
            c = np.clip(last_v * (1 - u) + clean_v * u + 0.22 * math.sin(math.pi * u), 0, 1)
        else:
            c = vertical(f0 + i, cxs[i])
        a_head = np.clip(min(tt / 0.5, (5.2 - tt) / 0.7), 0, 1)
        a_cap = np.clip(min((tt - 5.0) / 0.8, (dur - tt) / 0.3), 0, 1) * 0.9
        a_tail = np.clip(min((tt - (dur - 4.0)) / 0.6, (dur - tt) / 0.3), 0, 1) * 0.85
        for key, (m, g), a in (("head", (hm, hg), a_head), ("cap", (cm, cg), a_cap), ("tail", (tm, tg), a_tail)):
            if a <= 0:
                continue
            y0, y1 = rows[key]                                         # darken to suit the light behind the type
            lum = float((c[y0:y1] @ np.array([0.2126, 0.7152, 0.0722], np.float32)).mean())
            k = min(max((lum - 0.28) * 1.8, 0.45), 0.85)
            c = c * (1 - k * a * g[..., None])
            c = c * (1 - a * m[..., None]) + np.array([1.0, 0.973, 0.925]) * (a * m[..., None])
        fr = (c * 255).astype(np.uint8)
        enc.stdin.write(fr.tobytes())
        if i % (FPS * 2) == 0:
            sheet.append(Image.fromarray(fr).resize((270, 480)))
    enc.stdin.close()
    enc.wait()
    fl = subprocess.run(kit.SF + ["check", "flash", "--project", str(proj), "--video", f"out/shorts/{name}.mp4"],
                        capture_output=True, text=True).stdout
    (out / f"{name}-flash.json").write_text(fl)
    cols = 8
    rows = (len(sheet) + cols - 1) // cols
    sh = Image.new("RGB", (270 * cols, 480 * rows), (10, 10, 10))
    for k, im in enumerate(sheet):
        sh.paste(im, ((k % cols) * 270, (k // cols) * 480))
    sh.save(R / (f"{slug}-short.jpg" if name == "short-1" else f"{slug}-{name}.jpg"), quality=82)
    meta = short_meta(slug, title, pk)
    (out / f"{name}-publish.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    return mp4, ver, pk


def short_meta(slug, title, pk):
    """The Short's publish.py sidecar, from album.json `text`; "{FULL_URL}" is filled at upload."""
    t = W["tracks"][slug]
    v = dict(title=title, n=t["n"], tag=kit.hashtag(title), title_lower=title.lower(), album_lower=W["album"].lower())
    meta = {"title": kit.text("short_title", **v),
            "description": "\n\n".join([
                kit.text("short_intro", **v),
                "Full video: {FULL_URL}" + ("\n" + kit.text("short_album_link", **v) if W.get("album_video") else ""),
                "Visuals: GPT Image 2.5 stills, moved in code to the beat"
                + (", with short AI video clips (Veo 3.1 / Seedance 2.0)" if pk.get("clip_s") else "") + ".",
                kit.text("short_hashtags", **v)]),
            "tags": kit.text("short_tags", **v),
            "categoryId": "10", "defaultLanguage": "en", "privacyStatus": "private", "containsSyntheticMedia": True,
            "madeForKids": False, "publishAt": None, "thumbnail": None, "playlist": None}
    return meta


if __name__ == "__main__":
    cmd, slugs = sys.argv[1], sys.argv[2:] or list(W["tracks"])
    for s in slugs:
        if cmd == "pick":
            p = pick(L / s)
            print(f"{s:24s} {p['version']}  {p['t0']:6.1f}-{p['t1']:6.1f}s  {p['section']:12s} score {p['score']}"
                  f"{'  release' if p['release'] else ''}  clip {p['clip_s']}s{'  kaleido' if p['kaleido'] else ''}")
        else:
            mp4, ver, p = render(s)
            fl = json.loads((L / s / "out/shorts/short-1-flash.json").read_text() or "{}").get("ok")
            print(f"{s}: {mp4.name} ({ver}, {p['t1'] - p['t0']:.1f}s from {p['t0']:.1f}s) flash ok={fl}")
