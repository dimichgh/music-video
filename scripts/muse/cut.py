#!/usr/bin/env python3
"""The film's cut from one edit list: film/edit/timeline.json (what plays) + film/board/shots.json (when).

  python3 tools/cut.py status                       what is approved, drafted, missing, in seconds of the song
  python3 tools/cut.py render --out film/out/v0.mp4 [--from 42.5 --to 60.3] [--labels] [--grade NAME] [--width 1280]

Frame-exact: every shot runs from round(t0*24) to round(t1*24), so nothing drifts from the song. A shot without
footage becomes a card with its board text, or board/sketches/<shot>.png when there is one. Grades (GRADES below) are
proposals: none is applied unless named.
"""
import argparse, json, subprocess, sys, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FILM = ROOT / "film"
FPS = 24
FONT = "/System/Library/Fonts/Helvetica.ttc"
# an example, per "world" named in timeline.json, ffmpeg filters. "worlds": the locked world cold and a little drained, everything else untouched
VERSION = None  # set by --version
GRADES = {
    "none": {},
    "worlds": {"locked": "colortemperature=temperature=11500:mix=0.85:pl=1,eq=saturation=0.80:contrast=1.05"},
}


def shots():
    d = json.load(open(FILM / "board/shots.json"))
    return d if isinstance(d, list) else d["shots"]


def segments():
    """[(shot id, first frame, last frame + 1, entry)]. An entry with _covers and cuts replaces several board shots with its own list of cuts."""
    tl = json.load(open(FILM / "edit/timeline.json"))
    if VERSION:  # one film, two versions: _versions.<name> replaces the entries of the same name
        tl.update(tl["_versions"][VERSION])
    group = {s: (k, v) for k, v in tl.items() if isinstance(v, dict) for s in v.get("_covers", [])}
    out, done = [], set()
    for s in shots():
        a, b = round(s["t0"] * FPS), round(s["t1"] * FPS)
        if s["id"] in group:
            k, v = group[s["id"]]
            if k in done:
                continue
            done.add(k)
            last = [x for x in shots() if x["id"] in v["_covers"]][-1]
            end, f = round(last["t1"] * FPS), a
            for i, c in enumerate(v["cuts"]):
                n = end - f if i == len(v["cuts"]) - 1 else c["frames"]
                out.append({"id": f"{k}.{i + 1}", "a": f, "b": f + n, "board": s,
                            "e": {"kind": "clip", "world": v["world"], "ok": v.get("ok"), "src": c["src"], "in": c["from"] / FPS}})
                f += n
            continue
        out.append({"id": s["id"], "a": a, "b": b, "board": s, "e": tl.get(s["id"], {"kind": "none", "world": "locked" if "locked" in s.get("set", "") else "real"})})
    for p, q in zip(out, out[1:]):
        assert p["b"] == q["a"], (p["id"], q["id"])
    return out


def seconds(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return float(r.stdout)


def start(seg):
    e = seg["e"]
    return seg["a"] / FPS - e["song"] if "song" in e else e.get("in", 0)


def check(seg):
    """Problems with one segment, before anything is rendered."""
    e = seg["e"]
    if e["kind"] == "none":
        return None
    p = FILM / e["src"]
    if not p.exists():
        return f"{seg['id']}: missing {e['src']}"
    if e["kind"] in ("clip", "draft"):
        t = start(seg)
        if t < -1 / FPS and e["kind"] == "clip":
            return f"{seg['id']}: starts {-t:.2f} s before {p.name}"
        over = t + (seg["b"] - seg["a"]) / FPS - seconds(p)
        if over > 1.5 / FPS:
            return f"{seg['id']}: runs {over:.2f} s past the end of {p.name}"


def text_png(path, w, h, seg, card):
    im = Image.new("RGBA", (w, h), (24, 27, 34, 255) if card else (0, 0, 0, 0))
    d, k = ImageDraw.Draw(im), w / 1280
    f = lambda s: ImageFont.truetype(FONT, int(s * k))
    e, b = seg["e"], seg["board"]
    state = "approved" if e.get("ok") else {"none": "not made", "still": "still", "freeze": "still", "draft": "draft", "clip": "not approved"}[e["kind"]]
    tag = f"{seg['id']}   {int(seg['a'] / FPS // 60)}:{seg['a'] / FPS % 60:05.2f}   {e['world']}   {state}"
    if card:
        d.text((80 * k, 150 * k), b.get("framing", ""), font=f(30), fill=(130, 160, 190))
        d.multiline_text((80 * k, 200 * k), "\n".join(textwrap.wrap(b.get("action", ""), 62)[:9]), font=f(34), fill=(232, 236, 242), spacing=12 * k)
    d.rectangle((0, h - 40 * k, d.textlength(tag, font=f(20)) + 32 * k, h), fill=(0, 0, 0, 190))
    d.text((16 * k, h - 31 * k), tag, font=f(20), fill=(255, 255, 255))
    im.save(path)


def render(a):
    segs = segments()
    lo, hi = round(a.start * FPS), round((a.end or segs[-1]["b"] / FPS) * FPS)
    segs = [dict(s, a=max(s["a"], lo), b=min(s["b"], hi), cut=max(0, lo - s["a"])) for s in segs if s["b"] > lo and s["a"] < hi]
    bad = [x for x in map(check, segs) if x]
    if bad:
        sys.exit("\n".join(bad))
    w, h = a.width, a.width * 9 // 16
    tmp = FILM / "render/cut"
    tmp.mkdir(parents=True, exist_ok=True)
    grade = GRADES[a.grade]
    inputs, chain, n_in = [], [], 0
    for i, s in enumerate(segs):
        e, n = s["e"], s["b"] - s["a"]
        sketch = FILM / f"board/sketches/{s['id']}.png"
        kind, src = e["kind"], None
        if kind == "none":
            if sketch.exists():
                src, kind = sketch, "still"
            else:
                src, kind = tmp / f"card-{s['id']}.png", "card"
                text_png(src, w, h, s, True)
        else:
            src = FILM / e["src"]
        fit = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}"
        if kind in ("clip", "draft"):
            t = (s["cut"] / FPS + e.get("in", 0)) if "song" not in e else start(s)
            inputs += ["-ss", f"{max(0, t):.4f}", "-t", f"{n / FPS + 0.5:.4f}", "-i", str(src)]
            lead = round(max(0, -t) * FPS)  # a draft that starts later than its shot holds its first frame
            f = f"[{n_in}:v]fps={FPS},{fit},tpad=start={lead}:start_mode=clone:stop_mode=clone:stop_duration=1"
        else:
            if kind == "freeze":
                png = tmp / f"freeze-{s['id']}.png"
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(e["in"]), "-i", str(src), "-frames:v", "1", str(png)], check=True)
                src = png
            inputs += ["-i", str(src)]
            if kind == "card":
                f = f"[{n_in}:v]loop=-1:1,fps={FPS},{fit}"
            else:  # zoompan on a 3x frame, so the move has no pixel steps
                z = {"push": f"1+0.06*on/{n}", "pull": f"1.06-0.06*on/{n}", "drift": "1.05"}[e.get("move", "push")]
                x = f"(iw-iw/zoom)*on/{n}" if e.get("move") == "drift" else "iw/2-(iw/zoom/2)"
                f = f"[{n_in}:v]scale={w * 3}:{h * 3}:force_original_aspect_ratio=increase,crop={w * 3}:{h * 3},zoompan=z='{z}':x='{x}':y='ih/2-(ih/zoom/2)':d={n}:s={w}x{h}:fps={FPS}"
        n_in += 1
        if grade.get(e["world"]) and kind not in ("card", "draft"):
            f += "," + grade[e["world"]]
        f += f",format=yuv420p,setsar=1,trim=end_frame={n},setpts=PTS-STARTPTS"
        if a.labels and kind != "card":
            lab = tmp / f"label-{s['id']}.png"
            text_png(lab, w, h, s, False)
            inputs += ["-i", str(lab)]
            f += f"[p{i}];[p{i}][{n_in}:v]overlay"
            n_in += 1
        chain.append(f + f"[v{i}]")
    song = FILM / "audio/song.wav"
    total = segs[-1]["b"] - segs[0]["a"]
    inputs += ["-ss", f"{segs[0]['a'] / FPS:.4f}", "-t", f"{total / FPS:.4f}", "-i", str(song)]
    graph = ";".join(chain) + ";" + "".join(f"[v{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=0[v]"
    out = Path(a.out).resolve()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", graph, "-map", "[v]", "-map", f"{n_in}:a",
                    "-c:v", "libx264", "-crf", str(a.crf), "-preset", "fast", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(out)], check=True)
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=nb_frames", "-of", "csv=p=0", str(out)], capture_output=True, text=True)
    got = int(r.stdout.strip().strip(","))
    print(json.dumps({"ok": got == total, "out": str(out), "frames": got, "expected": total, "segments": len(segs), "grade": a.grade}))
    if got != total:
        sys.exit(1)


def status(_):
    tot, rows = {}, []
    for s in segments():
        e = s["e"]
        st = "approved" if e.get("ok") else {"none": "missing", "draft": "draft only", "still": "still", "freeze": "still", "clip": "not approved"}[e["kind"]]
        tot[st] = tot.get(st, 0) + (s["b"] - s["a"]) / FPS
        p = check(s)
        if p:
            rows.append(p)
    print(json.dumps({"seconds": {k: round(v, 1) for k, v in tot.items()}, "problems": rows}, indent=1))


ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
sub.add_parser("status")
r = sub.add_parser("render")
r.add_argument("--out", required=True)
r.add_argument("--version", help="a name from _versions in timeline.json, default: the main cut")
r.add_argument("--from", dest="start", type=float, default=0)
r.add_argument("--to", dest="end", type=float)
r.add_argument("--labels", action="store_true")
r.add_argument("--grade", choices=GRADES, default="none")
r.add_argument("--width", type=int, default=1280)
r.add_argument("--crf", type=int, default=18)
a = ap.parse_args()
VERSION = getattr(a, "version", None)
status(a) if a.cmd == "status" else render(a)
