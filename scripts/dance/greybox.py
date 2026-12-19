"""Turn the dance recording into a faceless grey-box reference for Seedance: the two dancers as light grey figures on
a plain dark set. No face, costume detail, background dancer or overlay survives; the silhouettes keep every step,
arm line, spin and swing of her long dress.

    python greybox.py <dance dir>          (the skill's venv; masks first: bin/person_masks, built by setup.sh)

<dance dir> holds src/f0000.png ... (24 fps, from the recording) and masks/ from person_masks.swift.
Writes previs/fNNNN.png (1280x720) and previs-check.jpg (source next to reference, every 1.5 s).

Per frame, at half resolution:
- Bodies come from Vision's person mask (accurate). It finds people more completely than the foreground-instance
  masks, which sometimes return only the background line or merge the thumbs-up overlay into a dancer.
- The mask is split into bodies (connected parts after a small erosion; every pixel goes to the nearest part).
  Background dancers stand at the back: shorter in frame, feet higher. Bodies under 30% of the frame height whose feet
  sit above 66% of it are dropped, as is anything tiny.
- Both dancers get the same grey. Colour-coding them by brightness swapped them on the bright floor; her dress shape
  tells the model who is who.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

W, H = 1280, 720                       # the reference's size; Seedance renders the final clip at 1080p
SKY_TOP, SKY_BOT, FLOOR = 62, 48, 30   # plain set: a dark sky gradient and a darker floor
HORIZON = 0.56
FIGURE = 228
EDGE_FADE = 0.07                       # fade figures at the recording's left/right edge, as a share of width
HALF = 0.5


def load(p, flags=cv2.IMREAD_GRAYSCALE, scale=HALF):
    im = cv2.imread(str(p), flags)
    if im is None:
        raise SystemExit(f"cannot read {p}")
    return cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def dancers(person: np.ndarray, occluder: np.ndarray | None = None):
    """Soft mask of the foreground dancers only, and how many bodies were kept/dropped. A body touching the
    occluder (the emoji box, which cuts his legs off) is never taken for a back-line dancer."""
    h, w = person.shape
    hard = (person > 0.5).astype(np.uint8)
    keep = np.zeros_like(hard)
    kept = dropped = 0
    core = cv2.erode(hard, np.ones((5, 5), np.uint8))
    n, lab = cv2.connectedComponents(core)
    if n > 1:
        _, near = cv2.distanceTransformWithLabels((core == 0).astype(np.uint8), cv2.DIST_L2, 5,
                                                  labelType=cv2.DIST_LABEL_PIXEL)
        ys0, xs0 = np.nonzero(core)
        pix_lab = np.zeros(near.max() + 1, np.int32)
        pix_lab[near[ys0, xs0]] = lab[ys0, xs0]
        full = pix_lab[near] * hard
        for k in range(1, n):
            part = full == k
            area = part.sum()
            if area < 0.003 * h * w:
                continue
            ys, _ = np.nonzero(part)
            touches = occluder is not None and bool((cv2.dilate(part.astype(np.uint8), np.ones((9, 9), np.uint8))
                                                     & (occluder > 0)).any())
            if is_back(ys, h) and not touches:
                dropped += 1
                continue
            part, cut = (part, 0) if touches else split_back(part, h)
            dropped += cut
            keep |= part.astype(np.uint8)
            kept += 1
    region = cv2.dilate(keep, np.ones((3, 3), np.uint8)).astype(np.float32)
    return person * region, kept, dropped


def is_back(ys, h):
    """A back-line dancer: feet at 60-64% of the frame height, 36-40% tall. The two dancers' feet sit at 73% or
    lower, even mid-jump."""
    return ys.max() < 0.68 * h and (ys.max() - ys.min()) < 0.45 * h


def split_back(part: np.ndarray, h: int):
    """A back-line dancer touching the man (his arm across her) comes back as one body. Erode harder until it splits;
    drop the pieces that stand like a back-line dancer. → (part, pieces dropped)."""
    hard = part.astype(np.uint8)
    for k in (9, 13, 17, 21):
        core = cv2.erode(hard, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        n, lab, st, _ = cv2.connectedComponentsWithStats(core)
        if n <= 2:
            continue
        back = [i for i in range(1, n) if st[i, 4] > 30 and
                is_back(np.arange(st[i, 1], st[i, 1] + st[i, 3]), h) and st[i, 1] + st[i, 3] < 0.66 * h]
        if not back or len(back) == n - 1:
            continue
        _, near = cv2.distanceTransformWithLabels((core == 0).astype(np.uint8), cv2.DIST_L2, 5,
                                                  labelType=cv2.DIST_LABEL_PIXEL)
        ys0, xs0 = np.nonzero(core)
        pix_lab = np.zeros(near.max() + 1, np.int32)
        pix_lab[near[ys0, xs0]] = lab[ys0, xs0]
        full = pix_lab[near] * hard
        return part & ~np.isin(full, back), len(back)
    return part, 0


def overlay(src: np.ndarray) -> np.ndarray:
    """The thumbs-up emoji the recording app drew bottom right (about 21-29 s): a big saturated yellow blob in that
    corner. Returns a 0/1 mask of its padded box, or zeros."""
    h, w = src.shape[:2]
    hsv = cv2.cvtColor(src, cv2.COLOR_BGR2HSV)
    y = ((hsv[..., 0] >= 12) & (hsv[..., 0] <= 32) & (hsv[..., 1] > 150) & (hsv[..., 2] > 170)).astype(np.uint8)
    y[:int(0.60 * h)] = 0
    y[int(0.88 * h):] = 0
    y[:, :int(0.74 * w)] = 0
    out = np.zeros((h, w), np.float32)
    n, _, st, _ = cv2.connectedComponentsWithStats(y)
    if n > 1:
        i = 1 + int(np.argmax(st[1:, 4]))
        x, yy, bw, bh, a = st[i]
        if a > 0.0028 * h * w:
            p = int(0.02 * w)
            out[max(0, yy - p):yy + bh + p, max(0, x - p):x + bw + p] = 1
    return out


def hold(masks, log, win=10, drop=0.55):
    """Frames whose dancer area falls below 55% of the local median (±10 frames) (a mask that lost a dancer) show the nearest
    good frame instead. → per frame: index of the frame to show, or None."""
    area = np.array([r["area"] for r in log])
    bad = np.zeros(len(area), bool)
    for k in range(len(area)):
        med = np.median(area[max(0, k - win):k + win + 1])
        bad[k] = area[k] < drop * med
    good = np.nonzero(~bad)[0]
    return [None if not bad[k] else int(good[np.argmin(np.abs(good - k))]) for k in range(len(area))]


def set_plate():
    y = np.arange(H, dtype=np.float32)[:, None] / H
    sky = SKY_TOP + (SKY_BOT - SKY_TOP) * np.clip(y / HORIZON, 0, 1)
    return np.where(y < HORIZON, sky, FLOOR) * np.ones((1, W), np.float32)


def place(mask, sh, sw):
    """The recording (portrait) scaled to the reference's height and centred, its side edges faded."""
    nw = int(round(sw * H / sh))
    m = cv2.resize(mask, (nw, H), interpolation=cv2.INTER_LINEAR)
    x = np.arange(nw, dtype=np.float32) / nw
    m = m * np.clip(np.minimum(x, 1 - x) / EDGE_FADE, 0, 1)[None, :]
    canvas = np.zeros((H, W), np.float32)
    x0 = (W - nw) // 2
    canvas[:, x0:x0 + nw] = m
    return canvas


def render(d: Path):
    out = d / "previs"
    out.mkdir(exist_ok=True)
    idx = [json.loads(l) for l in (d / "masks" / "index.jsonl").read_text().splitlines() if l.strip()]
    bg = set_plate()
    log, picks, masks = [], [], []
    for row in idx:
        stem = Path(row["frame"]).stem
        people = load(d / "masks" / f"{stem}-person.png").astype(np.float32) / 255
        for i in row["fg"]:                 # union: each mask misses the man in some frames the other catches
            people = np.maximum(people, load(d / "masks" / f"{stem}-fg{i}.png").astype(np.float32) / 255)
        src = load(d / "src" / row["frame"], cv2.IMREAD_COLOR)
        emoji = overlay(src)
        people = people * (1 - emoji)
        m, kept, dropped = dancers(people, emoji.astype(np.uint8) if emoji.any() else None)
        masks.append(m)
        log.append({"frame": stem, "bodies": kept, "background_dropped": dropped, "emoji": bool(emoji.any()),
                    "area": float((m > 0.5).sum())})
    held = hold(masks, log)
    sh, sw = masks[0].shape
    for k, (row, m) in enumerate(zip(idx, masks)):
        stem = Path(row["frame"]).stem
        if held[k] is not None:
            m = masks[held[k]]
            log[k]["held_from"] = Path(idx[held[k]]["frame"]).stem
        a = cv2.GaussianBlur(place(np.clip((m - 0.35) / 0.3, 0, 1), sh, sw), (0, 0), 1.0)
        img = np.clip(bg * (1 - a) + FIGURE * a, 0, 255).astype(np.uint8)
        cv2.imwrite(str(out / f"{stem}.png"), img)
        if k % 36 == 0:
            picks.append((stem, img))
    (d / "previs-bodies.jsonl").write_text("".join(json.dumps(r) + "\n" for r in log))
    tiles = []
    for stem, img in picks:
        src = cv2.imread(str(d / "src" / f"{stem}.png"))
        a = cv2.resize(src, (int(200 * src.shape[1] / src.shape[0]), 200))
        b = cv2.cvtColor(cv2.resize(img, (356, 200)), cv2.COLOR_GRAY2BGR)
        cv2.putText(b, stem, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 200, 255), 1)
        tiles.append(np.hstack([a, b]))
    while len(tiles) % 3:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(str(d / "previs-check.jpg"), np.vstack([np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]))
    counts = {}
    for r in log:
        counts[r["bodies"]] = counts.get(r["bodies"], 0) + 1
    print(json.dumps({"frames": len(log), "bodies_per_frame": counts, "held": sum("held_from" in r for r in log),
                      "emoji_frames": sum(r["emoji"] for r in log), "sheet": str(d / "previs-check.jpg")}))


if __name__ == "__main__":
    render(Path(sys.argv[-1]))
