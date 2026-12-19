"""Thumbnails and YouTube sidecars (publish.py format) for the album's track videos.

    MV_ALBUM=<album> python publish_prep.py [slug ...]      -> <film>/out/youtube/{thumb.jpg, publish.json}

All wording comes from album.json `text` (film_title, film_intro, look, credits, film_hashtags, film_tags, and
film_album_link once `album_video` is set); `hero` names a track's thumbnail plate (default world-test).

Thumbnail: the world's hero still, graded like the film, the album line, the title and the artist. Under 2 MB.
Description: what the video is, the album, the look, how it was made, hashtags. No lyrics: the only text we have is
a machine transcript, and a wrong lyric in a description is worse than none.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flow import FONT_LIGHT, FONT_REG, FONT_TITLE, font, kit  # noqa: E402

L = kit.album_root()
W = kit.album()
ORDER = list(W["tracks"])
HERO = W.get("hero", {})

LOOK = W["text"]["look"]
MODEL_NAMES = {"google/veo-3.1-fast": "Veo 3.1 (Google)", "bytedance/seedance-2.0": "Seedance 2.0 (ByteDance)",
               "bytedance/seedance-2.0-fast": "Seedance 2.0 (ByteDance)"}


def made(slug):
    """How the film was made, from what its edit actually plays."""
    e = json.loads((L / slug / "edit/flow.json").read_text())
    models = sorted({MODEL_NAMES.get(s["clip_meta"].get("model"), s["clip_meta"].get("model"))
                     for s in e["shots"] if s.get("kind") == "clip"})
    core = ("The motion is designed in code and cut to the track's measured beat grid and phrasing: depth parallax, "
            "beat-synced camera pulses, light that blooms on the kick, an endless zoom through the breakdown, "
            "kaleidoscope interludes on the drops.")
    if not models:
        return ("How it was made: every image is a still from GPT Image 2.5 (OpenAI). " + core +
                " No AI video. Edited with Claude Code and songfilm.")
    return ("How it was made: the images are stills from GPT Image 2.5 (OpenAI). A few shots are short AI video "
            f"clips animated from those stills with {' and '.join(models)}, slowed down in the edit. " + core +
            " Edited with Claude Code and songfilm.")


def hero(slug):
    p = L / slug
    k = HERO.get(slug, "world-test")
    f = p / "plates/cands" / k / "1.png"
    return f if f.exists() else p / "plates/cands/world-test/1.png"


def thumb(slug):
    t = W["tracks"][slug]
    pj = json.loads((L / slug / "project.json").read_text())
    im = Image.open(hero(slug)).convert("RGB").resize((1280, 720), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32) / 255
    y, x = np.mgrid[0:720, 0:1280].astype(np.float32)
    r = np.sqrt(((x - 640) / 640) ** 2 + ((y - 360) / 360) ** 2) / 1.414
    a = a * (1 - 0.45 * np.clip(r - 0.3, 0, 1)[..., None])
    band = np.clip(1 - np.abs(y - 360) / 200, 0, 1)[..., None] ** 1.5          # darken behind the type
    a = a * (1 - 0.38 * band)
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    mask = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(mask)

    def spaced(text, f, cy, track):
        ws = [d.textlength(ch, font=f) for ch in text]
        total = sum(ws) + track * (len(text) - 1)
        xx = (1280 - total) / 2
        for ch, w in zip(text, ws):
            d.text((xx, cy), ch, font=f, fill=255)
            xx += w + track
    title = pj["title"]
    size = 112 if len(title) <= 14 else (96 if len(title) <= 18 else 84)
    spaced(f"{t['n']}   ·   {W['album'].upper()}", font(FONT_REG, 26), 238, 14)
    spaced(title, font(FONT_TITLE, size), 360 - size * 0.62, 3)
    spaced(W["artist"].upper(), font(FONT_LIGHT, 30), 452, 20)
    glow = mask.filter(ImageFilter.GaussianBlur(10))
    shadow = Image.new("RGB", im.size, (0, 0, 0))
    im = Image.composite(shadow, im, glow.point(lambda v: int(v * 0.55)))
    im = Image.composite(Image.new("RGB", im.size, (255, 248, 236)), im, mask)
    out = L / slug / "out/youtube"
    out.mkdir(parents=True, exist_ok=True)
    im.save(out / "thumb.jpg", quality=90)
    return out / "thumb.jpg"


def sidecar(slug):
    t = W["tracks"][slug]
    pj = json.loads((L / slug / "project.json").read_text())
    house = json.loads((L / slug / "analysis/house.json").read_text())
    title = pj["title"]
    n = ORDER.index(slug) + 1
    v = dict(title=title, n=t["n"], hour=t["hour"], bpm=round(house["tempo"]), tag=kit.hashtag(title),
             title_lower=title.lower(), album_lower=W["album"].lower())
    yt_title = kit.text("film_title", **v)
    tracklist = "\n".join(
        f"{W['tracks'][s]['n']:>4}  {json.loads((L / s / 'project.json').read_text())['title']}" + ("   ◀ this video" if s == slug else "")
        for i, s in enumerate(ORDER))
    desc = "\n\n".join([kit.text("film_intro", **v)]
                       + ([kit.text("film_album_link", **v)] if W.get("album_video") else [])
                       + [LOOK, kit.text("credits", **v), f"Album “{W['album']}”:\n{tracklist}", made(slug)]
                       + t.get("description_extra", [])
                       + [kit.text("film_hashtags", **v)])
    meta = {"title": yt_title, "description": desc, "tags": kit.text("film_tags", **v),
            "categoryId": "10", "defaultLanguage": "en", "privacyStatus": "private", "containsSyntheticMedia": True,
            "madeForKids": False, "publishAt": None, "thumbnail": "thumb.jpg", "playlist": None}
    out = L / slug / "out/youtube"
    (out / "publish.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    return yt_title, len(desc)


if __name__ == "__main__":
    for s in sys.argv[1:] or ORDER:
        th = thumb(s)
        ti, n = sidecar(s)
        print(f"{s}: {th.stat().st_size // 1024} KB thumb · {len(ti)} char title · {n} char description")
