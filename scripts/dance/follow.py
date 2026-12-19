"""Crop track for a dance Short: follow the lead dancer by her costume colour (Life 01: the woman in the crimson dress;
the user said her dance matters most). Change red_x() for another costume colour. The saliency track in shorts.py followed his white shirt against the glow and lost her for long stretches.

    track(frames dir, edit, t0, t1) -> crop centre (pixels in 1920) per output frame

Per frame: the crimson pixels (hue within ~12 degrees of red, saturated, not black) at 480x270; their x centroid. Frames
where she is not found for up to 0.5 s keep her last position; longer (she has left, his solo at the end) follow the
saliency centre like the other Shorts. The path is smoothed forward and backward (no lag, ~0.4 s), and
the crop is kept inside the frame.
"""
from pathlib import Path

import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "album"))
from shorts import saliency_x  # noqa: E402

FPS, CW = 24, 608
TAU = 0.4
HOLD = 12                                         # frames: a gap up to 0.5 s is her behind him, not her leaving


def red_x(img: np.ndarray):
    small = cv2.resize(img, (480, 270), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0].astype(int), hsv[..., 1], hsv[..., 2]
    m = ((h <= 6) | (h >= 172)) & (s > 110) & (v > 45)
    if m.sum() < 60:
        return None
    xs = np.nonzero(m)[1]
    return float(np.median(xs)) / 480


def track(frames: Path, e: dict, t0: float, t1: float) -> np.ndarray:
    n = int(round((t1 - t0) * FPS))
    f0 = int(round(t0 * FPS))
    imgs = [cv2.imread(str(frames / f"f{f0 + i:05d}.jpg")) for i in range(n)]
    raw = [red_x(im) for im in imgs]
    xs = np.array([x if x is not None else np.nan for x in raw])
    i = 0
    while i < n:                                  # gaps: short ones hold her place, long ones follow the action
        if not np.isnan(xs[i]):
            i += 1
            continue
        j = i
        while j < n and np.isnan(xs[j]):
            j += 1
        if j - i <= HOLD and i > 0:
            xs[i:j] = xs[i - 1]
        else:
            xs[i:j] = [saliency_x(imgs[k]) for k in range(i, j)]
        i = j
    a = 1 - np.exp(-1 / (FPS * TAU))
    fw = xs.copy()
    for i in range(1, n):
        fw[i] = fw[i - 1] + a * (xs[i] - fw[i - 1])
    bw = fw.copy()
    for i in range(n - 2, -1, -1):
        bw[i] = bw[i + 1] + a * (fw[i] - bw[i + 1])
    return np.clip(bw * 1920, CW / 2, 1920 - CW / 2)
