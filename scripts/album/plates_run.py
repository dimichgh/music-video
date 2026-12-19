"""Declare a track's plates on its board, book them, record the yes, and generate.

    python plates_run.py <slug> --text "<the director's yes, verbatim>" [--pilot] [--only a,b] [--jobs 4] [--dry-run]

Prompts come from <album>/prompts/plates/<slug>.json; each gets the track's light and palette (album.json suffix), the album
style line and the no-text ending. With --pilot only plates marked "pilot" run. Generation goes through the
toolkit (`sf plates gen`), so every call passes its spend gate and lands in the film's ledger.
"""
import argparse, json, subprocess, sys, concurrent.futures as cf
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402
L = kit.album_root()
SF = kit.SF

def sf(*args):
    r = subprocess.run(SF + list(args), capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "error": (r.stdout + r.stderr)[-600:]}

ap = argparse.ArgumentParser()
ap.add_argument("slug"); ap.add_argument("--text", required=True); ap.add_argument("--pilot", action="store_true")
ap.add_argument("--only"); ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--dry-run", action="store_true")
a = ap.parse_args()
W = kit.album(); t = W["tracks"][a.slug]; proj = L / a.slug
spec = [x for x in json.loads(kit.prompts("plates", a.slug).read_text()) if x.get("prompt")]
plates = [{"plate": x["plate"], "set": t["hour"], "aspect": "16:9",
           "prompt": f"{x['prompt']}, {t['suffix']}, {W['style']}, {W['no_text']}"} for x in spec]
f = proj / "board" / "src-plates-all.json"; f.write_text(json.dumps(plates, indent=1, ensure_ascii=False))
print("board set", sf("board", "set", "--project", str(proj), "--plates", str(f)).get("ok"))
book = sf("plates", "book", "--project", str(proj), "--provider", "openai")
print("book", book.get("est_usd"), "problems:", book.get("problems"))
want = [x["plate"] for x in spec if (not a.pilot or x.get("pilot")) and (not a.only or x["plate"] in a.only.split(","))]
have = {p.parent.name for p in (proj / "plates/cands").glob("*/1.png")}
want = [w for w in want if w not in have]
print("to generate:", len(want), want)
if a.dry_run or not want:
    raise SystemExit
print("approve", sf("spend", "approve", "--project", str(proj), "--scope", "plates", "--only", ",".join(want), "--text", a.text).get("ok"))
def gen(k):
    r = sf("plates", "gen", "--project", str(proj), "--only", k, "--provider", "openai")
    return k, r.get("ok"), r.get("errors") or r.get("error")
with cf.ThreadPoolExecutor(a.jobs) as ex:
    for k, ok, err in ex.map(gen, want):
        print(" ", k, "ok" if ok and not err else f"FAILED {err}")
