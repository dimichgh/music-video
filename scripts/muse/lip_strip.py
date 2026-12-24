#!/usr/bin/env python3
"""Mouth strip for one sung take: every second frame of the largest face's lower half, with the word being sung.

    lip_strip.py CLIP[/take-N] OUT.jpg [FROM TO]        FROM, TO in clip seconds

An aid for finding the bad word, not a verdict: whether the lips are in sync is the director's call at full speed.
Needs film/analysis/words-aligned.json (align_song.py) and tools/bin/faces.
"""
import json, shutil, sys
from pathlib import Path
import cv2, numpy as np

if len(sys.argv) < 3 or sys.argv[1] in ("-h", "--help"):
    sys.exit(__doc__)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import critic
FILM, FPS, COLS = critic.FILM, 24, 12
clip, _, take = sys.argv[1].partition("/")
t0 = json.loads((FILM / f"clips/{clip}.json").read_text())["audios"][0]["t0"]
words = json.loads((FILM / "analysis/words-aligned.json").read_text())["words"]
work = FILM / f"render/lip-strip-{clip}"
ps = critic.frames(FILM / f"clips/{clip}/{take or 'take-1'}.mp4", work, FPS)
fr = critic.faces(work)
a, b = (float(sys.argv[3]), float(sys.argv[4])) if len(sys.argv) > 4 else (0, len(ps) / FPS)
last, tiles = None, []
for i, p in enumerate(ps):
    fs = fr.get(p.stem, fr.get(p.name, {"faces": []}))["faces"]
    if fs:
        last = max(fs, key=lambda f: f["box"][2])["box"]
    if i % 2 or not a <= i / FPS < b:
        continue
    im = cv2.imread(str(p))
    H, W = im.shape[:2]
    x, y, w, h = last or (0, 0, W, H)
    q = im[int(max(0, y + .25 * h)):int(min(H, y + 1.1 * h)), int(max(0, x - .05 * w)):int(min(W, x + 1.05 * w))]
    q = cv2.copyMakeBorder(cv2.resize(q if q.size else im, (200, 170)), 0, 30, 0, 0, cv2.BORDER_CONSTANT)
    word = next((v["w"] for v in words if v["t0"] <= t0 + i / FPS < v["t1"]), "-")
    cv2.putText(q, f"{i / FPS:.2f} {word}", (4, 192), 0, .55, (0, 255, 255) if word != "-" else (150, 150, 150), 1)
    if not fs:
        cv2.putText(q, "no face", (4, 20), 0, .5, (0, 0, 255), 1)
    tiles.append(q)
while len(tiles) % COLS:
    tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(sys.argv[2], np.vstack([np.hstack(tiles[k:k + COLS]) for k in range(0, len(tiles), COLS)]))
shutil.rmtree(work)
print(sys.argv[2], len(ps), "frames")
