"""Add the full-album link to track films and Shorts. Idempotent: a description that already holds the album's id is
left alone.

    python album_link.py [--dry-run] <album url> <id ...>

- A Short (its description has a "Full video: ..." line) gets album.json text.short_album_link on the line right
  under it.
- A film gets album.json text.film_album_link as its own paragraph after the opening one, so it shows above YouTube's
  "Show more" fold.
Outside an album folder (no MV_ALBUM, no album.json above the current folder) both lines are "Full album: <url>".
videos.update with part=snippet replaces the whole snippet, so every writable snippet field is copied back; privacy,
schedule and the AI-disclosure flag live in status and are not touched. Each change is read back (with retries).
"""
import re
import sys
from pathlib import Path
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402

FIELDS = ("title", "description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage")


def wording(url):
    try:
        return kit.text("film_album_link", album_video=url), kit.text("short_album_link", album_video=url)
    except (SystemExit, KeyError):
        return f"Full album: {url}", f"Full album: {url}"


def with_album(desc: str, url: str) -> str | None:
    film_line, short_line = wording(url)
    m = re.search(r"^Full video: \S+$", desc, flags=re.M)
    if m:
        return desc[:m.end()] + "\n" + short_line + desc[m.end():]
    i = desc.find("\n\n")
    if i < 0:
        return None
    return desc[:i] + "\n\n" + film_line + desc[i:]


def main():
    args = sys.argv[1:]
    dry = "--dry-run" in args
    args = [a for a in args if a != "--dry-run"]
    url, ids = args[0], args[1:]
    key = url.rsplit("/", 1)[-1]
    yt = kit.youtube()
    bad = 0
    for vid in ids:
        items = yt.videos().list(part="snippet,status", id=vid).execute()["items"]
        if not items:
            print(f"✘ {vid}: not found"); bad += 1; continue
        sn, st = items[0]["snippet"], items[0]["status"]
        desc = sn.get("description", "")
        tag = f"{vid} {sn['title'][:48]:48}"
        if key in desc:
            print(f"✔ {tag} already links the album"); continue
        new = with_album(desc, url)
        if new is None or len(new) > 5000:
            print(f"✘ {tag} no place to put the link (or over 5000 characters)"); bad += 1; continue
        if dry:
            j = new.index(url)
            print(f"· {tag} would read: …{new[max(0, j - 70):j + len(url)]!r}"); continue
        body = {k: sn[k] for k in FIELDS if k in sn}
        body["description"] = new
        yt.videos().update(part="snippet", body={"id": vid, "snippet": body}).execute()
        for _ in range(6):
            back = yt.videos().list(part="snippet,status", id=vid).execute()["items"][0]
            ok = (back["snippet"]["description"] == new and back["snippet"]["title"] == sn["title"]
                  and back["snippet"].get("tags") == sn.get("tags")
                  and back["status"]["privacyStatus"] == st["privacyStatus"]
                  and back["status"].get("publishAt") == st.get("publishAt"))
            if ok:
                break
            time.sleep(5)
        bad += not ok
        print(f"{'✔' if ok else '✘'} {tag} album link added; {back['status']['privacyStatus']}"
              f"{' until ' + back['status']['publishAt'] if back['status'].get('publishAt') else ''}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
