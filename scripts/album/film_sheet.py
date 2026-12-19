"""One frame from the middle of every shot of a rendered film (plus the title and the end card): review/<slug>-film.jpg"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402
L = kit.album_root(); R = kit.review_dir()
f = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 16)
args = sys.argv[1:]
FRAMES, TAG = "flow", ""
if args and args[0].startswith("--frames="):                 # film_sheet.py --frames=flow-v2 slug ...
    FRAMES = args.pop(0).split("=", 1)[1]; TAG = "-" + FRAMES.split("-")[-1] if "-" in FRAMES else ""
for slug in args:
    p = L / slug; e = json.loads((p / "edit/flow.json").read_text())
    ts = [4.0] + [(s["t0"] + s["t1"]) / 2 for s in e["shots"]] + [e["duration"] - 7]
    labels = ["title"] + [f"{s['id']} {s['kind'][0]} {s.get('plate') or 'zoom'} {s.get('move') or ''}" for s in e["shots"]] + ["end"]
    tw, th, cols = 384, 216, 6
    rows = (len(ts) + cols - 1) // cols
    sh = Image.new("RGB", (cols * tw, rows * (th + 22)), (10, 10, 10)); d = ImageDraw.Draw(sh)
    for i, (t, lab) in enumerate(zip(ts, labels)):
        fr = p / "render" / FRAMES / f"f{int(t * 24):05d}.jpg"
        x, y = (i % cols) * tw, (i // cols) * (th + 22)
        if fr.exists():
            sh.paste(Image.open(fr).resize((tw, th), Image.LANCZOS), (x, y + 22))
        d.text((x + 4, y + 3), f"{t:5.0f}s {lab}"[:44], fill=(230, 220, 200), font=f)
    sh.save(R / f"{slug}-film{TAG}.jpg", quality=80); print(R / f"{slug}-film{TAG}.jpg")
