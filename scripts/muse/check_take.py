#!/usr/bin/env python3
"""Measure a music take: did it copy the song window, and does the picture move on the beat?

    check_take.py --clip w-ch1a [--take N]

- audio: cross-correlates the take's soundtrack with the song window it was given (offset in ms, peak correlation);
  1.0 at 0 ms is an exact copy.
- beat: per-frame motion energy (mean absolute frame difference, 24 fps), its onsets, and how they line up with the
  song's beat grid inside the window: the phase coherence R (0 = no relation, 1 = every onset on the same phase) and
  the mean phase in beats (0 = on the beat). Compared against shuffled grids for a baseline.
- writes clips/<id>/take-N.review.mp4: the take with the master song window remuxed (what the edit will play).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
FILM = ROOT / "film"


def pcm(path: Path, sr: int = 16000, t0: float | None = None, t1: float | None = None) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error"]
    if t0 is not None:
        cmd += ["-ss", f"{t0:.3f}", "-to", f"{t1:.3f}"]
    cmd += ["-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, dtype=np.float32)


def env(x: np.ndarray, sr: int, hop: int) -> np.ndarray:
    n = len(x) // hop
    return np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(1) + 1e-12)


def audio_match(take: Path, src: Path, t0: float, t1: float) -> dict:
    sr = 16000
    a, b = pcm(take, sr), pcm(src, sr, t0, t1)
    n = min(len(a), len(b))
    a, b = a[:n] - a[:n].mean(), b[:n] - b[:n].mean()
    # envelope correlation is robust to codec changes; the lag search covers +-1 s
    hop = 160
    ea, eb = env(a, sr, hop), env(b, sr, hop)
    ea, eb = (ea - ea.mean()) / (ea.std() + 1e-9), (eb - eb.mean()) / (eb.std() + 1e-9)
    best = (-2.0, 0)
    for lag in range(-100, 101):
        if lag >= 0:
            x, y = ea[lag:], eb[: len(eb) - lag]
        else:
            x, y = ea[: lag], eb[-lag:]
        c = float((x * y).mean())
        if c > best[0]:
            best = (c, lag)
    return {"envelope_corr": round(best[0], 3), "offset_ms": best[1] * hop * 1000 // sr}


def motion(take: Path) -> np.ndarray:
    w, h = 160, 90
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(take), "-vf", f"scale={w}:{h},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, dtype=np.uint8).reshape(-1, h, w).astype(np.float32)
    return np.concatenate([[0], np.abs(np.diff(fr, axis=0)).mean((1, 2))])


def beat_fit(m: np.ndarray, beats: np.ndarray, fps: float = 24.0) -> dict:
    # onset strength = positive change of motion energy, smoothed lightly
    d = np.maximum(0, np.diff(m, prepend=m[0]))
    d = np.convolve(d, [0.25, 0.5, 0.25], mode="same")
    t = np.arange(len(d)) / fps
    thr = np.percentile(d, 75)
    peaks = [i for i in range(1, len(d) - 1) if d[i] >= d[i - 1] and d[i] > d[i + 1] and d[i] > thr]
    if len(beats) < 3 or not peaks:
        return {"onsets": len(peaks), "R": None}
    period = float(np.median(np.diff(beats)))

    def coherence(grid0: float) -> tuple[float, float]:
        ph = 2 * np.pi * ((t[peaks] - grid0) / period)
        wts = d[peaks]
        z = (wts * np.exp(1j * ph)).sum() / wts.sum()
        return float(abs(z)), float((np.angle(z) / (2 * np.pi)) % 1.0)

    R, phase = coherence(beats[0])
    rng = np.random.default_rng(0)
    base = [coherence(beats[0] + rng.uniform(0, period))[0] for _ in range(200)]
    # half-beat grid too (dancers often hit the "and")
    return {"onsets": len(peaks), "period_s": round(period, 3), "R": round(R, 3),
            "mean_phase_beats": round(phase if phase <= 0.5 else phase - 1, 3),
            "R_note": "R is phase-invariant: a constant offset does not lower it; compare mean_phase to 0",
            "motion_mean": round(float(m.mean()), 2)}


def lips(take: Path, vocal: Path, t0: float, t1: float, fps: float = 24.0) -> dict:
    """Mouth-region motion of the largest face against the vocal stem's loudness: best lag in frames and its r."""
    import cv2
    if not hasattr(cv2, "CascadeClassifier"):
        return {"skipped": "this OpenCV build has no face detector; judge lips by eye in the review copy"}
    cas = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(str(take))
    prev, mot, box = None, [], None
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        faces = cas.detectMultiScale(g, 1.15, 5, minSize=(60, 60))
        if len(faces):
            box = max(faces, key=lambda f: f[2] * f[3])
        if box is None:
            mot.append(np.nan); prev = None; continue
        x, y, w, h = box
        roi = cv2.resize(g[y + int(h * 0.62): y + int(h * 0.95), x + int(w * 0.25): x + int(w * 0.75)], (48, 24))
        roi = roi.astype(np.float32)
        mot.append(np.nan if prev is None else float(np.abs(roi - prev).mean()))
        prev = roi
    m = np.array(mot)
    sr = 16000
    v = pcm(vocal, sr, t0, t1)
    hop = int(sr / fps)
    e = env(v, sr, hop)
    n = min(len(m), len(e))
    m, e = m[:n], e[:n]
    ok = ~np.isnan(m)
    if ok.sum() < fps * 2:
        return {"face_frames": int(ok.sum()), "r": None}
    # mouth movement follows loudness changes: compare with |d envelope|
    de = np.abs(np.diff(e, prepend=e[0]))
    res = {}
    for lag in range(-8, 9):
        a = m[max(0, lag): n + min(0, lag)]
        b = de[max(0, -lag): n - max(0, lag)]
        k = ~np.isnan(a)
        if k.sum() > 10:
            res[lag] = float(np.corrcoef(a[k], b[k])[0, 1])
    best = max(res, key=res.get)
    return {"face_frames": int(ok.sum()), "r_at_0": round(res.get(0, float("nan")), 3),
            "best_lag_frames": best, "r_best": round(res[best], 3),
            "note": "positive lag = mouth moves after the voice; r ~0.1 is noise, 0.3+ is a clear relation"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--take", type=int)
    a = ap.parse_args()
    c = json.loads((FILM / "clips" / f"{a.clip}.json").read_text())
    takes = [t for t in c.get("takes") or [] if t.get("status") == "delivered"]
    if a.take:
        takes = [t for t in takes if t["n"] == a.take]
    if not takes:
        print(json.dumps({"ok": False, "error": "no delivered take"}))
        sys.exit(1)
    t = takes[-1]
    take = FILM / t["file"]
    au = (c.get("audios") or [None])[0]
    res = {"ok": True, "clip": a.clip, "take": t["n"]}
    beats_all = np.array(json.loads((FILM / "analysis" / "beats.json").read_text())["beats"])
    if isinstance(au, dict):
        src = ROOT / au["path"]
        t0, t1 = float(au["t0"]), float(au["t1"])
        res["audio"] = audio_match(take, src, t0, t1)
        beats = beats_all[(beats_all >= t0) & (beats_all < t1)] - t0
        review = take.with_suffix(".review.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(take), "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}",
                        "-i", str(FILM / "audio" / "song.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "256k", "-shortest", str(review)], check=True)
        res["review"] = str(review.relative_to(FILM))
        res["lips"] = lips(take, FILM / "audio" / "stems" / "vocals.wav", t0, t1)
    else:
        beats = np.array([])
    m = motion(take)
    res["beat"] = beat_fit(m, beats) if len(beats) else {"motion_mean": round(float(m.mean()), 2)}
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
