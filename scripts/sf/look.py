"""look: the film's grade for stills (and, later, every rendered frame). Colour in, look in post.

    sf.py look --project P --image F [--mode bw|spot|faded|negative|native] [--keep red,yellow,blue] [--white red]
    sf.py look --project P --cands [--only plates]     graded copies of every candidate -> plates/graded/<plate>/<n>.jpg
                                                       and a numbered sheet plates/sheets/graded-NN.jpg

Modes: `bw` high-contrast black and white; `spot` the same with the kept hues left in saturated colour (hue-keyed,
cleaned and feathered); `faded` real colour faded toward grey; `negative` the black and white inverted (figures become
white silhouettes on black); `native` untouched. `white` hues turn glowing white instead (blood, a wound, a talisman).
A plate's grade comes from its board entry (`"grade": {"mode": "spot", "keep": ["red"], "white": []}`), else from
project.json `look.mode`. Each kept hue has its own saturation, brightness, glow and minimum saturation (so skin and
practicals stay grey): SPOT_FX, overridden per film by `look.spot_fx`; the tone curve by `look.curve`, grain by
`look.grain`. The grade is a pure function of the image and its settings (grain is seeded by the file name), so a
re-run gives the same pixels.

Every graded image is measured (share of black, mid-grey and white pixels; colour families present) against
`look.targets`; misses come back as flags. The defaults are measured from graphic-noir film stills (stills.md).
"""
from __future__ import annotations

import zlib
from pathlib import Path

import numpy as np

from common import Project, emit, fail, log, read_json

HUES = {"red": [(0, 9), (168, 180)], "yellow": [(16, 34)], "blue": [(96, 128)]}   # OpenCV hue, 0-180
MODES = ("bw", "spot", "faded", "negative", "native")
SPOT_FX = {"red": {"sat": 1.5, "val": 1.2, "glow": 0.1, "min_sat": 0.55},  # sat, val: gain on HSV; glow: bloom 0-1+;
           "yellow": {"sat": 1.35, "val": 1.1, "glow": 0.25, "min_sat": 0.5},  # min_sat: weaker colour stays grey
           "blue": {"sat": 1.5, "val": 1.25, "glow": 0.6, "min_sat": 0.35}}
CURVE = {"black": 0.10, "white": 0.92, "gamma": 1.0, "ink": 0.30}   # skin keeps its shading; a thin band of grey
TARGETS = {"black": [0.40, 0.70], "mid": [0.05, 0.20], "white_max": 0.03, "families_max": 2}
V_MAX = 235                                      # a spot colour never clips: its shading survives


def _curve(y: np.ndarray, black: float, white: float, gamma: float, ink: float) -> np.ndarray:
    """Crushed blacks, clipped whites, an S-curve, and a share of a steep 'ink' curve for the graphic look."""
    x = np.clip((y - black) / (white - black), 0, 1) ** gamma
    s = x * x * (3 - 2 * x)
    k = 1 / (1 + np.exp(-(x - 0.5) * 12))
    return (1 - ink) * s + ink * k


def hue_mask(rgb8: np.ndarray, keep: list[str], soft: float = 4.0, min_sat: float = 0.30) -> np.ndarray:
    """Soft mask of saturated pixels in the kept hue ranges, without specks, feathered."""
    import cv2
    hsv = cv2.cvtColor(rgb8, cv2.COLOR_RGB2HSV)
    h = hsv[..., 0].astype(np.float32)
    s = hsv[..., 1].astype(np.float32) / 255
    v = hsv[..., 2].astype(np.float32) / 255
    m = np.zeros(h.shape, np.float32)
    for name in keep:
        for lo, hi in HUES[name]:
            d = np.maximum(np.maximum(lo - h, h - hi), 0)
            m = np.maximum(m, np.clip(1 - d / soft, 0, 1))
    m *= np.clip((s - min_sat) / 0.15, 0, 1) * np.clip((v - 0.10) / 0.10, 0, 1)
    k = max(1, round(min(h.shape) / 500))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2 * k + 1, 2 * k + 1), np.uint8))
    m = cv2.GaussianBlur(m, (0, 0), sigmaX=1.0 * k)
    return np.clip(m * 1.2, 0, 1)


def _wide_blur(img: np.ndarray, sigma: float) -> np.ndarray:
    """A wide Gaussian blur done at reduced size: the same glow at a fraction of the time (a 1080p frame's bloom
    went from about 1-3.7 s to well under 0.1 s on one core)."""
    import cv2
    q = max(1, int(sigma / 4))
    if q == 1:
        return cv2.GaussianBlur(img, (0, 0), sigma)
    h, w = img.shape[:2]
    small = cv2.resize(img, (max(1, w // q), max(1, h // q)), interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(small, (0, 0), sigma / q), (w, h), interpolation=cv2.INTER_LINEAR)


def _bloom(out: np.ndarray, src: np.ndarray, m: np.ndarray, strength: float) -> np.ndarray:
    """Add `src` (masked colour) as light spreading around the mask: on black it glows, on white it tints."""
    import cv2
    d = max(out.shape[:2])
    r = float(np.sqrt(m.sum() / np.pi))                                     # size of what glows
    s1 = float(np.clip(0.6 * r, 0.003 * d, 0.02 * d))
    halo = 0.6 * _wide_blur(src, s1) + 0.4 * _wide_blur(src, 3 * s1)
    halo = np.clip(halo * 2.2 * strength, 0, 1)
    a = halo.max(axis=2, keepdims=True)                                     # how much glow reaches here
    c = halo / np.maximum(a, 1e-4)                                          # and its colour, full strength
    out = 1 - (1 - out) * (1 - halo)                                        # on black: adds light
    return out * (1 - 0.6 * a * (1 - c))                                    # on white: tints toward it


def grade(rgb8: np.ndarray, mode: str = "spot", keep: list[str] | None = None, seed: int = 0,
          grain: float = 0.015, fx: dict | None = None, white: list[str] | None = None,
          curve: dict | None = None) -> np.ndarray:
    """uint8 RGB in, uint8 RGB out. `fx` overrides SPOT_FX per hue, `curve` overrides CURVE."""
    import cv2
    if mode == "native":
        return rgb8
    rgb = rgb8.astype(np.float32) / 255
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, grain, lum.shape).astype(np.float32)
    fxs = {n: {**SPOT_FX.get(n, {}), **((fx or {}).get(n) or {})} for n in HUES}
    if mode in ("bw", "spot", "negative"):
        y = _curve(lum, **{**CURVE, **(curve or {})})
        out = np.repeat((1 - y if mode == "negative" else y)[..., None], 3, axis=2)
        if mode == "spot" and keep:
            hsv = cv2.cvtColor(rgb8, cv2.COLOR_RGB2HSV).astype(np.float32)
            for name in keep:
                f = fxs[name]
                m = hue_mask(rgb8, [name], min_sat=f.get("min_sat", 0.30))[..., None]
                if not m.any():
                    continue
                sh = hsv.copy()
                sh[..., 1] = np.clip(sh[..., 1] * f.get("sat", 1.35) + 20, 0, 255)     # the spot colour, saturated
                sh[..., 2] = np.clip(np.maximum(sh[..., 2] * f.get("val", 1.0), y * 255 * 0.9), 0, V_MAX)
                spot = cv2.cvtColor(sh.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32) / 255
                out = out * (1 - m) + spot * m
                if f.get("glow", 0) > 0:                                            # its own light, bloomed
                    out = _bloom(out, spot * m, m, f["glow"])
        for name in white or []:                                                    # glowing white: blood, wounds
            m = hue_mask(rgb8, [name], min_sat=fxs[name].get("min_sat", 0.30))[..., None]
            if m.any():
                out = out * (1 - m) + m
                out = _bloom(out, np.repeat(m, 3, axis=2), m, 0.5)
        out += noise[..., None]
    elif mode == "faded":
        y = _curve(lum, black=0.03, white=0.95, gamma=1.0, ink=0.0)
        grey = np.repeat(y[..., None], 3, axis=2)
        out = 0.62 * grey + 0.38 * rgb                                               # real colour, faded to grey
        out = 0.05 + 0.90 * out                                                      # lifted blacks, soft whites
        out += 0.7 * noise[..., None]
    else:
        fail(f"unknown look mode {mode}", known=MODES)
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)


def measure(rgb8: np.ndarray) -> dict:
    """Shares of black (luma <= 5%), mid-grey (25-75%) and white (>= 95%) pixels, and the colour families present
    (>= 0.1% of pixels with saturation >= 0.3 and chroma >= 50/255)."""
    import cv2
    rgb = rgb8.astype(np.float32) / 255
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    hsv = cv2.cvtColor(rgb8, cv2.COLOR_RGB2HSV)
    chroma = rgb8.max(axis=2).astype(np.int16) - rgb8.min(axis=2).astype(np.int16)
    col = (hsv[..., 1] >= 77) & (chroma >= 50)
    h = hsv[..., 0]
    fam = {}
    for name, ranges in HUES.items():
        sel = np.zeros(h.shape, bool)
        for lo, hi in ranges:
            sel |= (h >= lo) & (h <= hi)
        share = float((col & sel).mean())
        if share >= 0.001:
            fam[name] = round(share, 4)
    other = float((col & ~np.isin(h, np.concatenate([np.arange(lo, hi + 1) for r in HUES.values() for lo, hi in r]))).mean())
    if other >= 0.001:
        fam["other"] = round(other, 4)
    return {"black": round(float((lum <= 0.05).mean()), 3), "mid": round(float(((lum >= 0.25) & (lum <= 0.75)).mean()), 3),
            "white": round(float((lum >= 0.95).mean()), 3), "colour": fam}


def flags_for(st: dict, mode: str, targets: dict) -> list[str]:
    t = {**TARGETS, **(targets or {})}
    out = []
    if mode in ("bw", "spot"):
        lo, hi = t["black"]
        if not lo <= st["black"] <= hi:
            out.append(f"black {st['black']:.0%} (target {lo:.0%}-{hi:.0%})")
        lo, hi = t["mid"]
        if not lo <= st["mid"] <= hi:
            out.append(f"mid-grey {st['mid']:.0%} (target {lo:.0%}-{hi:.0%})")
        if st["white"] > t["white_max"]:
            out.append(f"white {st['white']:.0%} (max {t['white_max']:.0%}, fine for a backlit silhouette)")
    if mode != "faded" and len(st["colour"]) > t["families_max"]:
        out.append(f"{len(st['colour'])} colour families {sorted(st['colour'])} (max {t['families_max']})")
    if mode == "bw" and st["colour"]:
        out.append(f"colour left in a black-and-white shot: {sorted(st['colour'])}")
    return out


def grade_file(src: Path, dst: Path, mode: str, keep: list[str], fx: dict | None = None,
               white: list[str] | None = None, curve: dict | None = None, grain: float = 0.015) -> tuple[Path, dict]:
    from PIL import Image
    im = np.asarray(Image.open(src).convert("RGB"))
    out = grade(im, mode, keep, seed=zlib.crc32(src.name.encode()), fx=fx, white=white, curve=curve, grain=grain)
    dst.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out).save(dst, quality=92)
    return dst, measure(out)


def plate_grade(p: Project, plate: str) -> dict:
    b = read_json(p.path("board", "shots.json"), {}) or {}
    g = next((x.get("grade") for x in b.get("plates", []) if x.get("plate") == plate), None) or {}
    default = p.get("look.mode", "native")
    mode = g.get("mode") or ("spot" if default == "bw-spot" else default if default in MODES else "native")
    return {"mode": mode, "keep": list(g.get("keep") or []), "white": list(g.get("white") or [])}


def sheet(p: Project, items: list[tuple[str, Path]], start: int = 1) -> list[str]:
    """Numbered sheets of graded candidates, 3 x 3 per page, 640 px tiles."""
    from PIL import Image, ImageDraw, ImageFont
    pages = []
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    for pg in range(0, len(items), 9):
        chunk = items[pg:pg + 9]
        W, tile_w, tile_h, pad, lab = 3 * 640 + 4 * 16, 640, 360, 16, 44
        rows = (len(chunk) + 2) // 3
        canvas = Image.new("RGB", (W, rows * (tile_h + lab + pad) + pad), (18, 18, 18))
        d = ImageDraw.Draw(canvas)
        for k, (label, f) in enumerate(chunk):
            r, c = divmod(k, 3)
            x, y = pad + c * (tile_w + pad), pad + r * (tile_h + lab + pad)
            im = Image.open(f).convert("RGB")
            im.thumbnail((tile_w, tile_h))
            canvas.paste(im, (x + (tile_w - im.width) // 2, y + lab + (tile_h - im.height) // 2))
            d.text((x, y + 6), f"{start + pg + k}  {label}", fill=(235, 235, 235), font=font)
        dst = p.path("plates", "sheets", f"graded-{pg // 9 + 1:02d}.jpg")
        dst.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(dst, quality=90)
        pages.append(str(dst))
    return pages


def cmd_look(a) -> None:
    p = Project(a.project)
    fx, curve = p.get("look.spot_fx") or None, p.get("look.curve") or None
    grain, targets = float(p.get("look.grain", 0.015)), p.get("look.targets") or {}
    keep = [k for k in (a.keep or "").split(",") if k]
    white = [k for k in (getattr(a, "white", None) or "").split(",") if k]
    for k in keep + white:
        if k not in HUES:
            fail(f"unknown hue {k}", known=list(HUES))
    if a.image:
        src = Path(a.image).expanduser()
        mode = a.mode or ("spot" if p.get("look.mode") == "bw-spot" else "bw")
        dst = Path(a.out).expanduser() if a.out else p.path("plates", "graded", f"{src.stem}.{mode}.jpg")
        dst, st = grade_file(src, dst, mode, keep, fx, white, curve, grain)
        emit({"ok": True, "graded": str(dst), "mode": mode, "keep": keep, "white": white, "measured": st,
              "flags": flags_for(st, mode, targets)})
        return
    if not a.cands:
        fail("--image F or --cands")
    only = set(a.only.split(",")) if a.only else None
    items, report = [], {}
    for d in sorted(p.path("plates", "cands").glob("*")):
        if not d.is_dir() or (only and d.name not in only):
            continue
        g = plate_grade(p, d.name)
        mode, pkeep, pwhite = a.mode or g["mode"], keep or g["keep"], white or g["white"]
        for f in sorted(d.iterdir(), key=lambda x: (len(x.stem), x.stem)):
            if f.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                continue
            dst, st = grade_file(f, p.path("plates", "graded", d.name, f"{f.stem}.jpg"), mode, pkeep, fx, pwhite,
                                 curve, grain)
            items.append((f"{d.name} · {f.stem}" + (f" · {mode} {'+'.join(pkeep)}" if pkeep else f" · {mode}"), dst))
            report[f"{d.name}/{f.stem}"] = {"measured": st, "flags": flags_for(st, mode, targets)}
    if not items:
        fail("no candidates in plates/cands", hint="plates gen or plates ingest first")
    pages = sheet(p, items)
    log(f"graded {len(items)} candidates")
    emit({"ok": True, "graded": len(items), "sheets": pages, "report": report})
