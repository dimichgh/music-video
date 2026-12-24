#!/usr/bin/env python3
"""The critic's measurements for one take (or a still): what a person checks by eye, measured first.

    critic.py --clip c-bus [--take N]          a delivered take
    critic.py --image path.png                 a first-frame still (faces and lens check only)

Writes clips/<id>/take-N.critic/ (or <image>.critic/):
  sheet.jpg     contact sheet, 4 fps, time-stamped
  faces.jpg     full-resolution face crops, the two largest faces each 0.5 s, with yaw / pitch / gaze
  report.json   the numbers below
Numbers:
  lens          per face track: seconds facing the lens (|yaw| < 12 deg, |pitch| < 15 deg, |gaze_x| < 0.08) and the share
  lips          (takes with a song window) mouth opening of the largest face against the vocal stem's loudness:
                r at lag 0 and the best lag in frames (+ = mouth late); r < 0.15 reads as no sync
  beat          (takes with a song window) motion in the feet band (rows 62-95 %), onset phase against the beat grid:
                lock 0..1 (below ~0.15 too weak to call) and the mean phase in ms after the beat
  people        persons counted in each frame (Apple Vision on overlapping tiles, so small far ones count); with "people": N
                in the clip's json, the seconds where more than N are seen: an unwanted bystander, checked by eye after
  motion        mean frame-difference per second (a fast/slow check against what the prompt asked)
The judgement itself (posing, explicit acting, breath plumes, empty background, colour-grouped crowd, identity) is
made by reading sheet.jpg and faces.jpg against notes/direction.md, the critic section.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
FILM = ROOT / "film"
FACES = ROOT / "tools" / "bin" / "faces"
PEOPLE = ROOT / "tools" / "bin" / "people"      # built from tools/people.swift
LENS = dict(yaw=12, pitch=15, gaze=0.08)


def frames(src: Path, out: Path, fps: float) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("f*.png"):
        f.unlink()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", f"fps={fps}", str(out / "f%04d.png")],
                   check=True)
    return sorted(out.glob("f*.png"))


def faces(dirp: Path) -> dict:
    r = subprocess.run([str(FACES), str(dirp)], capture_output=True, text=True)
    return {d["frame"]: d for d in (json.loads(l) for l in r.stdout.splitlines() if l.strip())}


def people(dirp: Path, expected: int | None, fps: float) -> dict:
    r = subprocess.run([str(PEOPLE), str(dirp)], capture_output=True, text=True, check=True)
    n = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
    counts = [len(x["people"]) for x in n]
    rep = {"min": min(counts, default=0), "max": max(counts, default=0), "expected": expected}
    if expected is not None:
        rep["extra_at_s"] = [round(i / fps, 2) for i, c in enumerate(counts) if c > expected]
        ex = next((x for x in n if len(x["people"]) > expected), None)
        if ex:  # the boxes of the first such frame, smallest first
            rep["boxes"] = sorted(([round(v) for v in b[:4]] for b in ex["people"]), key=lambda b: b[2] * b[3])
    return rep


def lens_facing(f: dict) -> bool:
    return (abs(f.get("yaw", 99)) < LENS["yaw"] and abs(f.get("pitch", 99)) < LENS["pitch"]
            and abs(f.get("gaze_x", 9)) < LENS["gaze"])


def tracks(fr: dict, fps: float) -> list[dict]:
    """Greedy tracks by box centre; returns per track seconds seen and seconds lens-facing."""
    trs: list[dict] = []
    for k in sorted(fr):
        for f in fr[k]["faces"]:
            x, y, w, h = f["box"]
            c = (x + w / 2, y + h / 2)
            best = None
            for t in trs:
                if t["last"] == k:
                    continue
                d = ((t["c"][0] - c[0]) ** 2 + (t["c"][1] - c[1]) ** 2) ** 0.5
                if d < max(w, t["w"]) * 1.5 and (best is None or d < best[0]):
                    best = (d, t)
            if best:
                t = best[1]
            else:
                t = {"id": len(trs) + 1, "seen": 0, "lens": 0, "first": k, "w": w}
                trs.append(t)
            t.update(c=c, w=w, last=k)
            t["seen"] += 1
            t["lens"] += lens_facing(f)
    return [{"track": t["id"], "from": t["first"], "seen_s": round(t["seen"] / fps, 2),
             "lens_s": round(t["lens"] / fps, 2), "lens_share": round(t["lens"] / max(1, t["seen"]), 2),
             "face_px": t["w"]} for t in trs if t["seen"] / fps >= 0.75]


def sheet(paths: list[Path], fps: float, out: Path, cols: int = 8, width: int = 320) -> None:
    ims = [Image.open(p).convert("RGB") for p in paths]
    h = int(ims[0].height * width / ims[0].width)
    rows = (len(ims) + cols - 1) // cols
    s = Image.new("RGB", (cols * width, rows * (h + 16)), "black")
    d = ImageDraw.Draw(s)
    for i, im in enumerate(ims):
        x, y = (i % cols) * width, (i // cols) * (h + 16)
        s.paste(im.resize((width, h)), (x, y + 16))
        d.text((x + 3, y + 2), f"{i / fps:.2f}s", fill="yellow")
    s.save(out, quality=86)


def face_sheet(paths: list[Path], fr: dict, fps: float, out: Path, step: float = 0.5) -> None:
    tiles = []
    every = max(1, int(round(step * fps)))
    for i, p in enumerate(paths):
        if i % every:
            continue
        info = fr.get(p.stem, {"faces": []})
        fs = sorted(info["faces"], key=lambda f: -f["box"][2])[:2]
        im = Image.open(p).convert("RGB")
        for f in fs:
            x, y, w, h = f["box"]
            pad = int(w * 0.35)
            crop = im.crop((max(0, x - pad), max(0, y - pad), min(im.width, x + w + pad), min(im.height, y + h + pad)))
            tag = (f"{i / fps:.1f}s y{f.get('yaw', '?')} p{f.get('pitch', '?')} g{f.get('gaze_x', '?')}"
                   + (" LENS" if lens_facing(f) else ""))
            tiles.append((crop.resize((200, 200)), tag))
    if not tiles:
        return
    cols = 8
    rows = (len(tiles) + cols - 1) // cols
    s = Image.new("RGB", (cols * 200, rows * 216), "black")
    d = ImageDraw.Draw(s)
    for k, (t, tag) in enumerate(tiles):
        x, y = (k % cols) * 200, (k // cols) * 216
        s.paste(t, (x, y + 16))
        d.text((x + 2, y + 2), tag, fill="red" if "LENS" in tag else "yellow")
    s.save(out, quality=88)


def pcm(path: Path, sr: int, t0: float | None = None, t1: float | None = None) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error"] + (["-ss", f"{t0:.3f}", "-to", f"{t1:.3f}"] if t0 is not None else [])
    cmd += ["-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, dtype=np.float32)


def lips(take: Path, t0: float, t1: float, work: Path) -> dict:
    fps = 24
    ps = frames(take, work / "f24", fps)
    fr = faces(work / "f24")
    m = []
    for p in ps:
        fs = fr.get(p.stem, {"faces": []})["faces"]
        m.append(max(fs, key=lambda f: f["box"][2]).get("mouth", np.nan) if fs else np.nan)
    m = np.array(m, dtype=float)
    sr = 16000
    v = pcm(FILM / "audio" / "stems" / "vocals.wav", sr, t0, t1)
    hop = sr // fps
    n = min(len(m), len(v) // hop)
    e = np.sqrt((v[: n * hop].reshape(n, hop) ** 2).mean(1))
    m = m[:n]
    ok = ~np.isnan(m)
    if ok.sum() < fps:
        return {"face_frames": int(ok.sum()), "r": None}
    res = {}
    for lag in range(-6, 7):
        a = m[max(0, lag): n + min(0, lag)]
        b = e[max(0, -lag): n - max(0, lag)]
        k = ~np.isnan(a)
        if k.sum() > fps:
            res[lag] = float(np.corrcoef(a[k], b[k])[0, 1])
    best = max(res, key=res.get)
    for f in (work / "f24").glob("f*.png"):
        f.unlink()
    return {"face_frames": int(ok.sum()), "r_lag0": round(res.get(0, float("nan")), 3), "best_lag_frames": best,
            "r_best": round(res[best], 3)}


def beat(take: Path, t0: float, t1: float) -> dict:
    fps = 24
    w, h = 160, 90
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(take), "-vf", f"scale={w}:{h},format=gray", "-f",
                          "rawvideo", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, dtype=np.uint8).reshape(-1, h, w).astype(np.float32)
    band = fr[:, int(h * 0.62): int(h * 0.95)]
    m = np.concatenate([[0], np.abs(np.diff(band, axis=0)).mean((1, 2))])
    d = np.maximum(0, np.diff(m, prepend=m[0]))
    beats = np.array(json.loads((FILM / "analysis" / "beats.json").read_text())["beats"])
    beats = beats[(beats >= t0 - 1) & (beats < t1 + 1)] - t0
    t = np.arange(len(d)) / fps
    peaks = [i for i in range(1, len(d) - 1) if d[i] >= d[i - 1] and d[i] > d[i + 1] and d[i] > np.percentile(d, 70)]
    zs, ws = [], []
    for i in peaks:
        k = np.searchsorted(beats, t[i]) - 1
        if 0 <= k < len(beats) - 1:
            ph = (t[i] - beats[k]) / (beats[k + 1] - beats[k])
            zs.append(np.exp(2j * np.pi * ph)); ws.append(d[i])
    if not zs:
        return {"onsets": 0}
    z = (np.array(ws) * np.array(zs)).sum() / sum(ws)
    period = float(np.median(np.diff(beats)))
    ph = (np.angle(z) / (2 * np.pi)) % 1
    return {"onsets": len(zs), "lock": round(float(abs(z)), 3),
            "ms_after_beat": round(float((ph if ph <= 0.5 else ph - 1) * period * 1000))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip"); ap.add_argument("--take", type=int); ap.add_argument("--image")
    a = ap.parse_args()
    fps = 4.0
    if a.image:
        img = Path(a.image).resolve()
        work = img.with_suffix(".critic"); work.mkdir(exist_ok=True)
        (work / "f0001.png").write_bytes(img.read_bytes()) if img.suffix == ".png" else \
            Image.open(img).convert("RGB").save(work / "f0001.png")
        fr = faces(work)
        fs = fr.get("f0001", {"faces": []})["faces"]
        rep = {"image": str(img), "faces": [{**f, "lens": lens_facing(f)} for f in fs]}
        face_sheet([work / "f0001.png"], fr, 1, work / "faces.jpg")
        (work / "report.json").write_text(json.dumps(rep, indent=1))
        print(json.dumps({"ok": True, "lens_faces": sum(f["lens"] for f in rep["faces"]), "faces": len(fs),
                          "dir": str(work)}))
        return
    c = json.loads((FILM / "clips" / f"{a.clip}.json").read_text())
    tk = [t for t in c.get("takes") or [] if t.get("status") == "delivered" and (not a.take or t["n"] == a.take)]
    if not tk:
        print(json.dumps({"ok": False, "error": "no delivered take"})); sys.exit(1)
    t = tk[-1]
    take = FILM / t["file"]
    work = take.with_suffix(".critic")
    ps = frames(take, work / "f4", fps)
    fr = faces(work / "f4")
    sheet(ps, fps, work / "sheet.jpg")
    face_sheet(ps, fr, fps, work / "faces.jpg")
    m = []
    for i in range(1, len(ps)):
        a1 = np.asarray(Image.open(ps[i - 1]).convert("L").resize((160, 90)), dtype=np.float32)
        a2 = np.asarray(Image.open(ps[i]).convert("L").resize((160, 90)), dtype=np.float32)
        m.append(float(np.abs(a2 - a1).mean()))
    rep = {"clip": a.clip, "take": t["n"], "lens": tracks(fr, fps), "people": people(work / "f4", c.get("people"), fps),
           "motion_per_s": [round(x, 1) for x in m[:: int(fps)]]}
    au = (c.get("audios") or [None])[0]
    if isinstance(au, dict):
        rep["lips"] = lips(take, float(au["t0"]), float(au["t1"]), work)
        rep["beat"] = beat(take, float(au["t0"]), float(au["t1"]))
    for f in (work / "f4").glob("f*.png"):
        f.unlink()
    (work / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps({"ok": True, **{k: rep[k] for k in rep if k not in ("motion_per_s",)},
                      "dir": str(work.relative_to(FILM))}, indent=1))


if __name__ == "__main__":
    main()
