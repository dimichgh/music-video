"""Point a video's description at a different video: replace one URL with another, nothing else.

    python relink.py <video id> <old url> <new url>

videos.update with part=snippet replaces the whole snippet (an omitted description or tag list is cleared), so this
copies every writable snippet field back, changes only the description, and reads it back. Privacy, schedule and the
AI-disclosure flag live in status and are not touched.
"""
import sys
from pathlib import Path
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402

FIELDS = ("title", "description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage")
yt = kit.youtube()

vid, old, new = sys.argv[1:4]
items = yt.videos().list(part="snippet,status", id=vid).execute()["items"]
if not items:
    sys.exit(f"{vid}: not found on the channel")
sn, st = items[0]["snippet"], items[0]["status"]
desc = sn.get("description", "")
n = desc.count(old)
if n == 0:
    sys.exit(f"{vid}: '{old}' is not in the description; nothing changed")
body = {k: sn[k] for k in FIELDS if k in sn}
body["description"] = desc.replace(old, new)
yt.videos().update(part="snippet", body={"id": vid, "snippet": body}).execute()
for _ in range(6):                          # videos.list can lag a write by a few seconds
    back = yt.videos().list(part="snippet,status", id=vid).execute()["items"][0]
    ok = (new in back["snippet"]["description"] and old not in back["snippet"]["description"]
          and back["snippet"]["title"] == sn["title"] and back["snippet"].get("tags") == sn.get("tags")
          and back["status"]["privacyStatus"] == st["privacyStatus"]
          and back["status"].get("publishAt") == st.get("publishAt"))
    if ok:
        break
    time.sleep(5)
print(f"{'✔' if ok else '✘'} {vid} {sn['title'][:50]}: {n} link(s) {old} → {new}; privacy {back['status']['privacyStatus']}"
      f"{' publishAt ' + back['status']['publishAt'] if back['status'].get('publishAt') else ''}")
sys.exit(0 if ok else 1)
