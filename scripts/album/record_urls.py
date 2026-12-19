"""Record what went up to YouTube in each film's project: STATUS.md (via sf status) and a line in RUNS.md.

    MV_ALBUM=<album> python record_urls.py <slug ...>
"""
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402
L = kit.album_root()
SF = kit.SF
CH = kit.album().get("channel_handle") or "YouTube"


def read(p):
    return p.read_text().strip() if p.exists() else ""


for slug in sys.argv[1:]:
    p = L / slug
    y, s = p / "out/youtube", p / "out/shorts"
    film, short = read(y / "uploaded.txt"), read(s / "uploaded.txt")
    if not film:
        print(f"{slug}: nothing uploaded yet")
        continue
    ver = read(y / "uploaded-version.txt") or "?"
    note = (f"on YouTube {CH}, private: film {film} ({ver}, verify {read(y / 'verified.txt') or '?'})"
            + (f"; Short {short} (verify {read(s / 'verified.txt') or '?'})" if short else "; Short not up"))
    subprocess.run(SF + ["status", "--project", str(p), "--stage", "published", "--note", note,
                         "--running", "nothing", "--needs", "nothing"], check=True, capture_output=True)
    runs = p / "RUNS.md"
    line = f"- {date.today()} · upload · youtube upload · {note}"
    if line not in runs.read_text():
        with runs.open("a") as f:
            f.write(line + "\n")
    print(f"{slug}: {note}")
