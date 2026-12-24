#!/usr/bin/env python3
"""Numbered takes of one sung line, one after another, each with the song: the director picks by eye and ear.

    lip_choice.py OUT.mp4 SONG_T0 SONG_T1 CLIP[/take-N] ...

Each clip's own song time comes from audios[0].t0 in film/clips/<clip>.json. Takes that come back at 30 fps are read at 24.
"""
import json, subprocess, sys
from pathlib import Path
import cv2, numpy as np

if len(sys.argv) < 5 or sys.argv[1] in ("-h", "--help"):
    sys.exit(__doc__)
FILM, FPS = Path(__file__).resolve().parents[1] / "film", 24
out, a, b = Path(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
work = FILM / "render/choice"
work.mkdir(parents=True, exist_ok=True)
parts, size = [], None
for n, item in enumerate(sys.argv[4:], 1):
    clip, _, take = item.partition("/")
    take = take or "take-1"
    t0 = json.loads((FILM / f"clips/{clip}.json").read_text())["audios"][0]["t0"]
    src = FILM / f"clips/{clip}/{take}.mp4"
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(src)],
                       capture_output=True, text=True, check=True).stdout.strip().rstrip("x")
    w, h = map(int, p.split("x"))
    size = size or (w, h)
    if size != (w, h):
        sys.exit(f"{item} is {w}x{h}, the first take is {size[0]}x{size[1]}")
    f0 = round((a - t0) * FPS)
    if f0 < 0:
        sys.exit(f"{item} starts at song {t0}, after {a}")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vf", f"fps={FPS}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)[f0:f0 + round((b - a) * FPS)].copy()
    k = min(w, h) / 720
    card = np.zeros((h, w, 3), np.uint8)
    cv2.putText(card, str(n), (int(w / 2 - 90 * k), int(h / 2 + 90 * k)), cv2.FONT_HERSHEY_SIMPLEX, 9 * k, (255, 255, 255), int(18 * k), cv2.LINE_AA)
    for f in fr:
        for col, th in (((0, 0, 0), 14), ((255, 255, 255), 5)):
            cv2.putText(f, str(n), (int(40 * k), int(110 * k)), cv2.FONT_HERSHEY_SIMPLEX, 3 * k, col, int(th * k), cv2.LINE_AA)
    part = work / f"{out.stem}-{n}.mov"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
                    "-ss", f"{t0 + f0 / FPS:.4f}", "-t", f"{len(fr) / FPS:.4f}", "-i", str(FILM / "audio/song.wav"),
                    "-filter_complex", "[1:a]aresample=48000,adelay=750:all=1[s]", "-map", "0:v", "-map", "[s]", "-c:v", "libx264", "-crf", "15",
                    "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", str(part)], input=card.tobytes() * 18 + fr.tobytes(), check=True)
    parts.append(part)
    print(n, clip, take, "from frame", f0, len(fr), "frames")
inp = [v for p in parts for v in ("-i", str(p))]
graph = "".join(f"[{k}:v][{k}:a]" for k in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=1[v][a]"
subprocess.run(["ffmpeg", "-v", "error", "-y", *inp, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "16",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(out)], check=True)
