"""Add a paragraph to a video's description right after an anchor sentence, nothing else. Idempotent: a video whose
description already holds the paragraph's link is left alone.

    python credit.py <anchor> <paragraph> <id ...>

videos.update with part=snippet replaces the whole snippet, so every writable snippet field is copied back; privacy,
schedule and the AI-disclosure flag live in status and are not touched. Each change is read back (with retries:
videos.list can lag a write).
"""
import re
import sys
from pathlib import Path
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402

FIELDS = ("title", "description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage")
yt = kit.youtube()

anchor, para, ids = sys.argv[1], sys.argv[2], sys.argv[3:]
key = re.search(r"https?://\S+", para).group(0)
bad = 0
for vid in ids:
    items = yt.videos().list(part="snippet,status", id=vid).execute()["items"]
    if not items:
        print(f"✘ {vid}: not found"); bad += 1; continue
    sn, st = items[0]["snippet"], items[0]["status"]
    desc = sn.get("description", "")
    if key in desc:
        print(f"✔ {vid} {sn['title'][:50]}: already credited"); continue
    if desc.count(anchor) != 1:
        print(f"✘ {vid} {sn['title'][:50]}: anchor found {desc.count(anchor)} times; nothing changed"); bad += 1; continue
    i = desc.index(anchor) + len(anchor)
    new = desc[:i] + "\n\n" + para + desc[i:]
    if len(new) > 5000:
        print(f"✘ {vid}: description would exceed 5000 characters"); bad += 1; continue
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
    print(f"{'✔' if ok else '✘'} {vid} {sn['title'][:50]}: credit added; privacy {back['status']['privacyStatus']}"
          f"{' publishAt ' + back['status']['publishAt'] if back['status'].get('publishAt') else ''}")
sys.exit(1 if bad else 0)
