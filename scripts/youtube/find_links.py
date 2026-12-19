"""Every video on the channel whose description contains a text (an old URL after a re-upload, a credit, ...).

    python find_links.py <text>          e.g. find_links.py lpwCrH4KNE8   -> id, privacy, title; then "scanned N"

Run it after every relink: the release isn't done while any description still points at a replaced video.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402

needle = sys.argv[1]
yt = kit.youtube()
up = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, tok = [], None
while True:
    r = yt.playlistItems().list(part="contentDetails", playlistId=up, maxResults=50, pageToken=tok).execute()
    ids += [i["contentDetails"]["videoId"] for i in r["items"]]
    tok = r.get("nextPageToken")
    if not tok:
        break
for i in range(0, len(ids), 50):
    for v in yt.videos().list(part="snippet,status", id=",".join(ids[i:i + 50])).execute()["items"]:
        if needle in v["snippet"].get("description", ""):
            print(v["id"], v["status"]["privacyStatus"], v["snippet"]["title"][:60])
print("scanned", len(ids))
