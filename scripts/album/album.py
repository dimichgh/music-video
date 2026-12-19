"""The continuous album video: all the track films back to back, one upload with chapters.  (Run with MV_ALBUM=<album>.)

    python album.py endless      films 01..06: re-render the end-card stretch with no card -> <film>/render/flow-album
    python album.py assemble     <album>/album/{frames (symlinks), audio/album.wav, chapters.json}
    python album.py encode       album/out/album.mp4 (+ encode.json)
    python album.py flash        WCAG flash check per track over the album, windows overlapping each junction
    python album.py publish      album/out/youtube/{thumb.jpg, publish.json}
    python album.py all

Each film keeps its opening title card, which works as the chapter card, and its fade out and in, which work as the
gap between tracks. Only the last film keeps its end card. Audio: each film's master, padded or trimmed to exactly
its frame count (2000 samples per frame at 48 kHz), so picture and sound stay locked across the whole album.
Nothing in the films' own folders is changed: the card-free frames go to a new render/flow-album folder.
"""
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

T = Path(__file__).resolve().parent
sys.path.insert(0, str(T))
import flow  # noqa: E402
from flow import kit  # noqa: E402

L = kit.album_root()
A = L / "album"
W = kit.album()
ORDER = list(W["tracks"])
FPS, SR = 24, 48000
CRF = 18


def edl(slug):
    return json.loads((L / slug / "edit/flow.json").read_text())


def frames_n(slug):
    return int(round(edl(slug)["duration"] * FPS))


def card_from(slug):
    """First frame where the end card has any alpha (flow.typeset: a - 0.1 .. end)."""
    e = edl(slug)
    a = e.get("end_window", [e["duration"] - 12, e["duration"] - 1.5])[0]
    return max(0, int(math.floor((a - 0.1) * FPS)))


def title(slug):
    return json.loads((L / slug / "project.json").read_text())["title"]


# ---------------------------------------------------------------------------- endless
def _work(job):
    root, frames, out = job
    cv2.setNumThreads(1)
    r = flow.Flow(root, 1.0)
    r.edl["end_window"] = [1e9, 1e9]                      # no end card; everything else is the same pure function
    done = 0
    for f in frames:
        path = Path(out) / f"f{f:05d}.jpg"
        if path.exists():
            continue
        img = r.frame(f)
        tmp = Path(out) / f".f{f:05d}.{os.getpid()}.jpg"
        cv2.imwrite(str(tmp), cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 93])
        os.replace(tmp, path)
        done += 1
    return done


def endless(workers=16):
    import concurrent.futures as cf
    jobs = []
    for s in ORDER[:-1]:
        out = L / s / "render/flow-album"
        out.mkdir(parents=True, exist_ok=True)
        todo = [f for f in range(card_from(s), frames_n(s)) if not (out / f"f{f:05d}.jpg").exists()]
        size = max(1, math.ceil(len(todo) / 6))
        jobs += [(str(L / s), todo[i:i + size], str(out)) for i in range(0, len(todo), size)]
    with cf.ProcessPoolExecutor(max_workers=workers) as pool:
        done = sum(pool.map(_work, jobs))
    print(f"endless: {done} card-free frames rendered")


# ---------------------------------------------------------------------------- assemble
def assemble():
    fr = A / "frames"
    if fr.exists():
        for x in fr.iterdir():
            x.unlink()
    fr.mkdir(parents=True, exist_ok=True)
    (A / "audio").mkdir(exist_ok=True)
    idx, chapters, inputs, filt = 0, [], [], []
    for k, s in enumerate(ORDER):
        n, cut = frames_n(s), (card_from(s) if s != ORDER[-1] else None)
        chapters.append({"slug": s, "n": W["tracks"][s]["n"], "title": title(s), "start_frame": idx,
                         "start": idx / FPS, "frames": n})
        for f in range(n):
            src = L / s / ("render/flow-album" if cut is not None and f >= cut else "render/flow-v2") / f"f{f:05d}.jpg"
            if not src.exists():
                sys.exit(f"missing {src}")
            os.symlink(src, fr / f"f{idx:06d}.jpg")
            idx += 1
        ns = n * (SR // FPS)
        inputs += ["-i", str(L / s / "audio/song.wav")]
        filt.append(f"[{k}:a]aformat=sample_rates={SR}:channel_layouts=stereo,apad=whole_len={ns},"
                    f"atrim=end_sample={ns},asetpts=N/SR/TB[a{k}]")
    filt.append("".join(f"[a{k}]" for k in range(len(ORDER))) + f"concat=n={len(ORDER)}:v=0:a=1[out]")
    wav = A / "audio/album.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filt), "-map", "[out]",
                    "-c:a", "pcm_s24le", str(wav)], check=True)
    got = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-count_packets", "-show_entries",
                              "stream=duration_ts", "-of", "csv=p=0", str(wav)], capture_output=True,
                             text=True).stdout.strip() or 0)
    (A / "chapters.json").write_text(json.dumps({"frames": idx, "seconds": idx / FPS, "chapters": chapters}, indent=1))
    print(f"assemble: {idx} frames ({idx / FPS / 60:.2f} min), audio {got} samples (want {idx * SR // FPS})")


# ---------------------------------------------------------------------------- encode
def encode():
    from render import TAGS_709, VF_709, verify
    out = A / "out"
    out.mkdir(exist_ok=True)
    mp4 = out / "album.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(A / "frames/f%06d.jpg"),
                    "-i", str(A / "audio/album.wav"), "-map", "0:v", "-map", "1:a", "-vf", VF_709, *TAGS_709,
                    "-c:a", "aac", "-b:a", "256k", "-c:v", "libx264", "-preset", "slow", "-crf", str(CRF),
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)], check=True)
    v = verify(mp4, FPS)
    (out / "encode.json").write_text(json.dumps(v, indent=1))
    print("encode:", v)


# ---------------------------------------------------------------------------- flash
def flash_check():
    import check
    ch = json.loads((A / "chapters.json").read_text())
    mp4, total = A / "out/album.mp4", ch["seconds"]
    res = []
    for c in ch["chapters"]:
        ss = max(0.0, c["start"] - 5)
        t = min(total, c["start"] + c["frames"] / FPS + 5) - ss

        def luma(video, ss=ss, t=t):
            w, h = check.FLASH_SIZE
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ss:.3f}", "-t", f"{t:.3f}", "-i", str(video),
                                  "-vf", f"fps=24,scale={w}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                  "-"], capture_output=True, check=True).stdout
            c_ = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(np.float32) / 255
            lin = np.where(c_ <= 0.04045, c_ / 12.92, ((c_ + 0.055) / 1.055) ** 2.4)
            return lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        check._luma = luma
        r = check.flash(None, mp4)
        r.update(window=[round(ss, 2), round(ss + t, 2)], slug=c["slug"],
                 fails_at=[(round(ss + a, 2), n) for a, n in r["fails_at"]])
        r.pop("transition_times", None)
        res.append(r)
        print(f"flash {c['slug']:24} {r['frames']:5} frames  worst {r['worst_flashes_per_s']}/s  ok={r['ok']}")
    ok = all(r["ok"] for r in res)
    (A / "out/album-flash.json").write_text(json.dumps({"ok": ok, "windows": res}, indent=1))
    print("flash ok:", ok)


# ---------------------------------------------------------------------------- publish
def ts(sec):
    s = int(sec)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def thumb():
    from PIL import Image, ImageDraw, ImageFilter
    import publish_prep as pp
    tiles = [Image.open(pp.hero(s)).convert("RGB").resize((427, 240), Image.LANCZOS) for s in ORDER]
    im = Image.new("RGB", (1280, 720))
    for k, t in enumerate(tiles):
        im.paste(t, ((k % 3) * 427 - (1 if k % 3 == 2 else 0), (k // 3) * 240))
    a = np.asarray(im).astype(np.float32) / 255
    y = np.mgrid[0:720, 0:1280][0].astype(np.float32)
    band = np.clip(1 - np.abs(y - 360) / 230, 0, 1)[..., None] ** 1.3
    a = a * (1 - 0.62 * band)
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    mask = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(mask)

    def spaced(text, f, cy, track):
        ws = [d.textlength(ch, font=f) for ch in text]
        x = (1280 - sum(ws) - track * (len(text) - 1)) / 2
        for ch, w in zip(text, ws):
            d.text((x, cy), ch, font=f, fill=255)
            x += w + track
    spaced("THE FULL ALBUM", flow.font(flow.FONT_REG, 28), 232, 16)
    spaced(W["album"].upper(), flow.font(flow.FONT_TITLE, 150), 262, 30)
    spaced(W["artist"].upper(), flow.font(flow.FONT_LIGHT, 32), 452, 22)
    glow = mask.filter(ImageFilter.GaussianBlur(10))
    im = Image.composite(Image.new("RGB", im.size, (0, 0, 0)), im, glow.point(lambda v: int(v * 0.6)))
    im = Image.composite(Image.new("RGB", im.size, (255, 248, 236)), im, mask)
    out = A / "out/youtube"
    out.mkdir(parents=True, exist_ok=True)
    im.save(out / "thumb.jpg", quality=90)
    return out / "thumb.jpg"


def sidecar():
    import publish_prep as pp
    ch = json.loads((A / "chapters.json").read_text())["chapters"]
    models = set()
    for s in ORDER:
        for x in edl(s)["shots"]:
            if x.get("kind") == "clip":
                models.add(pp.MODEL_NAMES.get(x["clip_meta"].get("model"), x["clip_meta"].get("model")))
    chapters = "\n".join(f"{ts(c['start'])} {c['n']} {c['title']}" for c in ch)
    videos = "\n".join(f"{c['n']} {c['title']}: {kit.uploads(L / c['slug'])[0]}"
                       for c in ch if kit.uploads(L / c['slug']))
    v = dict(album_lower=W["album"].lower())
    desc = "\n\n".join([
        kit.text("album_intro", **v),
        "Chapters\n" + chapters,
        pp.LOOK,
        kit.text("credits", **v),
        "Each track's own video:\n" + videos if videos else "",
        "How it was made: the images are stills from GPT Image 2.5 (OpenAI). A few shots are short AI video clips "
        f"animated from those stills with {' and '.join(sorted(models))}, slowed down in the edit. The motion is "
        "designed in code and cut to each track's measured beat grid and phrasing. Edited with Claude Code and "
        "songfilm.",
        kit.text("album_hashtags", **v),
    ])
    meta = {"title": kit.text("album_title", **v),
            "description": "\n\n".join(p for p in desc.split("\n\n") if p),
            "tags": kit.text("album_tags", **v),
            "categoryId": "10", "defaultLanguage": "en", "privacyStatus": "private", "containsSyntheticMedia": True,
            "madeForKids": False, "publishAt": None, "thumbnail": "thumb.jpg", "playlist": None}
    (A / "out/youtube/publish.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    print(f"publish: {len(meta['title'])} char title, {len(meta['description'])} char description, "
          f"{len(ch)} chapters")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    steps = {"endless": endless, "assemble": assemble, "encode": encode, "flash": flash_check,
             "publish": lambda: (thumb(), sidecar())}
    for name in (list(steps) if what == "all" else [what]):
        steps[name]()
