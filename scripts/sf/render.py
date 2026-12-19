"""render: the film, one frame per 1/24 s, from the edit list (roadmap.md, "The renderer").

    sf.py render --project P [--from T --to T] [--draft] [--workers N]    frames -> render/frames (draft: render/draft)
    sf.py render --project P --encode [--draft] [--name v1] [--from T --to T] [--audio F]
                                                         frames + the master (or a mix, --audio) -> out/<name>.mp4,
                                                         out/<name>-review.mp4, out/<name>-small.mp4

With project.json edit.style "comic" the frames are the comic book's (comic.py) and go to render/comic
(draft: render/comic-draft).

Every frame is a pure function of song time: no state between frames, randomness seeded from the frame index or the
shot id, and only static media memoised (plates, decoded takes, title masks). Frames render in parallel, in contiguous
runs per worker so a take decodes in order; existing frames are skipped (resumable), each written to a temp name and
renamed, and a failed frame is retried once. The audio is always the song's master, never a clip's soundtrack.

A cut shows on the frame during which it falls, so the picture leads the sound by less than a frame and never trails
it. The base layer is graded with the shot's grade (look.grade, the film's spot_fx and curve, grain seeded by the
frame index); the overlay (title cards) is composited crisp after it.

Plates move by their treatment, one function each below. With plates/prep/<plate>/depth.png (white = near) a plate
moves in depth slices, near layers further than far ones; without it the same moves run flat. The camera plays the
track on plate shots only, never on takes: a small punch on downbeats (or on kicks when hits.json `kick_reliable`),
scaled by the drum envelope and silent where the drums are quiet, and a zoom kick on impacts of strength >= 0.6.
"""
from __future__ import annotations

import math
import os
import zlib
from collections import OrderedDict
from pathlib import Path

import numpy as np

from common import Project, Timer, emit, fail, ffprobe, log, need, read_json, run, sha

TITLE_FONT = "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"   # look.fonts.title overrides
PUNCH, PUNCH_DECAY, PUNCH_GATE = 0.012, 0.18, 0.15     # zoom on a beat x drum envelope; decay (s); quieter: no punch
IMPACT, IMPACT_MIN, IMPACT_DECAY = 0.06, 0.6, 0.35
STILL_STEP, STILL_STEPS = 0.06, 4                     # a still's crop tightens this much on each eighth after its hit
PARALLAX, PARALLAX_B = 0.6, 0.35                      # how far the far plane lags the focus plane (0 flat .. 1 full)
JPEG_Q = 94
REF_W = 1920                                          # pixel constants below are for 1920 wide; drafts scale them


def ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * x * (x * (6 * x - 15) + 10)


# ----------------------------------------------------------------------------- treatments
# Each sets the camera for a plate at shot progress u (0..1): zoom >= 1; pan px, py in -1..1 of the free margin;
# toward 0..1 (how far the frame centre moves to the subject); and effects (blur, sweep, rain, shake dx, dy).

def push_in(m, u, t, e):
    """Push in toward the subject, 1.0 to 1.14, eased at both ends."""
    k = ease(u)
    m.update(zoom=1 + 0.14 * k, toward=k)


def pull_out(m, u, t, e):
    """The reverse: from 1.14 on the subject back to the whole frame."""
    k = ease(u)
    m.update(zoom=1.14 - 0.14 * k, toward=1 - k)


def _drift(sign):
    def drift(m, u, t, e):
        """Slide across the set at a steady pace (soft ends), held at 1.1 so there is room to travel."""
        k = 0.15 * u + 0.85 * ease(u)
        m.update(zoom=1.1, px=sign * (-0.85 + 1.7 * k), toward=0.3)
    return drift


def rise(m, u, t, e):
    """The camera rises: the frame travels up the set."""
    k = 0.15 * u + 0.85 * ease(u)
    m.update(zoom=1.1, py=0.85 - 1.7 * k)


def sink(m, u, t, e):
    """The camera sinks toward the subject: the frame travels down and in."""
    k = ease(u)
    m.update(zoom=1.04 + 0.1 * k, py=-0.7 + 1.0 * k, toward=0.6 * k)


def slam(m, u, t, e):
    """Hold, then snap in on the hit in two frames, settle back a little and shake it off."""
    dt = t - e.get("hit", e["t0"])
    if dt < 0:
        m.update(zoom=1.0 + 0.01 * u)
        return
    snap = 1 - (1 - min(dt / (2 / 24), 1.0)) ** 3
    a = 0.006 * math.exp(-dt / 0.25)
    m.update(zoom=1.0 + 0.24 * snap - 0.05 * ease(dt / 0.6), toward=snap,
             dx=a * math.sin(2 * math.pi * 13 * dt), dy=a * math.cos(2 * math.pi * 17 * dt + 1))


def rack_focus(m, u, t, e):
    """The focus pulls in: soft to sharp over the first 70% (in depth: far to near), with a slight push."""
    k = ease(min(u / 0.7, 1.0))
    m.update(zoom=1 + 0.05 * ease(u), toward=0.3 * ease(u), blur=7.0 * (1 - k), focus=k)


def light_sweep(m, u, t, e):
    """A soft band of light crosses the frame once, lighting what it passes; a slight push."""
    m.update(zoom=1.02 + 0.04 * ease(u), sweep=-0.35 + 1.7 * u)


def rain_layer(m, u, t, e):
    """Rain falls in front of the set, backlit; a slow push."""
    m.update(zoom=1.03 + 0.04 * ease(u), rain=True)


TREATMENTS = {"push-in": push_in, "pull-out": pull_out, "drift-left": _drift(-1), "drift-right": _drift(1),
              "rise": rise, "sink": sink, "slam": slam, "rack-focus": rack_focus, "light-sweep": light_sweep,
              "rain-layer": rain_layer}


# ----------------------------------------------------------------------------- the renderer

class LRU(OrderedDict):
    def __init__(self, n: int):
        super().__init__()
        self.n = n

    def get_or(self, key, make):
        if key in self:
            self.move_to_end(key)
            return self[key]
        v = self[key] = make()
        while len(self) > self.n:
            self.popitem(last=False)
        return v


class Renderer:
    """frame(f) -> uint8 RGB, a pure function of the frame index (and the static media it reads)."""

    def __init__(self, p: Project, edl: dict, scale: float = 1.0):
        self.p, self.edl, self.fps = p, edl, edl["fps"]
        w, h = edl["size"]
        self.W, self.H = int(round(w * scale)) // 2 * 2, int(round(h * scale)) // 2 * 2
        self.k = self.W / REF_W
        self.shots = edl["shots"]
        self.t0s = [e["t0"] for e in self.shots]
        hits = p.load("analysis/hits.json", required=False) or {}
        beats = p.load("analysis/beats.json", required=False) or {}
        self.beats = beats.get("beats") or []
        self.eighths = sorted(self.beats + [(a + b) / 2 for a, b in zip(self.beats, self.beats[1:])])
        self.punch_at = (hits.get("kick") if hits.get("kick_reliable") else beats.get("downbeats")) or []
        self.impacts = [x["t"] for x in hits.get("hits") or [] if x.get("score", 0) >= IMPACT_MIN]
        self.drums = (hits.get("env24") or {}).get("drums") or []
        look = p.get("look") or {}
        self.fx, self.curve, self.grain = look.get("spot_fx"), look.get("curve"), float(look.get("grain", 0.012))
        self.font = (look.get("fonts") or {}).get("title") or TITLE_FONT
        self.title = p.data.get("title") or ""
        credit = p.get("edit.credit") or []
        self.credit = [credit] if isinstance(credit, str) else list(credit)    # one line or several
        self.plates, self.takes, self.masks = LRU(8), LRU(2), LRU(8)

    # -- media (static, memoised)
    def plate(self, e) -> dict:
        def make():
            import cv2
            img = cv2.cvtColor(cv2.imread(str(self.p.path(e["file"]))), cv2.COLOR_BGR2RGB)
            dp = self.p.path("plates", "prep", e["plate"], "depth.png")
            meta = read_json(dp.with_name("depth.json"), {}) or {}
            depth, focus = None, None
            if dp.exists() and meta.get("src") == e["file"]:          # a map of an older pick is ignored
                d = cv2.imread(str(dp), cv2.IMREAD_GRAYSCALE)
                depth = cv2.resize(d, (img.shape[1], img.shape[0])).astype(np.float32) / 255
            subject = self._subject(img, depth)
            if depth is not None:
                focus = float(np.mean(depth[depth >= np.quantile(depth, 0.85)]))
            return {"img": img, "depth": depth, "subject": subject, "focus": focus}
        return self.plates.get_or(e["file"], make)

    @staticmethod
    def _subject(img, depth) -> tuple[float, float]:
        """Where a push goes, as a fraction of the plate: the nearest region with depth, else halfway from just above
        centre to the centre of the plate's detail (lit edges carry the subject in a noir frame; empty black has none).
        OpenCV 5 dropped the Haar face cascades, and a face model would be a download."""
        import cv2
        h, w = img.shape[:2]
        if depth is not None:
            near = depth >= np.quantile(depth, 0.85)
            ys, xs = np.nonzero(near)
            if len(xs):
                return float(xs.mean() / w), float(ys.mean() / h)
        grey = cv2.cvtColor(cv2.resize(img, (w // 4, h // 4)), cv2.COLOR_RGB2GRAY).astype(np.float32)
        mag = cv2.GaussianBlur(np.hypot(cv2.Sobel(grey, cv2.CV_32F, 1, 0), cv2.Sobel(grey, cv2.CV_32F, 0, 1)), (0, 0), 6)
        wgt = mag ** 2
        if wgt.sum() <= 0:
            return 0.5, 0.42
        ys, xs = np.mgrid[0:wgt.shape[0], 0:wgt.shape[1]]
        cx, cy = float((xs * wgt).sum() / wgt.sum() / wgt.shape[1]), float((ys * wgt).sum() / wgt.sum() / wgt.shape[0])
        return 0.5 * (0.5 + cx), 0.5 * (0.42 + cy)

    def take(self, e) -> list:
        def make():
            import cv2
            cap = cv2.VideoCapture(str(self.p.path(e["file"])))
            frames = []
            while True:
                ok, fr = cap.read()
                if not ok:
                    break
                frames.append(fr)
            cap.release()
            if not frames:
                fail(f"could not decode {e['file']}")
            return frames
        return self.takes.get_or(e["file"], make)

    # -- the frame
    def shot_at(self, f: int) -> dict:
        """The shot on frame f: the last one starting before the frame ends (a cut leads, never trails)."""
        import bisect
        t_end = (f + 1) / self.fps - 1e-9
        k = max(0, bisect.bisect_left(self.t0s, t_end) - 1)
        return self.shots[k]

    def frame(self, f: int) -> np.ndarray:
        return self.content(self.shot_at(f), f / self.fps, f)

    def content(self, e: dict, t: float, f: int) -> np.ndarray:
        """One shot's picture at song time t, graded, grain seeded by f (the comic pages call this per panel)."""
        from look import grade
        src = e["source"]
        if src == "take":
            base = self._take_frame(e, t)
        elif src in ("plate", "still"):
            base = self._plate_frame(e, t, f)
        else:
            base = np.zeros((self.H, self.W, 3), np.uint8)
        adj = e.get("adjust") or {}
        if adj:
            x = base.astype(np.float32) * float(adj.get("gain", 1.0)) + 255 * float(adj.get("lift", 0.0))
            base = np.clip(x, 0, 255).astype(np.uint8)
        g = e.get("grade") or {"mode": "bw", "keep": []}
        out = grade(base, g.get("mode", "bw"), g.get("keep") or [], seed=f, grain=self.grain, fx=self.fx,
                    white=g.get("white"), curve=self.curve)
        if src == "design":
            out = self._title_card(out, e, t)
        return out

    def _take_frame(self, e, t) -> np.ndarray:
        import cv2
        frames = self.take(e)
        ct = e.get("clip_t0", 0.0) + max(0.0, t - e["t0"]) * e.get("speed", 1.0)
        if e.get("reverse"):                     # played backwards from its last frame (edit.shots reverse)
            ct = (len(frames) - 1) / e.get("take_fps", self.fps) - ct
        i = min(max(int(math.floor(ct * e.get("take_fps", self.fps) + 1e-6)), 0), len(frames) - 1)
        fr = frames[i]
        if (fr.shape[1], fr.shape[0]) != (self.W, self.H):
            interp = cv2.INTER_AREA if fr.shape[1] > self.W else cv2.INTER_CUBIC
            fr = cv2.resize(fr, (self.W, self.H), interpolation=interp)
        return cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)

    def _camera(self, e, t) -> dict:
        m = {"zoom": 1.0, "px": 0.0, "py": 0.0, "toward": 0.0, "blur": 0.0, "focus": None, "sweep": None,
             "rain": False, "dx": 0.0, "dy": 0.0, "flash": 0.0}
        u = min(max((t - e["t0"]) / max(e["t1"] - e["t0"], 1e-3), 0.0), 1.0)
        if e["source"] == "still":
            n = 0 if t < e["hit"] else min(STILL_STEPS, sum(1 for x in self.eighths if e["hit"] < x <= t + 1e-6))
            m.update(zoom=1 + STILL_STEP * n, toward=1.0 if n else 0.0,
                     flash=0.45 * math.exp(-(t - e["hit"]) / 0.06) if t >= e["hit"] else 0.0)
            return m
        fn = TREATMENTS.get(e.get("treatment") or "")
        if fn:
            fn(m, u, t, e)
        m["zoom"] *= 1 + self._punch(e, t)
        return m

    def _punch(self, e, t) -> float:
        z = 0.0
        for b in self.punch_at:
            if e["t0"] - 1e-6 <= b <= t and t - b < 4 * PUNCH_DECAY:
                env = self.drums[min(int(b * self.fps), len(self.drums) - 1)] if self.drums else 1.0
                if env >= PUNCH_GATE:
                    z += PUNCH * env * math.exp(-(t - b) / PUNCH_DECAY)
        if e.get("treatment") != "slam" and e["source"] != "still":
            for h in self.impacts:
                if e["t0"] - 1e-6 <= h <= t:
                    z += IMPACT * math.exp(-(t - h) / IMPACT_DECAY)
        return z

    def _rect(self, shape, m, subject) -> tuple:
        """The camera's view of the plate: centre and size in plate pixels."""
        ph, pw = shape[:2]
        a = self.W / self.H
        bw, bh = (ph * a, ph) if pw / ph > a else (pw, pw / a)
        w, h = bw / m["zoom"], bh / m["zoom"]
        fx, fy = (pw - w) / 2, (ph - h) / 2                  # free margin, each side
        cx, cy = pw / 2 + m["px"] * fx, ph / 2 + m["py"] * fy
        cx += m["toward"] * (subject[0] * pw - cx)
        cy += m["toward"] * (subject[1] * ph - cy)
        return min(max(cx, w / 2), pw - w / 2), min(max(cy, h / 2), ph - h / 2), w, h

    def _view(self, shape, m, subject):
        """The affine that maps the camera's view of the plate onto the frame."""
        cx, cy, w, h = self._rect(shape, m, subject)
        s = self.W / w
        return np.float32([[s, 0, -(cx - w / 2) * s + m["dx"] * self.W], [0, s, -(cy - h / 2) * s + m["dy"] * self.W]])

    def _plate_frame(self, e, t, f) -> np.ndarray:
        import cv2
        pl = self.plate(e)
        m = self._camera(e, t)
        if pl["depth"] is not None:
            img = self._depth_frame(pl, m, self._camera(e, e["t0"]))
        else:
            M = self._view(pl["img"].shape, m, pl["subject"])
            img = cv2.warpAffine(pl["img"], M, (self.W, self.H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
            if m["blur"] > 0.05:
                img = cv2.GaussianBlur(img, (0, 0), m["blur"] * self.k)
        x = img.astype(np.float32) / 255
        if m["sweep"] is not None:
            x = x + 0.28 * self._band(m["sweep"])[..., None] * (0.25 + 0.75 * x)
        if m["rain"]:
            x = 1 - (1 - x) * (1 - self._rain(e, t)[..., None])
        if m["flash"] > 0.01:
            x = x + m["flash"] * (1 - x)
        return (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)

    def _depth_frame(self, pl, m, m0) -> np.ndarray:
        """Parallax from the depth map: one smooth per-pixel warp in which near things grow and travel with the camera
        and far things lag, the subject's depth held as the focus plane. Continuous surfaces never tear; at a depth edge
        the background stretches a little instead of opening a hole. With a rack focus, what lies off the focus depth
        blends toward a blurred copy."""
        import cv2
        img, depth = pl["img"], pl["depth"]
        cx, cy, w, h = self._rect(img.shape, m, pl["subject"])
        cx0, cy0, _, _ = self._rect(img.shape, m0, pl["subject"])
        s, z = self.W / w, m["zoom"]
        gx, gy = self._grid()
        px0 = (gx - m["dx"] * self.W) / s + cx - w / 2           # the flat camera's source point for every pixel
        py0 = (gy - m["dy"] * self.W) / s + cy - h / 2
        dfoc, (dcx, dcy) = pl["focus"], (cx - cx0, cy - cy0)
        px, py = px0, py0
        for _ in range(2):                                       # depth where the ray lands, refined once
            d = cv2.remap(depth, px, py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            k = 1 - PARALLAX * (1 - (d + PARALLAX_B) / (dfoc + PARALLAX_B))
            g = z / (1 + (z - 1) * k)
            px = cx + (px0 - cx) * g + dcx * (k - 1)
            py = cy + (py0 - cy) * g + dcy * (k - 1)
        out = cv2.remap(img, px, py, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
        if m.get("focus") is not None:                           # the focus plane travels from far (0.15) to the subject
            blurred = cv2.GaussianBlur(out, (0, 0), 6.0 * self.k)
            plane = (1 - m["focus"]) * 0.15 + m["focus"] * dfoc
            far_from_focus = np.clip(np.abs(d - plane) * 2.5, 0, 1)[..., None]
            out = (out * (1 - far_from_focus) + blurred * far_from_focus).astype(np.uint8)
        return out

    def _grid(self):
        def make():
            ys, xs = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
            return xs, ys
        return self.masks.get_or(("grid", self.W, self.H), make)

    def _band(self, c: float) -> np.ndarray:
        def make():
            y, x = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
            u = (x * math.cos(math.radians(25)) + y * math.sin(math.radians(25)))
            return (u - u.min()) / (u.max() - u.min())
        u = self.masks.get_or(("band", self.W, self.H), make)
        return np.exp(-(((u - c) / 0.12) ** 2))

    def _rain(self, e, t) -> np.ndarray:
        """Backlit rain streaks, a pure function of the shot and the time: each streak's lane, speed and length come
        from a generator seeded by the shot id; its height is where it falls to by time t."""
        import cv2
        n = int(420 * (self.W * self.H) / (REF_W * 1080))
        rng = np.random.default_rng(zlib.crc32(e["id"].encode()))
        x0, y0 = rng.uniform(-0.1, 1.1, n) * self.W, rng.uniform(0, 1, n)
        v = rng.uniform(1500, 2400, n) * self.k
        ln, a = v / 48, rng.uniform(0.25, 0.7, n)
        span = self.H * 1.3
        y = (y0 * span + v * t) % span - 0.15 * self.H
        dx = math.tan(math.radians(8))
        canvas = np.zeros((self.H, self.W), np.float32)
        for i in range(n):
            p1 = (int(x0[i] + y[i] * dx), int(y[i]))
            p2 = (int(x0[i] + (y[i] + ln[i]) * dx), int(y[i] + ln[i]))
            cv2.line(canvas, p1, p2, float(a[i]), max(1, int(round(1.4 * self.k))), cv2.LINE_AA)
        return cv2.GaussianBlur(canvas, (0, 0), 0.6 * max(self.k, 0.5)) * 0.55

    def _title_card(self, out, e, t) -> np.ndarray:
        d = e["t1"] - e["t0"]
        lt = t - e["t0"]
        fade_out = min(1.0, max(0.0, (d - 0.25 - lt) / 1.0))
        a_title = min(1.0, max(0.0, (lt - 0.4) / 1.0)) * fade_out
        mask = self.masks.get_or(("title", self.W, self.H, self.title), lambda: self._text_mask(self._title_lines()))
        x = out.astype(np.float32) / 255
        x = x * (1 - a_title * mask[..., None]) + a_title * mask[..., None]
        if self.credit and d > 5:
            a_cr = min(1.0, max(0.0, (lt - 0.45 * d) / 1.0)) * fade_out
            lines = [(c, 0.03, 0.74 + 0.06 * i) for i, c in enumerate(self.credit)]
            cm = self.masks.get_or(("credit", self.W, self.H, tuple(self.credit)), lambda: self._text_mask(lines))
            x = x * (1 - a_cr * cm[..., None]) + a_cr * cm[..., None]
        return (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)

    def _title_lines(self) -> list:
        head, _, tail = self.title.upper().partition(",")
        if tail:
            return [(head.strip() + ",", 0.11, 0.44), (tail.strip(), 0.06, 0.56)]
        return [(head.strip(), 0.09, 0.5)]

    def _text_mask(self, lines) -> np.ndarray:
        """White type on black as a 0..1 mask: (text, cap height as a share of the frame height, centre y share)."""
        from PIL import Image, ImageDraw, ImageFont
        im = Image.new("L", (self.W, self.H), 0)
        dr = ImageDraw.Draw(im)
        for text, size, cy in lines:
            font = ImageFont.truetype(self.font, max(12, int(size * self.H * 1.35)))
            track = int(size * self.H * 0.12)
            widths = [dr.textlength(ch, font=font) for ch in text]
            total = sum(widths) + track * (len(text) - 1)
            x = (self.W - total) / 2
            top = dr.textbbox((0, 0), text, font=font)
            y = cy * self.H - (top[1] + top[3]) / 2
            for ch, wch in zip(text, widths):
                dr.text((x, y), ch, font=font, fill=255)
                x += wch + track
        return np.asarray(im, np.float32) / 255


# ----------------------------------------------------------------------------- running it

def _work(job: tuple) -> dict:
    root, frames, out_dir, scale, style = job
    import json

    import cv2
    cv2.setNumThreads(1)
    p = Project(root)
    edl = json.loads(p.path("edit", "edl.json").read_text())
    if style == "comic":
        from comic import ComicRenderer
        r = ComicRenderer(p, edl, json.loads(p.path("edit", "pages.json").read_text()), scale)
    else:
        r = Renderer(p, edl, scale)
    done, retried = 0, []
    out = Path(out_dir)
    for f in frames:
        path = out / f"f{f:05d}.jpg"
        if path.exists():
            continue
        try:
            img = r.frame(f)
        except Exception:  # noqa: BLE001 - one retry, then let it fail loudly
            retried.append(f)
            img = r.frame(f)
        tmp = out / f".f{f:05d}.{os.getpid()}.jpg"
        cv2.imwrite(str(tmp), cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, JPEG_Q])
        os.replace(tmp, path)
        done += 1
    return {"done": done, "retried": retried}


def render(p: Project, f0: int, f1: int, out_dir: Path, scale: float, workers: int, style: str = "cut") -> dict:
    import concurrent.futures as cf
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [f for f in range(f0, f1) if not (out_dir / f"f{f:05d}.jpg").exists()]
    if not todo:
        return {"rendered": 0, "skipped": f1 - f0}
    n_chunks = min(len(todo), workers * 4)
    size = math.ceil(len(todo) / n_chunks)
    chunks = [todo[i:i + size] for i in range(0, len(todo), size)]
    clock = Timer()
    done, retried = 0, []
    with cf.ProcessPoolExecutor(max_workers=workers) as pool:
        for res in pool.map(_work, [(str(p.root), c, str(out_dir), scale, style) for c in chunks]):
            done += res["done"]
            retried += res["retried"]
            log(f"{done}/{len(todo)} frames, {clock()} s")
    secs = clock()
    return {"rendered": done, "skipped": (f1 - f0) - len(todo), "retried": retried, "seconds": secs,
            "s_per_frame": round(secs * workers / max(done, 1), 3)}


VF_709 = ("format=rgb24,scale=flags=accurate_rnd+full_chroma_int+full_chroma_inp:out_color_matrix=bt709:out_range=tv,"
          "format=yuv420p,setparams=color_primaries=bt709:color_trc=iec61966-2-1:colorspace=bt709:range=tv")
TAGS_709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1", "-color_range", "tv"]
SMALL_MB = 28                                          # under the 30 MB a phone upload takes
SMALL_KBPS = 2500                                      # and no more bitrate than 854 wide needs (a short excerpt)


def encode(p: Project, frames: Path, name: str, fps: int, n: int, f0: int = 0, audio: Path | None = None) -> dict:
    """Frames f0 .. f0 + n with the master (or a mix of it) from the same song time."""
    need("ffmpeg")
    missing = [f for f in range(f0, f0 + n) if not (frames / f"f{f:05d}.jpg").exists()]
    if missing:
        fail(f"{len(missing)} frames missing in {p.rel(frames)}", first=missing[:10], hint="sf render first")
    out = p.path("out")
    out.mkdir(parents=True, exist_ok=True)
    seq = ["-framerate", str(fps), "-start_number", str(f0), "-i", str(frames / "f%05d.jpg")]
    src = [*seq, "-ss", f"{f0 / fps:.6f}", "-t", f"{n / fps:.6f}", "-i", str(audio or p.song), "-map", "0:v",
           "-map", "1:a", "-shortest"]
    master, review, small = out / f"{name}.mp4", out / f"{name}-review.mp4", out / f"{name}-small.mp4"
    run(["ffmpeg", "-y", "-v", "error", *src, "-vf", VF_709, *TAGS_709, "-c:a", "aac", "-b:a", "256k",
         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(master)])
    run(["ffmpeg", "-y", "-v", "error", *src, "-vf", VF_709, *TAGS_709, "-c:a", "aac", "-b:a", "256k",
         "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", str(review)])
    dur = n / fps
    kbps = min(int(SMALL_MB * 8 * 1000 / dur) - 96, SMALL_KBPS)
    log_base = str(p.path("render", f".{name}-2pass"))
    small_vf = "scale=854:-2:flags=lanczos," + VF_709
    run(["ffmpeg", "-y", "-v", "error", *seq, "-vf", small_vf,
         "-c:v", "libx264", "-preset", "slow", "-b:v", f"{kbps}k", "-pass", "1", "-passlogfile", log_base, "-an",
         "-f", "mp4", os.devnull])
    run(["ffmpeg", "-y", "-v", "error", *src, "-vf", small_vf, *TAGS_709, "-c:a", "aac", "-b:a", "96k",
         "-c:v", "libx264", "-preset", "slow", "-b:v", f"{kbps}k", "-pass", "2", "-passlogfile", log_base,
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(small)])
    for f in Path(log_base).parent.glob(Path(log_base).name + "*"):
        f.unlink()
    return {"master": verify(master, fps), "review": verify(review, fps), "small": verify(small, fps)}


def verify(path: Path, fps: int) -> dict:
    pr = ffprobe(path)
    v = next(s for s in pr["streams"] if s["codec_type"] == "video")
    a = next((s for s in pr["streams"] if s["codec_type"] == "audio"), {})
    dur = float(pr["format"]["duration"])
    frames = int(v.get("nb_frames") or 0)
    problems = []
    if v.get("codec_name") != "h264" or v.get("r_frame_rate") != f"{fps}/1":
        problems.append(f"video {v.get('codec_name')} at {v.get('r_frame_rate')}")
    if (v.get("color_primaries"), v.get("color_transfer"), v.get("color_space"), v.get("color_range")) != \
            ("bt709", "iec61966-2-1", "bt709", "tv"):
        problems.append("colour tags: " + "/".join(str(v.get(k)) for k in ("color_primaries", "color_transfer",
                                                                            "color_space", "color_range")))
    if a.get("codec_name") != "aac" or int(a.get("channels") or 0) != 2:
        problems.append(f"audio {a.get('codec_name')} x{a.get('channels')}")
    if abs(frames - dur * fps) > 2:
        problems.append(f"{frames} frames for {dur:.2f} s")
    return {"file": str(path), "mb": round(path.stat().st_size / 1e6, 1), "seconds": round(dur, 2), "frames": frames,
            "ok": not problems, "problems": problems}


def cmd_render(a) -> None:
    p = Project(a.project)
    edl = p.load("edit/edl.json")
    if edl.get("board") != sha(p.path("board/shots.json").read_bytes()):
        fail("the edit list is older than the board", hint="sf edit build --project P")
    fps = int(edl["fps"])
    n = int(round(edl["duration"] * fps))
    style = p.get("edit.style") or "cut"
    if style == "comic":
        book = p.load("edit/pages.json", required=False)
        if not book or book.get("built") != edl.get("built"):
            fail("the comic pages are older than the edit list", hint="sf edit build --project P")
        frames = p.path("render", "comic-draft" if a.draft else "comic")
    else:
        frames = p.path("render", "draft" if a.draft else "frames")
    f0 = max(0, int(math.floor(a.from_t * fps))) if a.from_t is not None else 0
    f1 = min(n, int(math.ceil(a.to_t * fps))) if a.to_t is not None else n
    if a.encode:
        name = a.name or ("draft" if a.draft else "v1")
        audio = p.path(a.audio) if getattr(a, "audio", None) else None
        emit({"ok": True, **encode(p, frames, name, fps, f1 - f0, f0, audio)})
        return
    workers = a.workers or max(1, (os.cpu_count() or 4) - 4)
    res = render(p, f0, f1, frames, 0.5 if a.draft else 1.0, workers, style)
    emit({"ok": True, "frames": p.rel(frames), "range": [f0, f1], **res,
          "next": "sf check sheets --project P, then sf render --project P --encode"})
