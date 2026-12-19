"""Create, lock, approve and generate the rollout clips (2 per film). One film's clips run in sequence, films in parallel.

    python clips_rollout.py --text "<the user's words, verbatim>" [--only slug,...] [--dry-run]
"""
import argparse, json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402
SF = kit.SF
L = kit.album_root()
# Clip prompts: <album>/prompts/clips.json {slug: [[name, model, motion prompt], ...]}; album.json clip_tail is added
# to every prompt (silhouettes, steady light, silent, one shot, no text).
TAIL = " " + kit.album()["clip_tail"].strip()
SPECS = {k: [tuple(x) for x in v] for k, v in json.loads((L / "prompts" / "clips.json").read_text()).items()}


def sf(*a):
    r = subprocess.run(SF + list(a), capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except Exception:
        return {"ok": False, "error": (r.stdout + r.stderr)[-600:]}


def run_film(slug, text, dry):
    P, log = L / slug, []
    for k, (plate, model, prompt) in enumerate(SPECS[slug]):
        cid = f"c-{plate}"
        cj = P / "clips" / f"{cid}.json"
        if cj.exists() and json.loads(cj.read_text()).get("status") in ("delivered", "submitted"):
            log.append(f"{cid}: already {json.loads(cj.read_text())['status']}"); continue
        pf = P / "clips" / f"{cid}.prompt.txt"
        pf.parent.mkdir(parents=True, exist_ok=True)
        pf.write_text(prompt + TAIL)
        if not cj.exists():
            r = sf("clips", "new", "--project", str(P), "--shot", f"s{10 + k:03d}", "--clip", cid, "--start",
                   f"plates/cands/{plate}/1.png", "--provider", "openrouter", "--model", model, "--duration", "8",
                   "--resolution", "720p" if model.startswith("bytedance/seedance") else "1080p")
            if not r.get("ok"):
                log.append(f"{cid}: new failed {r.get('error')}"); continue
        r = sf("clips", "lock", "--project", str(P), "--clip", cid, "--prompt-file", str(pf))
        if not r.get("ok"):
            log.append(f"{cid}: lock failed {r.get('error')} {r.get('problems')}"); continue
        est = r.get("est_usd")
        if dry:
            log.append(f"{cid}: locked {model} ${est}"); continue
        r = sf("spend", "approve", "--project", str(P), "--scope", "clips", "--only", cid, "--text", text)
        if not r.get("ok"):
            log.append(f"{cid}: approve failed {r.get('error')}"); continue
        r = sf("clips", "submit", "--project", str(P), "--only", cid, "--wait")
        res = (r.get("poll") or {}).get("results") or r.get("submitted") or []
        st = [x.get("status") or x.get("error") or x.get("skipped") for x in res]
        log.append(f"{cid}: {model} ${est} -> {st if r.get('ok') else r.get('error')}")
    return slug, log


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True)
    ap.add_argument("--only")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    slugs = a.only.split(",") if a.only else list(SPECS)
    with ThreadPoolExecutor(len(slugs)) as ex:
        for slug, log in ex.map(lambda s: run_film(s, a.text, a.dry_run), slugs):
            for line in log:
                print(f"{slug}: {line}", flush=True)
    print("ROLLOUT DONE")
