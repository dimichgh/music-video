"""previs: a grey-box Blender render of one shot's camera and blocking. Free, local.

    sf.py previs --project P --shot s077 [--spec F]

Reads previs/<shot>.json (the spec format is in scripts/blender/previs.py), renders previs/<shot>.mp4 and
previs/<shot>.first.png (frame 1, a layout guide for the plate), and a three-frame strip previs/<shot>.strip.jpg to
look at. The video is a camera and blocking reference for a video model; it never appears in the film.
"""
from __future__ import annotations

from pathlib import Path

from common import SKILL_ROOT, Project, blender, emit, fail, ffprobe, need, run


def cmd_previs(a) -> None:
    p = Project(a.project)
    bl = blender()
    if not bl:
        fail("Blender not found", hint="install Blender, or set SONGFILM_BLENDER to its binary")
    b = p.load("board/shots.json")
    shot = next((s for s in b["shots"] if s["id"] == a.shot), None)
    if not shot:
        fail(f"unknown shot {a.shot}")
    spec = Path(a.spec).expanduser() if a.spec else p.path("previs", f"{a.shot}.json")
    if not spec.exists():
        fail(f"no previs spec at {spec}", hint="write one: set, actors, camera keys (scripts/blender/previs.py)")
    out = p.path("previs")
    out.mkdir(parents=True, exist_ok=True)
    run([bl, "-b", "--factory-startup", "-P", SKILL_ROOT / "scripts" / "blender" / "previs.py", "--", spec, out],
        timeout=1800)
    mp4 = out / f"{a.shot}.mp4"
    if not mp4.exists():
        fail("Blender finished without writing the video", spec=str(spec))
    need("ffmpeg")
    dur = float(ffprobe(mp4)["format"]["duration"])
    frames = []
    for k, t in enumerate((0.0, dur / 2, max(0.0, dur - 0.1))):
        f = out / f".{a.shot}.strip{k}.png"
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", mp4, "-frames:v", "1", "-vf", "scale=640:-2", f])
        frames.append(f)
    strip = out / f"{a.shot}.strip.jpg"
    run(["ffmpeg", "-v", "error", "-y", *sum((["-i", f] for f in frames), []),
         "-filter_complex", "hstack=3", strip])
    for f in frames:
        f.unlink(missing_ok=True)
    L = shot["t1"] - shot["t0"]
    emit({"ok": True, "mp4": str(mp4), "first": str(out / f"{a.shot}.first.png"), "strip": str(strip),
          "seconds": round(dur, 2), "shot_seconds": round(L, 2),
          **({"warning": f"the previs ({dur:.2f} s) is shorter than the shot ({L:.2f} s)"} if dur + 0.05 < L else {})})
