"""Outpaint a zoom chain: chain-0 is a picked plate; chain-k holds chain-(k-1), halved, at its centre, in a new world.

    python zoomchain.py <slug> --text "<the yes>" [--usd 0.7]

Spec: <album>/prompts/chains/<slug>.json {base, steps[]}. Each step is one gpt-image edit with a mask (the transparent border is
the part to paint). Passes the toolkit's edit allowance (scope edits) and writes the film's ledger.
"""
import argparse, json, shutil, sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402
sys.path.insert(0, str(kit.SF_DIR))
from common import Project, run  # noqa
from spend import gate  # noqa
from providers import openai_edit, openai_usage_usd, OPENAI_EDIT_MODEL  # noqa
import subprocess
T = Path(__file__).resolve().parent
L = kit.album_root()
SF = kit.SF
EST = 0.08
ap = argparse.ArgumentParser(); ap.add_argument("slug"); ap.add_argument("--text", required=True)
ap.add_argument("--usd", type=float, default=0.7)
a = ap.parse_args()
W = kit.album(); t = W["tracks"][a.slug]
spec = json.loads(kit.prompts("chains", a.slug).read_text())
proj = L / a.slug; p = Project(proj)
out = proj / "plates/chain"; out.mkdir(parents=True, exist_ok=True)
picks = json.loads((proj / "plates/picks.json").read_text()) if (proj / "plates/picks.json").exists() else {}
_pk = picks.get(spec["base"])
base = proj / (_pk["file"] if isinstance(_pk, dict) else f"plates/cands/{spec['base']}/{_pk or 1}.png")
shutil.copy(base, out / "chain-0.png")
allowance = sum(x.get("usd", 0) for x in json.loads((proj / "approvals.json").read_text() or "[]") if x.get("scope") == "edits") if (proj / "approvals.json").exists() else 0
spent = sum(float(e.get("est_usd") or 0) for e in p.ledger_entries() if e.get("scope") == "edits")
need = EST * sum(1 for k in range(1, len(spec["steps"]) + 1) if not (out / f"chain-{k}.png").exists())
if need > allowance - spent + 1e-9:
    r = subprocess.run(SF + ["spend", "approve", "--project", str(proj), "--scope", "edits", "--usd", f"{a.usd:.2f}", "--text", a.text], capture_output=True, text=True)
    print("edit allowance", a.usd, json.loads(r.stdout).get("ok"))
for k, ctx in enumerate(spec["steps"], 1):
    dst = out / f"chain-{k}.png"
    if dst.exists():
        continue
    prev = Image.open(out / f"chain-{k-1}.png").convert("RGB").resize((1024, 576), Image.LANCZOS)
    canvas = Image.new("RGBA", (2048, 1152), (0, 0, 0, 0)); canvas.paste(prev, (512, 288))
    src = out / f".in-{k}.png"; canvas.save(src)
    prompt = ("Keep the picture in the centre exactly as it is and extend the image outward to fill the empty border: "
              f"{ctx}. One seamless continuous photograph, the same light and perspective, no frame line or visible seam, "
              f"{t['suffix']}, {W['style']}, {W['no_text']}")
    gate(p, "edits", f"chain-{k}", "", EST)
    imgs, meta = openai_edit([src], prompt, "2048x1152", "high", OPENAI_EDIT_MODEL, mask=src)
    usd = openai_usage_usd(meta.get("usage"))
    dst.write_bytes(imgs[0]); src.unlink()
    p.ledger({"provider": "openai", "model": meta["model"], "kind": "image-edit", "item": f"chain-{k}", "units": 1,
              "est_usd": EST, "usage_usd": usd, "status": "delivered", "scope": "edits", "prompt": prompt[:300]})
    print(f"chain-{k} ok  ${usd}")


def measure(chain_dir: Path) -> list:
    """Where chain-(k-1) actually sits inside chain-k: [scale, cx, cy] (normalised), by template matching. The edit
    model keeps the centre picture but may redraw it a little larger, smaller or higher."""
    import cv2, numpy as np
    out = []
    k = 1
    while (chain_dir / f"chain-{k}.png").exists():
        og = cv2.cvtColor(cv2.resize(cv2.imread(str(chain_dir / f"chain-{k}.png")), (1024, 576)), cv2.COLOR_BGR2GRAY)
        inner = cv2.imread(str(chain_dir / f"chain-{k-1}.png"))
        best = (-1, 0.5, 0.5, 0.5)
        for s in np.arange(0.36, 0.66, 0.005):
            w, h = int(1024 * s), int(576 * s)
            ig = cv2.cvtColor(cv2.resize(inner, (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            r = cv2.matchTemplate(og, ig, cv2.TM_CCOEFF_NORMED)
            _, mx, _, loc = cv2.minMaxLoc(r)
            if mx > best[0]:
                best = (mx, w / 1024, (loc[0] + w / 2) / 1024, (loc[1] + h / 2) / 576)
        out.append({"k": k, "ncc": round(float(best[0]), 3), "scale": round(float(best[1]), 4),
                    "cx": round(float(best[2]), 4), "cy": round(float(best[3]), 4)})
        k += 1
    (chain_dir / "placement.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__" and (out / "chain-1.png").exists():
    print(json.dumps(measure(out)))
