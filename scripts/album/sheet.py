"""Contact sheet of one film's picked plates (and its zoom chain): review/<slug>-plates.jpg"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402
L = kit.album_root(); R = kit.review_dir()
f = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 18)
for slug in sys.argv[1:]:
    p = L / slug
    items = [(d.name, d / "1.png") for d in sorted((p / "plates/cands").iterdir()) if (d / "1.png").exists()]
    items += [(c.stem, c) for c in sorted((p / "plates/chain").glob("chain-*.png"))]
    tw, th, cols = 480, 270, 5
    rows = (len(items) + cols - 1) // cols
    s = Image.new("RGB", (cols * tw, rows * (th + 26)), (12, 12, 12)); d = ImageDraw.Draw(s)
    for i, (k, fp) in enumerate(items):
        x, y = (i % cols) * tw, (i // cols) * (th + 26)
        s.paste(Image.open(fp).convert("RGB").resize((tw, th), Image.LANCZOS), (x, y + 26))
        d.text((x + 6, y + 3), k, fill=(230, 220, 200), font=f)
    s.save(R / f"{slug}-plates.jpg", quality=82); print(R / f"{slug}-plates.jpg", len(items))
