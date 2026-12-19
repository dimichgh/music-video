"""Release videos on the channel: make them public now, make a replaced cut private, or schedule private ones to go
public later. The channel is the one whose token kit.yt_token() finds (YT_TOKEN, album.json, settings.local.json).

    python release.py public <id ...>
    python release.py private <id ...>
    python release.py schedule <id>=<ISO time> ...
    python release.py show <id ...>

videos.update with part=status replaces the whole status, so every call copies the current values
(embeddable, license, stats, made-for-kids) and always re-sends containsSyntheticMedia=true. Without it, the AI
disclosure could be cleared. Each change is read back: privacy and publishAt from videos.list, and the disclosure
flag from the update's own response, because videos.list never returns it.
Network and TLS failures retry like yt_upload.py.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402

KEEP = ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids")
yt = kit.youtube()     # retries on network/TLS errors; certificate checks stay on


def status(vid):
    items = yt.videos().list(part="status,snippet", id=vid).execute()["items"]
    if not items:
        sys.exit(f"{vid}: not found on the channel")
    return items[0]


def update(vid, privacy, publish_at=None):
    v = status(vid)
    st = {k: v["status"][k] for k in KEEP if k in v["status"]}
    st.update(privacyStatus=privacy, containsSyntheticMedia=True)
    if publish_at:
        st["publishAt"] = publish_at
    r = yt.videos().update(part="status", body={"id": vid, "status": st}).execute()["status"]
    for _ in range(6):                      # videos.list can lag a write by a few seconds
        back = status(vid)
        b = back["status"]
        ok = (b["privacyStatus"] == privacy and r.get("containsSyntheticMedia") is True
              and (not publish_at or b.get("publishAt", "").startswith(publish_at[:16])))
        if ok:
            break
        time.sleep(5)
    print(f"{'✔' if ok else '✘'} {vid} {back['snippet']['title'][:58]:58} privacy={b['privacyStatus']}"
          f"{' publishAt=' + b.get('publishAt', '?') if publish_at else ''} synthetic={r.get('containsSyntheticMedia')}")
    return ok


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "show":
        for vid in args:
            v = status(vid)
            print(vid, v["status"]["privacyStatus"], v["status"].get("publishAt", ""), v["snippet"]["title"][:60])
        sys.exit(0)
    results = []
    for a in args:
        if cmd == "public":
            results.append(update(a, "public"))
        elif cmd == "private":                      # retire a replaced cut: kept, not deleted
            results.append(update(a, "private"))
        elif cmd == "schedule":
            vid, when = a.split("=", 1)
            results.append(update(vid, "private", when))
    sys.exit(0 if all(results) else 1)
