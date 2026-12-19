"""sfx: the comic cut's sound under the song: the takes' own sound, whooshes on the camera's moves, page turns.

    sf.py mix --project P [--from T --to T] [--name v2]    render/mix/<name>.wav: the master with the bus under it
                                                           render/mix/<name>-sfx.wav: the bus alone

The master is never altered and always leads. The bus is summed under it, and wherever the sum would pass the ceiling
the bus is turned down sample by sample (a smooth gain that never exceeds what the song leaves), never the song. Both
files run from song time 0 so `sf render --encode --audio` cuts them like the master; the bus is silent outside
--from/--to. A song-only cut needs no mix: encode with the master, as v1 was.

- A take made with its own sound (`clips new --sound`) plays it while its panel plays, from the same clip time as the
  picture, faded in over TAKE_IN and out over TAKE_TAIL after the panel freezes (a gunshot's echo rings on over the
  frozen frame). Per shot, project.json `edit.shots` {shot: {sound_db, sound_cents}} moves a take's sound after it is
  levelled, or retunes it so a held tone (a foghorn) sits in the song's key instead of beating against it. Retuning
  resamples (100 cents is a semitone and 6% faster), so the sound drifts off the picture by that much: keep it for
  sounds with no sync point.
- A camera move gets a whoosh: noise through a band whose centre and loudness follow the camera's speed on screen,
  panned with the direction it travels.
- A page turn gets a paper flip: a sweep of crisp high noise with flutter and crackle, and a soft thud as it lands.
Levels follow the song: each sound's peak is set against the song's RMS around it (*_REL_DB), so a whoosh is heard in a
loud chorus and stays small in a quiet verse, and a gunshot punches without topping the song. The procedural sounds are
placeholders a recorded or generated library can replace (audio/sfx/inbox).
"""
from __future__ import annotations

import math
import subprocess

import numpy as np

from common import Project, emit, fail, ffprobe, write_json

SR = 48000
CEILING_DB = -1.0                 # the sum never passes this (dBFS); only the bus gives way
TAKE_IN, TAKE_TAIL = 0.012, 0.45  # fade in on landing; ring-out after the freeze (s)
TAKE_FLOOR_DB = -55.0             # a take quieter than this (RMS) was made silent
TAKE_REL_DB = 0.0                 # a take's loudest moment peaks at the song's RMS around it (its peaks stay on top)
WHOOSH_REL_DB, FLIP_REL_DB = -5.0, -2.0  # a whoosh's and a page turn's peak against the song's RMS around them
PEAK_RANGE_DB = (-32.0, -8.0)     # any sound's peak stays inside this (dBFS)
TAKE_GAIN_DB = (-20.0, 6.0)       # and a take is moved at most this far from its delivered level
REL_WINDOW = 0.3                  # the song's RMS is measured this far either side (s)
V_REF = 3.0                       # a whoosh is full at three frame widths of travel per second
CAM_HZ = 100                      # the camera is sampled this often for the sound


def _db(x: float) -> float:
    return 10 ** (x / 20)


def _decode(path) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)


def _band(x: np.ndarray, lo: float | None, hi: float | None, order: int = 4) -> np.ndarray:
    from scipy.signal import butter, sosfilt
    if lo and hi:
        sos = butter(order, [lo, hi], "bandpass", fs=SR, output="sos")
    elif lo:
        sos = butter(order, lo, "highpass", fs=SR, output="sos")
    else:
        sos = butter(order, hi, "lowpass", fs=SR, output="sos")
    return sosfilt(sos, x, axis=0)


def _pink(n: int, rng) -> np.ndarray:
    X = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = f[1]
    x = np.fft.irfft(X / np.sqrt(f / 1000), n)
    return x / (np.std(x) + 1e-12)


def _pan(pan: np.ndarray) -> tuple:
    a = (np.clip(pan, -1, 1) + 1) * math.pi / 4
    return np.cos(a), np.sin(a)


# ----------------------------------------------------------------------------- the sounds

def whoosh(v: np.ndarray, pan: np.ndarray, rng) -> np.ndarray:
    """A whoosh over a speed curve v (0..1, one value per CAM_HZ step) panned by pan (-1 left .. 1 right)."""
    from scipy.signal import istft, stft
    n = int(len(v) * SR / CAM_HZ)
    nfft, hop = 2048, 512
    out = np.zeros((n, 2))
    for ch in range(2):
        f, tt, Z = stft(_pink(n, rng), SR, nperseg=nfft, noverlap=nfft - hop)
        vv = np.interp(tt, np.arange(len(v)) / CAM_HZ, v)
        pp = np.interp(tt, np.arange(len(v)) / CAM_HZ, pan)
        fc = 220.0 * (1 + 15 * vv ** 0.8)                         # the band rises with the speed
        lf = np.log(np.maximum(f, 20.0))[:, None]
        band = np.exp(-0.5 * ((lf - np.log(fc)[None, :]) / 0.6) ** 2)
        gl, gr = _pan(pp)
        g = (vv ** 1.4) * (gl if ch == 0 else gr)
        _, y = istft(Z * band * g[None, :], SR, nperseg=nfft, noverlap=nfft - hop)
        out[:, ch] = y[:n] if len(y) >= n else np.pad(y, (0, n - len(y)))
    return out


def page_turn(d: float, rng) -> np.ndarray:
    """A paper flip lasting d seconds, then the page landing: high swoosh with flutter and crackle, a soft thud."""
    n = int((d + 0.3) * SR)
    t = np.arange(n) / SR
    u = np.clip(t / d, 0, 1)
    env = np.sin(math.pi * u) ** 1.4 * (t < d)
    flutter = 1 + 0.55 * np.sin(2 * math.pi * (16 + 14 * u) * t + rng.uniform(0, 6.3))
    sw = _band(np.stack([_pink(n, rng), _pink(n, rng)], 1), 1400, 9000) * (env * flutter)[:, None]
    crack = np.zeros((n, 2))
    for at in rng.uniform(0, 0.55 * d, rng.poisson(45 * d)):
        i, k = int(at * SR), int(rng.uniform(0.0008, 0.003) * SR)
        crack[i:i + k] += rng.standard_normal((min(k, n - i), 2)) * rng.uniform(0.3, 1.0) * np.hanning(k)[:n - i, None]
    crack = _band(crack, 2500, None)
    land = t >= d
    thud = _band(rng.standard_normal((n, 2)), None, 320) * (land * np.exp(-np.maximum(t - d, 0) / 0.035))[:, None]
    slap = _band(rng.standard_normal((n, 2)), 1800, None) * (land * np.exp(-np.maximum(t - d, 0) / 0.006))[:, None]
    x = 0.8 * sw / (np.abs(sw).max() + 1e-12) + 0.5 * crack / (np.abs(crack).max() + 1e-12) + \
        0.9 * thud / (np.abs(thud).max() + 1e-12) + 0.35 * slap / (np.abs(slap).max() + 1e-12)
    return x / (np.abs(x).max() + 1e-12)


# ----------------------------------------------------------------------------- the bus

def _camera_track(cr, t0: float, t1: float) -> dict:
    """The camera sampled at CAM_HZ: on-screen speed (frame widths per second), horizontal direction, flip spans."""
    ts = np.arange(t0, t1, 1 / CAM_HZ)
    cams = [cr.camera(t) for t in ts]
    speed, dirx = np.zeros(len(ts)), np.zeros(len(ts))
    diag = 0.5 * math.hypot(cr.W, cr.H)
    for i in range(1, len(ts)):
        a, b = cams[i - 1], cams[i]
        if a["mode"] != "view" or b["mode"] != "view" or a["page"] != b["page"] or not (a["moving"] or b["moving"]):
            continue                                              # a cut between panels makes no sound
        (ax, ay, aw), (bx, by, bw) = a["view"], b["view"]
        s = cr.W / (0.5 * (aw + bw))
        travel = math.hypot(bx - ax, by - ay) * s + abs(math.log(bw / aw)) * diag
        speed[i] = travel * CAM_HZ / cr.W
        dirx[i] = (bx - ax) * s * CAM_HZ / cr.W
    flips, cur = [], None
    for t, c in zip(ts, cams):
        if c["mode"] == "flip" and cur is None:
            cur = [t, t]
        elif c["mode"] == "flip":
            cur[1] = t
        elif cur is not None:
            flips.append(tuple(cur))
            cur = None
    if cur is not None:
        flips.append(tuple(cur))
    return {"t": ts, "speed": speed, "dirx": dirx, "flips": flips}


def _level(song: np.ndarray, t: float, rel: float) -> float:
    """The peak (linear) for a sound at song time t: the song's RMS around it plus rel dB, inside PEAK_RANGE_DB."""
    a, b = max(0, int((t - REL_WINDOW) * SR)), int((t + REL_WINDOW) * SR)
    rms = 20 * math.log10(np.sqrt(np.mean(song[a:b] ** 2)) + 1e-12) if b > a else PEAK_RANGE_DB[0]
    return _db(min(max(rms + rel, PEAK_RANGE_DB[0]), PEAK_RANGE_DB[1]))


def build_bus(p: Project, edl: dict, book: dict, t0: float, t1: float, song: np.ndarray) -> tuple[np.ndarray, dict]:
    from comic import ComicRenderer
    rng = np.random.default_rng(20261012)
    n = len(song)
    bus = np.zeros((n, 2))
    cr = ComicRenderer(p, edl, book)
    shots = {e["id"]: e for e in edl["shots"]}
    report = {"takes": [], "whooshes": 0, "turns": 0}

    for r in book["plan"]:                                        # the takes' own sound
        e = shots[r["shot"]]
        if e["source"] != "take" or r["freeze"] <= t0 or r["arrive"] >= t1:
            continue
        if not any(s.get("codec_type") == "audio" for s in ffprobe(p.path(e["file"]))["streams"]):
            continue
        a = _decode(p.path(e["file"]))
        if 20 * math.log10(np.sqrt(np.mean(a ** 2)) + 1e-12) < TAKE_FLOOR_DB:
            continue
        play = r["freeze"] - r["arrive"]
        span = play + TAKE_TAIL
        speed = float(e.get("speed", 1.0))
        snd = e.get("sound") or {}
        tune = 2 ** (float(snd.get("sound_cents", 0.0)) / 1200)  # retuned by reading faster or slower
        src_t = e.get("clip_t0", 0.0) + np.arange(int(span * SR)) / SR * speed * tune
        if e.get("reverse"):                                      # backwards from its end, like the picture
            src_t = (len(a) - 1) / SR - src_t
        seg = np.stack([np.interp(src_t * SR, np.arange(len(a)), a[:, c], left=0.0, right=0.0) for c in range(2)], 1)
        tt = np.arange(len(seg)) / SR
        env = np.clip(tt / TAKE_IN, 0, 1) * np.where(tt < play, 1.0, np.cos(np.clip((tt - play) / TAKE_TAIL, 0, 1)
                                                                              * math.pi / 2) ** 2)
        seg *= env[:, None]
        loud = int(np.argmax(np.abs(seg).max(axis=1)))
        want = _level(song, r["arrive"] + loud / SR, TAKE_REL_DB)
        gain = min(max(want / (np.abs(seg).max() + 1e-12), _db(TAKE_GAIN_DB[0])), _db(TAKE_GAIN_DB[1]))
        gain *= _db(float(snd.get("sound_db", 0.0)))
        i0 = int(round(r["arrive"] * SR))
        k = min(len(seg), n - i0)
        if k > 0:
            bus[i0:i0 + k] += seg[:k] * gain
            report["takes"].append({"shot": r["shot"], "gain_db": round(20 * math.log10(gain), 1),
                                    "peak_at": round(r["arrive"] + loud / SR, 2), **({"sound": snd} if snd else {})})

    cam = _camera_track(cr, t0, t1)                               # whooshes, one per moving stretch
    v = np.clip(cam["speed"] / V_REF, 0, 1.5) / 1.5
    moving = v > 0.02
    edges = np.flatnonzero(np.diff(np.r_[0, moving.astype(int), 0]))
    for a_i, b_i in zip(edges[::2], edges[1::2]):
        a_i, b_i = max(0, a_i - 5), min(len(v), b_i + 15)         # a little air either side
        seg_v = v[a_i:b_i]
        pan = np.clip(cam["dirx"][a_i:b_i] / (V_REF * 0.6), -0.7, 0.7)
        w = whoosh(seg_v, pan, rng)
        mid = cam["t"][a_i + int(np.argmax(seg_v))]
        w *= _level(song, mid, WHOOSH_REL_DB) * min(1.0, seg_v.max() / 0.6) / (np.abs(w).max() + 1e-12)
        i0 = int(round(cam["t"][a_i] * SR))
        k = min(len(w), n - i0)
        bus[i0:i0 + k] += w[:k]
        report["whooshes"] += 1

    for f0, f1 in cam["flips"]:                                   # page turns
        x = page_turn(max(0.25, f1 - f0 + 1 / CAM_HZ), rng) * _level(song, 0.5 * (f0 + f1), FLIP_REL_DB)
        i0 = int(round(f0 * SR))
        k = min(len(x), n - i0)
        bus[i0:i0 + k] += x[:k]
        report["turns"] += 1
    return bus, report


def under(song: np.ndarray, bus: np.ndarray, ceiling_db: float = CEILING_DB) -> tuple[np.ndarray, float]:
    """song + g * bus with g <= 1 the most the song leaves under the ceiling, smoothed so it never overshoots
    (a moving minimum, then a box average of the same width, stays below the raw limit)."""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    c = _db(ceiling_db)
    room = np.maximum(c - np.abs(song), 0)
    need = np.abs(bus)
    g = np.min(np.where(need > 1e-9, np.minimum(1.0, room / np.maximum(need, 1e-9)), 1.0), axis=1)
    w = int(0.01 * SR)
    g = uniform_filter1d(minimum_filter1d(g, w), w)
    return song + bus * g[:, None], float(g.min())


def cmd_mix(a) -> None:
    import soundfile as sf
    p = Project(a.project)
    edl, book = p.load("edit/edl.json"), p.load("edit/pages.json", required=False)
    if not book or book.get("built") != edl.get("built"):
        fail("the comic pages are missing or older than the edit list", hint="sf edit build --project P (edit.style comic)")
    song, sr = sf.read(str(p.song), always_2d=True)
    if sr != SR:
        fail(f"the master is {sr} Hz; the mix works at {SR}")
    t0 = max(0.0, a.from_t or 0.0)
    t1 = min(len(song) / SR, a.to_t or len(song) / SR)
    bus, report = build_bus(p, edl, book, t0, t1, song)
    i0, i1 = int(t0 * SR), int(t1 * SR)
    bus[:i0] = 0
    bus[i1:] = 0
    mix, gmin = under(song, bus)
    out = p.path("render", "mix")
    out.mkdir(parents=True, exist_ok=True)
    name = a.name or "v2"
    sf.write(str(out / f"{name}.wav"), mix.astype(np.float32), SR, subtype="PCM_24")
    sf.write(str(out / f"{name}-sfx.wav"), bus.astype(np.float32), SR, subtype="PCM_24")
    meta = {"from": t0, "to": t1, "ceiling_db": CEILING_DB, "rel_db": {"take": TAKE_REL_DB, "whoosh": WHOOSH_REL_DB,
            "flip": FLIP_REL_DB}, "bus_gain_min": round(gmin, 3), **report,
            "song_peak_db": round(20 * math.log10(np.abs(song[i0:i1]).max() + 1e-12), 2),
            "mix_peak_db": round(20 * math.log10(np.abs(mix[i0:i1]).max() + 1e-12), 2),
            "bus_peak_db": round(20 * math.log10(np.abs(bus[i0:i1]).max() + 1e-12), 2),
            "untouched_outside_bus": bool(np.array_equal(mix[np.all(bus == 0, axis=1)],
                                                         song[np.all(bus == 0, axis=1)]))}
    write_json(out / f"{name}.json", meta)
    emit({"ok": True, "mix": p.rel(out / f"{name}.wav"), "bus": p.rel(out / f"{name}-sfx.wav"), **meta,
          "next": f"sf render --project P --encode --audio render/mix/{name}.wav --name {name}"})
