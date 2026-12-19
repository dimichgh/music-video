"""Measure a spliced dance against the song: do the steps land on the beat, and does the camera jump at a join?

    python beat_check.py <project> --edit flow-v3b.json --shots d01,d02 [--rows 0.62,0.95] [--window 5]

Steps: for each output frame of a clip shot, the clip frame it shows (speed, clip_t0 and skip applied, exactly as
flow.py picks it); motion energy = mean absolute difference between consecutive shown frames inside a band of rows
(default the bottom third: the feet); onsets = the rises in that energy. Each onset's phase within its beat interval
(analysis/beats.json) is averaged as a weighted circular mean per window:
  lock   0..1, how consistently the steps fall at one phase (below ~0.15: too weak to call)
  ms     where they fall, in milliseconds after the beat (near 0, or near a full beat, is on the beat)
Life 01: the first half read 5 ms (lock 0.22) and 498 ms (lock 0.30) with a weak middle window; the second half read
~180 ms late in every window, and `--skip c-dance-b:4:2.0` brought it to 14-25 ms.

Join: the camera zoom on the frames either side of every join between the shots (a jump over ~1% shows as a snap).
"""
import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "album"))
FPS = 24


def shown_frames(s, n_clip):
    out = []
    for f in range(math.ceil(s["t0"] * FPS), math.ceil(s["t1"] * FPS)):
        t = f / FPS
        ct = s.get("clip_t0", 0.0) + max(0.0, t - s["t0"]) * s.get("speed", 0.5)
        if s.get("skip"):
            sk = s["skip"]
            ct += min(sk["frames"], int(max(0.0, t - s["t0"]) / (sk["over"] / sk["frames"]))) / FPS
        out.append((t, min(int(math.floor(ct * FPS + 1e-6)), n_clip - 1)))
    return out


def phase(proj: Path, s, beats, rows, window):
    frames = sorted((proj / s["clip"] / "frames").glob("f*.jpg"))
    seq = shown_frames(s, len(frames))
    cache = {}

    def img(i):
        if i not in cache:
            im = cv2.imread(str(frames[i]), cv2.IMREAD_GRAYSCALE)
            im = cv2.resize(im, (240, 136)).astype(np.float32)
            cache[i] = im[int(136 * rows[0]):int(136 * rows[1])]
        return cache[i]
    e = np.array([np.abs(img(b) - img(a)).mean() for (_, a), (_, b) in zip(seq, seq[1:])])
    t = np.array([tt for tt, _ in seq[1:]])
    on = np.maximum(0, np.diff(e, prepend=e[0]))
    period = float(np.median(np.diff(beats)))
    res = []
    w0 = s["t0"]
    while w0 < s["t1"] - 1e-6:
        m = (t >= w0) & (t < w0 + window)
        ph = []
        for ti, w in zip(t[m], on[m]):
            k = int(np.searchsorted(beats, ti)) - 1
            if 0 <= k < len(beats) - 1:
                ph.append(((ti - beats[k]) / (beats[k + 1] - beats[k]), w))
        if ph and sum(w for _, w in ph) > 0:
            ph = np.array(ph)
            z = np.sum(ph[:, 1] * np.exp(2j * np.pi * ph[:, 0])) / ph[:, 1].sum()
            res.append({"from": round(w0, 2), "lock": round(float(abs(z)), 3),
                        "ms": int(round((np.angle(z) / (2 * np.pi)) % 1 * period * 1000))})
        w0 += window
    return res


def joins(proj: Path, edit: str, ids):
    import os
    os.environ["FLOW_EDL"] = edit
    import flow
    r = flow.Flow(str(proj), 0.25)
    out = []
    for a, b in zip(ids, ids[1:]):
        sb = next(s for s in r.shots if s["id"] == b)
        f = math.ceil(sb["t0"] * FPS)
        zs = []
        for k in range(f - 2, f + 2):
            s = r.shots[r.shot_index(k / FPS)]
            if s.get("kind") == "clip":                      # flow.clip_frame moves a clip at 60% of its amp
                s = {**s, "amp": s.get("amp", 1.0) * 0.6}
            zs.append((k, s["id"], round(r.camera(s, k / FPS)["z"], 4)))
        jump = abs(zs[2][2] - zs[1][2]) / zs[1][2]
        out.append({"join": f"{a}->{b}", "frames": zs, "jump_pct": round(100 * jump, 2)})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--edit", required=True)
    ap.add_argument("--shots", required=True)
    ap.add_argument("--rows", default="0.62,0.95")
    ap.add_argument("--window", type=float, default=5.0)
    a = ap.parse_args()
    beats = np.array(json.loads((a.project / "analysis/beats.json").read_text())["beats"])
    shots = {s["id"]: s for s in json.loads((a.project / "edit" / a.edit).read_text())["shots"]}
    ids = a.shots.split(",")
    rows = [float(x) for x in a.rows.split(",")]
    report = {"steps": {i: phase(a.project, shots[i], beats, rows, a.window) for i in ids},
              "joins": joins(a.project, a.edit, ids) if len(ids) > 1 else []}
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
