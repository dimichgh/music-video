"""After the release, read every video's state back from YouTube and record it.

    MV_ALBUM=<album> python record_release.py

For each film's project, it writes STATUS.md (via sf status) and a line in RUNS.md with what YouTube reports now:
the film's privacy, and the Short's privacy and publishAt. It also writes album/RELEASE.md with the album video, every
film and Short (extra Shorts too: out/shorts/uploaded-<name>.txt), and the schedule in UTC and Pacific time. It records only what it read back, not what was
intended.
"""
import json
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402

L = kit.album_root()
W = kit.album()
SF = kit.SF
SLUGS = kit.order()
CH = W.get("channel_handle") or "YouTube"
PT = ZoneInfo("America/Los_Angeles")

yt = kit.youtube()


def read(p):
    return p.read_text().strip() if p.exists() else ""


def vid(url):
    return url.rsplit("/", 1)[-1]


def state(ids):
    out = {}
    for i in range(0, len(ids), 50):
        for it in yt.videos().list(part="status,snippet", id=",".join(ids[i:i + 50])).execute()["items"]:
            out[it["id"]] = it
    return out


def when(v):
    pa = v["status"].get("publishAt")
    if not pa:
        return ""
    t = datetime.fromisoformat(pa.replace("Z", "+00:00"))
    return f"{t:%Y-%m-%d %H:%M} UTC ({t.astimezone(PT):%a %b %-d, %-I:%M %p} PT)"


def describe(v):
    s = v["status"]["privacyStatus"]
    return f"scheduled: private until {when(v)}" if v["status"].get("publishAt") else s


def cuts(p):
    return kit.uploads(p)          # newest first; the newest is the public film


def current(p):
    return cuts(p)[0] if cuts(p) else ""


rows = []
for slug in SLUGS:
    p = L / slug
    # a later cut (v3) replaces the public film; the earlier upload stays as it is
    rows.append((slug, p, current(p), read(p / "out/shorts/uploaded.txt")))
def extra_shorts(p):            # Shorts beside the film's own (out/shorts/uploaded.txt): uploaded-<name>.txt, oldest first
    fs = sorted((p / "out/shorts").glob("uploaded-*.txt"), key=lambda f: f.stat().st_mtime)
    return [read(f) for f in fs if read(f)]


extra = {slug: extra_shorts(L / slug) for slug in SLUGS}
earlier = {slug: ", ".join(u for u in cuts(L / slug)[1:]) for slug in SLUGS if len(cuts(L / slug)) > 1}
album = read(L / "album/out/youtube/uploaded.txt")
ids = ([vid(u) for _, _, f, s in rows for u in (f, s) if u] + ([vid(album)] if album else [])
       + [vid(u) for v in extra.values() for u in v] + [vid(u) for v in earlier.values() for u in v.split(", ") if u])
st = state(ids)
missing = [i for i in ids if i not in st]
if missing:
    sys.exit(f"not readable on the channel: {missing}")

lines = [f"# {W['album']}: release record", "",
         f"Read back from YouTube on {datetime.now().astimezone():%Y-%m-%d %H:%M %Z}. Channel: {CH}.", ""]
if album:
    a = st[vid(album)]
    lines += [f"**Full album video:** {album} ({describe(a)}). {a['snippet']['title']}", "",
              "Chapters:", ""]
    for c in json.loads((L / "album/chapters.json").read_text())["chapters"]:
        t = int(c["start"])
        lines.append(f"- {t // 60}:{t % 60:02d} {c['n']} {c['title']}")
    lines.append("")
lines += ["| # | Track | Film | Film state | Short | Short state |", "|---|---|---|---|---|---|"]
for slug, p, film, short in rows:
    f, s = st[vid(film)], st.get(vid(short)) if short else None
    title = f["snippet"]["title"].split(" — ")[0]
    lines.append(f"| {slug.split('-')[0]} | {title} | {film} | {describe(f)} | {short or '-'} | "
                 f"{describe(s) if s else '-'} |")
    for u in extra.get(slug, []):
        d = st[vid(u)]
        lines.append(f"| {slug.split('-')[0]} | {d['snippet']['title'].split(' | ')[0]} (extra Short) | | | "
                     f"{u} | {describe(d)} |")
    note = f"released on {CH}: film {film} {describe(f)}" + (
        f"; Short {short} {describe(s)}" if s else "") + \
        "".join(f"; extra Short {u} {describe(st[vid(u)])}" for u in extra.get(slug, [])) + (
        "; earlier cuts kept: " + ", ".join(f"{u} ({describe(st[vid(u)])})" for u in earlier[slug].split(", "))
        if slug in earlier else "") + (
        f"; in the full album video {album}" if album else "")
    subprocess.run(SF + ["status", "--project", str(p), "--stage", "published", "--note", note,
                         "--running", "nothing", "--needs", "nothing"], check=True, capture_output=True)
    runs = p / "RUNS.md"
    line = f"- {date.today()} · release · record_release.py · {note}"
    if line not in runs.read_text():
        with runs.open("a") as fh:
            fh.write(line + "\n")
    print(f"{slug}: {note}")

(L / "album/RELEASE.md").write_text("\n".join(lines) + "\n")
print(f"\nwrote {L / 'album/RELEASE.md'}")
