"""Decode each delivered clip of a film to 1080p frames for the flow renderer: clips/<id>/frames/f0000.jpg + meta.json.

    python clip_prep.py <project dir> [...]

Takes the clip's last delivered take, scales with Lanczos (never a learned upscaler), drops the soundtrack. The plate
the clip grew from (its start image) is recorded so the edit can put the clip where that plate plays.
"""
import json, subprocess, sys
from pathlib import Path

for d in sys.argv[1:]:
    proj = Path(d)
    for cj in sorted((proj / "clips").glob("*.json")):
        c = json.loads(cj.read_text())
        if not isinstance(c, dict) or "takes" not in c:
            continue
        takes = [t for t in c["takes"] if t.get("status") == "delivered" and (proj / t.get("file", "")).exists()]
        if not takes:
            continue
        take = proj / takes[-1]["file"]
        out = proj / "clips" / c["id"] / "frames"
        meta_f = out.parent / "meta.json"
        if meta_f.exists() and json.loads(meta_f.read_text()).get("take") == str(take.relative_to(proj)):
            print(c["id"], "prepped"); continue
        out.mkdir(parents=True, exist_ok=True)
        for f in out.glob("*.jpg"):
            f.unlink()
        pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                        "stream=r_frame_rate,width,height", "-of", "json", str(take)],
                                       capture_output=True, text=True).stdout)["streams"][0]
        num, den = (int(x) for x in pr["r_frame_rate"].split("/"))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(take), "-an", "-vf",
                        "scale=1920:1080:flags=lanczos+accurate_rnd,setsar=1", "-q:v", "2", "-start_number", "0",
                        str(out / "f%04d.jpg")], check=True)
        n = len(list(out.glob("*.jpg")))
        plate = Path(c["start"]).parent.name if "/cands/" in c["start"] else None
        meta = {"clip": c["id"], "take": str(take.relative_to(proj)), "fps": num / den, "n": n, "plate": plate,
                "src": f"{pr['width']}x{pr['height']}", "model": c.get("model")}
        meta_f.write_text(json.dumps(meta, indent=1))
        print(c["id"], meta)
