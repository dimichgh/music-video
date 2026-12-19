"""flow: the album's house-music renderer. One frame per 1/24 s from edit/flow.json, a pure function of song time.

    python flow.py render --project P [--from T --to T] [--draft] [--workers N]   -> render/flow (draft: flow-draft)
    python flow.py encode --project P --name NAME [--from T --to T] [--draft]       -> out/NAME.mp4 (+ -review, -small)
    python flow.py still  --project P --t T [--out F]                               one frame, for looking

Shots (edit/flow.json, written by flow_edit.py) are plates, zoom chains or kaleidoscopes. A plate moves with depth
parallax (plates/prep/<plate>/depth.png, white = near): one smooth per-pixel warp where near things travel and grow
more than far things. On top: the beat (a small zoom pulse on every beat, gated by the drum envelope; downbeats
stronger), highlights that bloom on the kick (the ring breathes), drifting light leaks that follow the vocal, the
world's particles, the world's grade (split tone toward the palette, a soft S-curve, vignette, film grain). Transitions
sit on the cut: cut, dissolve, depth (far things change first), flare (a warm bloom through a dissolve) and
zoom-through (the old shot rushes in, the new one settles). The title opens over the first shot, the credits close
over the last, and the film fades to black.

No state between frames, all randomness seeded by the shot id or the frame index; only static media is memoised.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import zlib
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402
SF = kit.SF_DIR
sys.path.insert(0, str(SF))
from common import Project, Timer, emit, fail, log  # noqa: E402

EDL = os.environ.get("FLOW_EDL", "flow.json")   # another cut of the same film (v3: flow-v3.json); v2 keeps flow.json
FPS = 24
BASE_ZOOM = 1.07          # room to move without showing an edge
PAR_NEAR, PAR_FAR = 1.0, 0.25   # how much of the camera move near and far planes follow
PULSE_BEAT, PULSE_DOWN, PULSE_DECAY = 0.0045, 0.010, 0.16
BLOOM_BASE, BLOOM_KICK = 0.22, 0.30
GRAIN = 0.018
FONT_LIGHT = ("/System/Library/Fonts/Avenir Next.ttc", "Ultra Light")
FONT_REG = ("/System/Library/Fonts/Avenir Next.ttc", "Regular")
FONT_TITLE = ("/System/Library/Fonts/Supplemental/Didot.ttc", "Regular")


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def ease5(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * x * (x * (6 * x - 15) + 10)


def hexrgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def font(spec, size):
    from PIL import ImageFont
    path, style = spec
    for i in range(24):
        try:
            f = ImageFont.truetype(path, size, index=i)
        except OSError:
            break
        if f.getname()[1] == style:
            return f
    return ImageFont.truetype(path, size)


class Flow:
    def __init__(self, root: str | Path, scale: float = 1.0):
        self.p = Project(root)
        self.edl = json.loads(self.p.path("edit", EDL).read_text())
        self.W, self.H = int(round(1920 * scale)) // 2 * 2, int(round(1080 * scale)) // 2 * 2
        self.k = scale
        self.shots = self.edl["shots"]
        self.t0s = [s["t0"] for s in self.shots]
        b = json.loads(self.p.path("analysis", "beats.json").read_text())
        self.beats = np.array(b["beats"], np.float64)
        self.down = set(round(x, 3) for x in b["downbeats"])
        h = json.loads(self.p.path("analysis", "hits.json").read_text())
        env = h["env24"]
        self.env = {k: np.array(v, np.float32) for k, v in env.items()}
        for k, v in self.env.items():                      # normalise each envelope to its 95th percentile
            ref = float(np.percentile(v, 95)) or 1.0
            self.env[k] = np.clip(v / ref, 0, 1.5)
        w = self.p.get("world") or {}
        self.pal = [hexrgb(c) for c in w.get("palette", ["#111111", "#444444", "#aaaaaa", "#ffffff"])]
        self.particles = w.get("particles", "dust")
        self.duration = float(self.edl["duration"])
        self.cache = {}

    # ------------------------------------------------------------------ media (memoised, static)
    def media(self, rel: str, depth_rel: str | None = None):
        key = (rel, depth_rel, self.W)
        if key in self.cache:
            return self.cache[key]
        img = cv2.cvtColor(cv2.imread(str(self.p.path(rel)), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        img = cv2.resize(img, (self.W, self.H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        depth = None
        if depth_rel and self.p.path(depth_rel).exists():
            d = cv2.imread(str(self.p.path(depth_rel)), cv2.IMREAD_GRAYSCALE)
            d = cv2.resize(d, (self.W, self.H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
            depth = cv2.GaussianBlur(d, (0, 0), 3 * self.k)
        if len(self.cache) > 24:
            self.cache.pop(next(iter(self.cache)))
        self.cache[key] = (img, depth)
        return img, depth

    @lru_cache(maxsize=2)
    def grid(self):
        ys, xs = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        return xs - self.W / 2, ys - self.H / 2

    @lru_cache(maxsize=2)
    def vignette(self):
        x, y = self.grid()
        r = np.sqrt((x / (self.W / 2)) ** 2 + (y / (self.H / 2)) ** 2) / math.sqrt(2)
        return (1 - 0.42 * np.clip(r - 0.35, 0, 1) ** 1.6 / 0.65 ** 1.6)[..., None].astype(np.float32)

    @lru_cache(maxsize=1)
    def grain_tiles(self):
        rng = np.random.default_rng(7)
        return [cv2.GaussianBlur(rng.normal(0, 1, (self.H, self.W)).astype(np.float32), (0, 0), 0.6 * max(self.k, .5))
                for _ in range(6)]

    # ------------------------------------------------------------------ the track
    def env_at(self, name: str, t: float) -> float:
        e = self.env.get(name)
        if e is None or not len(e):
            return 0.0
        i = min(max(int(t * FPS), 0), len(e) - 1)
        return float(e[i])

    def env_smooth(self, name, t, span=1.0):
        e = self.env.get(name)
        if e is None or not len(e):
            return 0.0
        a, b = max(0, int((t - span) * FPS)), max(1, int(t * FPS) + 1)
        return float(np.mean(e[a:min(b, len(e))])) if b > a else 0.0

    def pulse(self, t: float, strength: float = 1.0) -> float:
        """Zoom pulse: each beat at or before t decays; downbeats hit harder; gated by the drums."""
        i = int(np.searchsorted(self.beats, t, side="right"))
        z = 0.0
        for b in self.beats[max(0, i - 3):i]:
            dt = t - b
            if dt < 0 or dt > 4 * PULSE_DECAY:
                continue
            d = self.env_at("drums", b)
            if d < 0.2:
                continue
            amp = PULSE_DOWN if round(float(b), 3) in self.down else PULSE_BEAT
            z += amp * min(d, 1.0) * math.exp(-dt / PULSE_DECAY)
        return z * strength

    def kick(self, t: float) -> float:
        """0..1: how hard the last beat is still ringing (drives the bloom)."""
        i = int(np.searchsorted(self.beats, t, side="right"))
        if i == 0:
            return 0.0
        b = float(self.beats[i - 1])
        return min(self.env_at("drums", b), 1.0) * math.exp(-(t - b) / 0.22)

    def shot_index(self, t: float) -> int:
        import bisect
        return max(0, bisect.bisect_right(self.t0s, t + 1e-9) - 1)

    # ------------------------------------------------------------------ one shot's picture
    def camera(self, s: dict, t: float) -> dict:
        d = max(s["t1"] - s["t0"], 1e-3)
        u = (t - s["t0"]) / d                       # not clamped: shots keep moving through their transitions
        a = s.get("amp", 1.0)
        m = {"z": BASE_ZOOM, "ox": 0.0, "oy": 0.0, "rot": 0.0, "fx": s.get("focus", [0.5, 0.5])}
        mv = s.get("move", "push")
        uu = 0.15 * u + 0.85 * (ease(u) if 0 <= u <= 1 else u)
        if mv == "push":
            m["z"] = BASE_ZOOM + 0.12 * a * uu
        elif mv == "pull":
            m["z"] = BASE_ZOOM + 0.12 * a * (1 - uu)
        elif mv in ("drift-l", "drift-r"):
            sg = -1 if mv == "drift-l" else 1
            m.update(z=BASE_ZOOM + 0.05, ox=sg * a * (-0.045 + 0.09 * uu) * self.W)
        elif mv in ("rise", "sink"):
            sg = -1 if mv == "rise" else 1
            m.update(z=BASE_ZOOM + 0.05, oy=sg * a * (-0.045 + 0.09 * uu) * self.H)
        elif mv in ("orbit-l", "orbit-r"):
            sg = -1 if mv == "orbit-l" else 1
            m.update(z=BASE_ZOOM + 0.06 + 0.04 * a * uu, ox=sg * a * (-0.035 + 0.07 * uu) * self.W,
                     rot=sg * a * (-1.2 + 2.4 * uu))
        elif mv == "float":
            w = 2 * math.pi * (t - s["t0"]) / 19.0
            m.update(z=BASE_ZOOM + 0.04 + 0.02 * math.sin(w * 0.7), ox=0.018 * a * self.W * math.sin(w),
                     oy=0.012 * a * self.H * math.sin(w * 1.3 + 1), rot=0.5 * a * math.sin(w * 0.5))
        m["z"] *= 1 + self.pulse(t, s.get("pulse", 1.0))
        return m

    def warp(self, img, depth, m) -> np.ndarray:
        """Camera + depth parallax as one remap: near pixels follow the move fully, far ones a quarter."""
        X, Y = self.grid()
        fx, fy = m["fx"]
        cx, cy = (fx - 0.5) * self.W * (1 - 1 / m["z"]), (fy - 0.5) * self.H * (1 - 1 / m["z"])
        c, s_ = math.cos(math.radians(m["rot"])), math.sin(math.radians(m["rot"]))
        Xr, Yr = c * X + s_ * Y, -s_ * X + c * Y
        if depth is None:
            k = 1.0
            sx = Xr / m["z"] - m["ox"] / m["z"] + cx + self.W / 2
            sy = Yr / m["z"] - m["oy"] / m["z"] + cy + self.H / 2
        else:
            sx = Xr / m["z"] - m["ox"] / m["z"] + cx + self.W / 2
            sy = Yr / m["z"] - m["oy"] / m["z"] + cy + self.H / 2
            for _ in range(2):
                d = cv2.remap(depth, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
                k = PAR_FAR + (PAR_NEAR - PAR_FAR) * d
                z = 1 + (m["z"] - 1) * k
                r = m["rot"] * k
                c, s_ = np.cos(np.radians(r)), np.sin(np.radians(r))
                Xr, Yr = c * X + s_ * Y, -s_ * X + c * Y
                sx = (Xr - m["ox"] * k) / z + cx * k + self.W / 2
                sy = (Yr - m["oy"] * k) / z + cy * k + self.H / 2
        return cv2.remap(img, sx.astype(np.float32), sy.astype(np.float32), cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_REFLECT)

    def plate_frame(self, s, t):
        img, depth = self.media(s["img"], s.get("depth"))
        return self.warp(img, depth, self.camera(s, t))

    def zoom_frame(self, s, t):
        """An infinite zoom through a chain of outpainted images. chain[k] holds chain[k-1] at a measured placement
        (s["placement"][k-1] = {scale, cx, cy}, normalised, from zoomchain.measure). Each image's box is known in the
        outermost image's coordinates; the camera's view runs from the outermost box to the innermost, its size
        interpolated in log space and its centre with the size, so every integer level frames one image exactly."""
        imgs = [self.media(r)[0] for r in s["chain"]]
        n = len(imgs) - 1
        pl = s.get("placement") or [{"scale": 0.5, "cx": 0.5, "cy": 0.5}] * n
        S, O = [0.0] * (n + 1), [(0.0, 0.0)] * (n + 1)       # box of image j in outer coords: origin O, size S
        S[n] = 1.0
        for j in range(n - 1, -1, -1):
            q = pl[j]                                        # placement of image j inside image j+1
            S[j] = S[j + 1] * q["scale"]
            O[j] = (O[j + 1][0] + S[j + 1] * (q["cx"] - q["scale"] / 2),
                    O[j + 1][1] + S[j + 1] * (q["cy"] - q["scale"] / 2))
        u = min(max((t - s["t0"]) / max(s["t1"] - s["t0"], 1e-3), 0.0), 1.0)
        prog = 0.35 * u + 0.65 * ease5(u)
        L = n * (1 - prog) if s.get("direction", "in") == "in" else n * prog
        L = min(max(L - self.pulse(t, 0.8) * 3, 0.0), float(n))
        j0 = min(int(math.floor(L)), n - 1)
        f = L - j0
        lsz = math.log(S[j0]) * (1 - f) + math.log(S[j0 + 1]) * f
        Sz = math.exp(lsz)
        w = (Sz - S[j0]) / max(S[j0 + 1] - S[j0], 1e-9)
        C0 = (O[j0][0] + S[j0] / 2, O[j0][1] + S[j0] / 2)
        C1 = (O[j0 + 1][0] + S[j0 + 1] / 2, O[j0 + 1][1] + S[j0 + 1] / 2)
        V = (C0[0] + w * (C1[0] - C0[0]), C0[1] + w * (C1[1] - C0[1]))
        X, Y = self.grid()
        rot = math.radians(1.2 * math.sin(2 * math.pi * (t - s["t0"]) / 23.0))
        c, s_ = math.cos(rot), math.sin(rot)
        Xr, Yr = (c * X + s_ * Y) / self.W, (-s_ * X + c * Y) / self.H      # -0.5..0.5 of the frame
        Px, Py = V[0] + Sz * Xr, V[1] + Sz * Yr                              # outer coords of every pixel
        kk = next(j for j in range(n, -1, -1) if j == 0 or S[j - 1] < Sz * 0.999)
        out = None
        for j in range(kk, -1, -1):
            if S[j] / Sz * self.W < 16:
                break
            qx, qy = (Px - O[j][0]) / S[j], (Py - O[j][1]) / S[j]
            sx, sy = (qx * self.W).astype(np.float32), (qy * self.H).astype(np.float32)
            layer = cv2.remap(imgs[j], sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            if out is None:
                out = layer
                continue
            fe = 0.16
            al = np.clip(np.minimum(qx, 1 - qx) / fe, 0, 1) * np.clip(np.minimum(qy, 1 - qy) / fe, 0, 1)
            al = (al * al * (3 - 2 * al))[..., None]
            out = out * (1 - al) + layer * al
        return out

    def kaleido(self, base, s, t):
        """Mirror the frame into n wedges around the centre, slowly turning, stepping a little on each downbeat."""
        n = s.get("wedges", 6)
        X, Y = self.grid()
        r = np.sqrt(X * X + Y * Y)
        th = np.arctan2(Y, X)
        i = int(np.searchsorted(self.beats, t, side="right"))
        steps = sum(1 for b in self.beats[:i] if b >= s["t0"] and round(float(b), 3) in self.down)
        th = th + 0.05 * (t - s["t0"]) + 0.12 * steps
        w = 2 * math.pi / n
        a = np.mod(th, w)
        a = np.where(a > w / 2, w - a, a)
        sx = (np.cos(a) * r * 1.15 + self.W / 2).astype(np.float32)
        sy = (np.sin(a) * r * 1.15 + self.H * 0.56).astype(np.float32)
        k = cv2.remap(base, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        m = float(k.mean())
        k = np.clip((k - m) * 1.3 + m * 0.92, 0, 1)                     # a mandala needs edges, not haze
        d = s["t1"] - s["t0"]
        mix = ease(min((t - s["t0"]) / 1.2, (s["t1"] - t) / 1.2, 1.0)) * s.get("mix", 1.0)
        return base * (1 - mix) + k * mix

    def clip_image(self, rel: str, i: int) -> np.ndarray:
        key = ("clipf", rel, i, self.W)
        if key in self.cache:
            return self.cache[key]
        im = cv2.cvtColor(cv2.imread(str(self.p.path(rel, "frames", f"f{i:04d}.jpg"))), cv2.COLOR_BGR2RGB)
        if im.shape[1] != self.W:
            im = cv2.resize(im, (self.W, self.H), interpolation=cv2.INTER_AREA)
        im = im.astype(np.float32) / 255
        if len(self.cache) > 24:
            self.cache.pop(next(iter(self.cache)))
        self.cache[key] = im
        return im

    def clip_frame(self, s, t) -> np.ndarray:
        """A generated clip in slow motion: clip time runs at s["speed"] from s["clip_t0"]; between two source frames
        the picture is built by optical flow (each frame warped toward the in-between moment, then blended), so slow
        motion doesn't stutter or ghost. Past the clip's end it plays back the other way (ping-pong)."""
        meta = s["clip_meta"]
        fps, n = float(meta["fps"]), int(meta["n"])
        span = (n - 1) / fps
        ct = s.get("clip_t0", 0.0) + max(0.0, t - s["t0"]) * s.get("speed", 0.5)
        if s.get("skip"):          # {"frames": F, "over": S}: drop F whole frames, one every S/F seconds (re-sync a beat)
            sk = s["skip"]
            ct += min(sk["frames"], int(max(0.0, t - s["t0"]) / (sk["over"] / sk["frames"]))) / fps
        if meta.get("loop"):
            period = 2 * span
            ct = ct % period
            if ct > span:
                ct = period - ct
        ct = min(ct, span)
        fi = ct * fps
        i0 = min(int(math.floor(fi)), n - 1)
        i1 = min(i0 + 1, n - 1)
        a = fi - i0
        A = self.clip_image(s["clip"], i0)
        if a < 0.02 or i1 == i0:
            base = A
        else:
            B = self.clip_image(s["clip"], i1)
            if a > 0.98:
                base = B
            else:
                base = self.interp(A, B, a, (s["clip"], i0))
        m = self.camera({**s, "amp": s.get("amp", 1.0) * 0.6}, t)
        return self.warp(base, None, m)

    def interp(self, A, B, a, key):
        sw, sh = self.W // 2, self.H // 2
        fk = ("flow", key, self.W)
        if fk not in self.cache:
            ga = cv2.cvtColor((cv2.resize(A, (sw, sh)) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
            gb = cv2.cvtColor((cv2.resize(B, (sw, sh)) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
            dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
            fab = dis.calc(ga, gb, None)
            fba = dis.calc(gb, ga, None)
            up = lambda f: cv2.resize(f, (self.W, self.H)) * (self.W / sw)
            self.cache[fk] = (up(fab), up(fba))
        fab, fba = self.cache[fk]
        X, Y = self.grid()
        gx, gy = X + self.W / 2, Y + self.H / 2
        wa = cv2.remap(A, (gx - a * fab[..., 0]).astype(np.float32), (gy - a * fab[..., 1]).astype(np.float32),
                       cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        wb = cv2.remap(B, (gx - (1 - a) * fba[..., 0]).astype(np.float32), (gy - (1 - a) * fba[..., 1]).astype(np.float32),
                       cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        return wa * (1 - a) + wb * a

    def shot_picture(self, s, t) -> np.ndarray:
        kind = s.get("kind", "plate")
        if kind == "clip":
            return self.clip_frame(s, t)
        if kind == "zoom":
            x = self.zoom_frame(s, t)
        else:
            x = self.plate_frame(s, t)
            if kind == "kaleido":
                x = self.kaleido(x, s, t)
        return x

    # ------------------------------------------------------------------ transitions
    def frame_at(self, t: float) -> np.ndarray:
        i = self.shot_index(t)
        s = self.shots[i]
        # an incoming transition of this shot, or the next shot's transition starting before our end
        for j in (i, i + 1):
            if j <= 0 or j >= len(self.shots):
                continue
            nx = self.shots[j]
            tr = nx.get("tin") or {"kind": "cut"}
            d = float(tr.get("dur", 0))
            if tr["kind"] == "cut" or d <= 0:
                continue
            a = {"zoom-through": 0.75, "flare": 0.5}.get(tr["kind"], 0.5)
            w0, w1 = nx["t0"] - d * a, nx["t0"] + d * (1 - a)
            if w0 <= t < w1:
                return self.transition(self.shots[j - 1], nx, t, (t - w0) / (w1 - w0), tr)
        return self.shot_picture(s, t)

    def transition(self, A, B, t, p, tr):
        kind = tr["kind"]
        if kind == "zoom-through":
            pa = min(p / 0.75, 1.0)
            a = self.shot_picture({**A, "amp": A.get("amp", 1)}, t)
            za = 1 + 1.6 * pa ** 2.2
            a = self.zoom_img(a, za, blur=pa)
            b = self.shot_picture(B, t)
            pb = max((p - 0.6) / 0.4, 0.0)
            b = self.zoom_img(b, 1 + 0.35 * (1 - ease(pb)), blur=0.6 * (1 - pb))
            x = a * (1 - ease(pb)) + b * ease(pb)
            return x + 0.35 * math.exp(-((p - 0.72) / 0.12) ** 2) * (1 - x)
        a = self.shot_picture(A, t)
        b = self.shot_picture(B, t)
        e = ease(p)
        if kind == "depth" and B.get("depth"):
            _, dB = self.media(B["img"], B.get("depth"))
            if dB is not None:
                al = np.clip((p * 1.5 - 0.5 * dB) / 1.0, 0, 1)[..., None]
                al = al * al * (3 - 2 * al)
                return a * (1 - al) + b * al
        x = a * (1 - e) + b * e
        if kind == "flare":
            g = tr.get("gain", 0.45) * math.exp(-((p - 0.5) / 0.22) ** 2)
            warm = self.pal[3] * 0.6 + np.array([1.0, 0.85, 0.6], np.float32) * 0.4
            x = x + g * (warm - x * 0.5) * (0.4 + 0.6 * x)
        return x

    def zoom_img(self, x, z, blur=0.0):
        M = cv2.getRotationMatrix2D((self.W / 2, self.H / 2), 0, z)
        y = cv2.warpAffine(x, M, (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        if blur > 0.05:                                            # a cheap radial blur: blend of zooms
            acc = y.copy()
            for q in (1.02, 1.045):
                M = cv2.getRotationMatrix2D((self.W / 2, self.H / 2), 0, z * (1 + (q - 1) * blur * 2))
                acc += cv2.warpAffine(x, M, (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            y = acc / 3
        return y

    # ------------------------------------------------------------------ the layers on top
    def bloom(self, x, t, s=None):
        s = s or {}
        amt = (BLOOM_BASE + BLOOM_KICK * self.kick(t)) * s.get("bloom", 1.0)
        small = cv2.resize(x, (self.W // 4, self.H // 4), interpolation=cv2.INTER_AREA)
        lum = small @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        hi = small * np.clip((lum - 0.62) / 0.3, 0, 1)[..., None]
        g = cv2.GaussianBlur(hi, (0, 0), 6) * 0.6 + cv2.GaussianBlur(hi, (0, 0), 18) * 0.6
        g = cv2.resize(g, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        return 1 - (1 - x) * (1 - amt * g)

    def leaks(self, x, t, s):
        """Two soft blobs of warm light drifting across the frame; brighter with the vocal."""
        v = self.env_smooth("vocals", t, 1.5)
        amt = 0.05 + 0.10 * min(v, 1.0) + s.get("leak", 0.0)
        if amt < 0.02:
            return x
        rng = np.random.default_rng(zlib.crc32(s["id"].encode()))
        small_w, small_h = self.W // 8, self.H // 8
        yy, xx = np.mgrid[0:small_h, 0:small_w].astype(np.float32)
        acc = np.zeros((small_h, small_w, 3), np.float32)
        for j in range(2):
            ph, sp = rng.uniform(0, 2 * math.pi), rng.uniform(0.03, 0.06)
            cx = (0.5 + 0.55 * math.sin(ph + sp * t * 2 * math.pi)) * small_w
            cy = (0.3 + 0.35 * math.cos(ph * 1.7 + sp * 0.8 * t * 2 * math.pi)) * small_h
            rad = rng.uniform(0.35, 0.6) * small_w
            blob = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (rad * rad)))
            col = self.pal[3] * 0.5 + self.pal[2] * 0.5 if j == 0 else self.pal[3]
            acc += blob[..., None] * col
        acc = cv2.resize(acc, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        return 1 - (1 - x) * (1 - amt * acc)

    def particle_layer(self, t, s):
        """The world's airborne specks: a pure function of the shot id and t. Returns (rgb add, alpha)."""
        kind = s.get("particles", self.particles)
        if kind in (None, "none", "heat", "mist"):
            return None
        rng = np.random.default_rng(zlib.crc32((s["id"] + kind).encode()))
        n = {"dust": 160, "motes": 70, "embers": 140, "sand": 220, "grass-seeds": 90}.get(kind, 100)
        layer = np.zeros((self.H, self.W), np.float32)
        x0, y0 = rng.uniform(0, 1, n), rng.uniform(0, 1, n)
        z = rng.uniform(0.2, 1.0, n)                                # 1 = near: bigger, faster, softer
        ph = rng.uniform(0, 2 * math.pi, n)
        tt = t - s["t0"] + 50
        if kind == "embers":
            vx, vy = 0.004 * np.sin(ph + tt * 0.7) * z, -(0.025 + 0.05 * z)
        elif kind == "sand":
            vx, vy = 0.09 + 0.18 * z, 0.004 * np.sin(ph + tt)
        elif kind == "grass-seeds":
            vx, vy = 0.03 + 0.05 * z, -0.004 + 0.006 * np.sin(ph + tt * 0.9)
        else:
            vx, vy = 0.006 * z + 0.004 * np.sin(ph + tt * 0.3), -0.004 * z + 0.003 * np.cos(ph + tt * 0.25)
        px = np.mod(x0 + vx * tt, 1.1) - 0.05
        py = np.mod(y0 + vy * tt, 1.1) - 0.05
        tw = 0.55 + 0.45 * np.sin(ph * 3 + tt * (1.5 + 2 * z))
        bright = (0.25 + 0.75 * tw) * (0.4 + 0.6 * z) * (1 + 0.6 * self.kick(t))
        for j in range(n):
            r = (1.0 + 3.2 * z[j] ** 2) * self.k * (1.6 if kind == "motes" else 1.0)
            cxp, cyp = int(px[j] * self.W), int(py[j] * self.H)
            if kind == "sand":
                cv2.line(layer, (cxp, cyp), (cxp + int(18 * z[j] * self.k), cyp), float(bright[j] * 0.5), 1, cv2.LINE_AA)
            else:
                cv2.circle(layer, (cxp, cyp), max(1, int(round(r))), float(bright[j]), -1, cv2.LINE_AA)
        layer = cv2.GaussianBlur(layer, (0, 0), 1.2 * self.k + (2.0 if kind == "motes" else 0.0))
        col = {"embers": np.array([1.0, 0.55, 0.18], np.float32)}.get(kind, self.pal[3] * 0.7 + 0.3)
        return layer[..., None] * col * s.get("particle_amt", 0.8)

    def mist(self, x, t, s):
        if s.get("particles", self.particles) != "mist" and not s.get("mist"):
            return x
        small = (self.W // 16, self.H // 16)
        rng = np.random.default_rng(11)
        base = rng.uniform(0, 1, (small[1] * 2, small[0] * 2)).astype(np.float32)
        base = cv2.GaussianBlur(base, (0, 0), 3)
        off = int((t * 2.5) % small[0])
        tex = np.roll(base, -off, axis=1)[:small[1], :small[0]]
        tex = (tex - tex.min()) / (np.ptp(tex) + 1e-6)
        tex = cv2.resize(tex, (self.W, self.H), interpolation=cv2.INTER_CUBIC)
        _, Y = self.grid()
        band = np.clip((Y / self.H + 0.5 - 0.45) / 0.4, 0, 1)        # thicker toward the ground
        a = (0.18 * tex * band)[..., None]
        return x * (1 - a) + (self.pal[3] * 0.85 + 0.15) * a

    def heat(self, x, t, s):
        if s.get("particles", self.particles) != "heat":
            return x
        X, Y = self.grid()
        band = np.clip((Y / self.H + 0.5 - 0.5) / 0.25, 0, 1) * np.clip((0.95 - (Y / self.H + 0.5)) / 0.2, 0, 1)
        dx = 1.6 * self.k * band * np.sin(Y * 0.09 / self.k + t * 9.0) * np.sin(X * 0.013 / self.k + t * 2.0)
        return cv2.remap(x, (X + self.W / 2 + dx).astype(np.float32), (Y + self.H / 2).astype(np.float32),
                         cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    def grade(self, x, f):
        lum = (x @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
        sh, hi = self.pal[0], self.pal[3]
        x = x + 0.10 * (1 - lum) ** 2 * (sh - 0.15) + 0.06 * lum ** 2 * (hi - 0.85)   # split tone
        x = np.clip(x, 0, 1)
        x = x + 0.22 * (x - x * x) * (2 * x - 1)                                        # gentle S
        mean = (x @ np.array([0.2126, 0.7152, 0.0722], np.float32))[..., None]
        x = mean + (x - mean) * 1.06
        x = x * self.vignette()
        gt = self.grain_tiles()[f % 6]
        x = x + GRAIN * gt[..., None] * (0.5 + 0.5 * (1 - mean))
        return x

    # ------------------------------------------------------------------ type
    @lru_cache(maxsize=4)
    def text_layer(self, which: str):
        from PIL import Image, ImageDraw
        im = Image.new("L", (self.W, self.H), 0)
        dr = ImageDraw.Draw(im)
        meta = self.edl.get("title", {})
        H = self.H

        def spaced(text, f, y, track):
            ws = [dr.textlength(ch, font=f) for ch in text]
            total = sum(ws) + track * (len(text) - 1)
            x = (self.W - total) / 2
            for ch, w in zip(text, ws):
                dr.text((x, y), ch, font=f, fill=255)
                x += w + track
        if which == "title":
            f1 = font(FONT_REG, int(0.023 * H))
            f2 = font(FONT_TITLE, int(0.085 * H))
            f3 = font(FONT_REG, int(0.024 * H))
            spaced(f"{meta.get('n', '')}   ·   {meta.get('album', '').upper()}", f1, 0.385 * H, int(0.012 * H))
            spaced(meta.get("song", ""), f2, 0.425 * H, int(0.004 * H))
            spaced(meta.get("artist", "").upper(), f3, 0.555 * H, int(0.018 * H))
        else:
            f1 = font(FONT_TITLE, int(0.05 * H))
            f2 = font(FONT_REG, int(0.024 * H))
            spaced(meta.get("song", ""), f1, 0.40 * H, int(0.003 * H))
            for i, line in enumerate(self.edl.get("credit", [])):
                spaced(line, f2, (0.50 + 0.045 * i) * H, int(0.006 * H))
        m = np.asarray(im, np.float32) / 255
        glow = cv2.GaussianBlur(m, (0, 0), 6 * self.k)
        return m, glow

    @lru_cache(maxsize=4)
    def scrim(self, which: str):
        """A wide soft shape behind the type: the type's own mask, dilated and blurred far out."""
        m, _ = self.text_layer(which)
        k = max(3, int(60 * self.k)) | 1
        d = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k // 2 | 1)))
        d = cv2.GaussianBlur(d, (0, 0), 55 * self.k)
        return np.clip(d / (d.max() + 1e-6) * 1.2, 0, 1).astype(np.float32)

    def typeset(self, x, t):
        T = self.edl.get("title_window", [1.0, 9.0])
        E = self.edl.get("end_window", [self.duration - 12, self.duration - 1.5])
        out = x
        for which, (a, b) in (("title", T), ("end", E)):
            if a - 0.1 <= t <= b + 1.6:
                al = ease((t - a) / 1.6) * (1 - ease((t - b) / 1.6))
                if al > 0.003:
                    m, glow = self.text_layer(which)
                    scrim = self.scrim(which)
                    lum = float((out * scrim[..., None]).sum() / (3 * scrim.sum() + 1e-6))
                    k = min(max((lum - 0.28) * 1.7, 0.15), 0.72)               # brighter frame, darker scrim
                    out = out * (1 - k * al * scrim[..., None])
                    out = out * (1 - 0.35 * al * glow[..., None])                 # a soft shadow behind the type
                    out = out * (1 - al * m[..., None]) + al * m[..., None] * np.array([1.0, 0.97, 0.92], np.float32)
        fo = self.edl.get("fade_out", 2.5)
        if t > self.duration - fo:
            out = out * (1 - ease((t - (self.duration - fo)) / fo))
        fi = self.edl.get("fade_in", 1.2)
        if t < fi:
            out = out * ease(t / fi)
        return out

    # ------------------------------------------------------------------ the frame
    def frame(self, f: int) -> np.ndarray:
        t = f / FPS
        s = self.shots[self.shot_index(t)]
        x = self.frame_at(t)
        x = self.heat(x, t, s)
        x = self.mist(x, t, s)
        x = self.bloom(np.clip(x, 0, 1), t, s)
        x = self.leaks(x, t, s)
        pl = self.particle_layer(t, s)
        if pl is not None:
            x = 1 - (1 - x) * (1 - np.clip(pl, 0, 1))
        x = self.grade(np.clip(x, 0, 1), f)
        x = self.typeset(np.clip(x, 0, 1), t)
        return (np.clip(x, 0, 1) * 255 + 0.5).astype(np.uint8)


# ---------------------------------------------------------------------------- running it
def _work(job):
    root, frames, out_dir, scale = job
    cv2.setNumThreads(1)
    r = Flow(root, scale)
    out = Path(out_dir)
    done = 0
    for f in frames:
        path = out / f"f{f:05d}.jpg"
        if path.exists():
            continue
        try:
            img = r.frame(f)
        except Exception:  # noqa: BLE001
            img = r.frame(f)
        tmp = out / f".f{f:05d}.{os.getpid()}.jpg"
        cv2.imwrite(str(tmp), cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 93])
        os.replace(tmp, path)
        done += 1
    return done


def render(root, f0, f1, out_dir: Path, scale, workers):
    import concurrent.futures as cf
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = [f for f in range(f0, f1) if not (out_dir / f"f{f:05d}.jpg").exists()]
    if not todo:
        return {"rendered": 0}
    n_chunks = min(len(todo), workers * 4)
    size = math.ceil(len(todo) / n_chunks)
    chunks = [todo[i:i + size] for i in range(0, len(todo), size)]
    clock, done = Timer(), 0
    with cf.ProcessPoolExecutor(max_workers=workers) as pool:
        for d in pool.map(_work, [(str(root), c, str(out_dir), scale) for c in chunks]):
            done += d
            log(f"{done}/{len(todo)} frames, {clock()} s")
    secs = clock()
    return {"rendered": done, "seconds": secs, "s_per_frame": round(secs * workers / max(done, 1), 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["render", "encode", "still"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--from", dest="from_t", type=float)
    ap.add_argument("--to", dest="to_t", type=float)
    ap.add_argument("--t", type=float)
    ap.add_argument("--out")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--workers", type=int)
    ap.add_argument("--name")
    ap.add_argument("--audio")
    ap.add_argument("--frames", help="frames folder under render/ (default flow, or flow-draft)")
    a = ap.parse_args()
    p = Project(a.project)
    edl = json.loads(p.path("edit", EDL).read_text())
    n = int(round(edl["duration"] * FPS))
    f0 = max(0, int(math.floor(a.from_t * FPS))) if a.from_t is not None else 0
    f1 = min(n, int(math.ceil(a.to_t * FPS))) if a.to_t is not None else n
    frames = p.path("render", a.frames or ("flow-draft" if a.draft else "flow"))
    if a.what == "still":
        r = Flow(a.project, 0.5 if a.draft else 1.0)
        img = r.frame(int(round(a.t * FPS)))
        out = a.out or str(p.path("render", f"still-{a.t:.1f}.jpg"))
        cv2.imwrite(out, cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
        emit({"ok": True, "still": out})
    elif a.what == "render":
        workers = a.workers or max(1, (os.cpu_count() or 4) - 2)
        res = render(a.project, f0, f1, frames, 0.5 if a.draft else 1.0, workers)
        emit({"ok": True, "frames": str(frames), "range": [f0, f1], **res})
    else:
        from render import encode
        name = a.name or "flow-v1"
        audio = p.path(a.audio) if a.audio else None
        emit({"ok": True, **encode(p, frames, name, FPS, f1 - f0, f0, audio)})


if __name__ == "__main__":
    main()
