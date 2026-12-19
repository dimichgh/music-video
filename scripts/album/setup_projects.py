"""Set each film's project.json for the album look and declare its world-test plate on the board.

    MV_ALBUM=<album> python setup_projects.py      (after `sf init` made one project folder per track slug)

Everything album-specific comes from album.json: the style lines, each track's world, and project_defaults.
"""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402
W = kit.album()
L = kit.album_root()
SF = kit.SF
D = W.get("project_defaults", {})
for slug, t in W["tracks"].items():
    p = L / slug
    pj = json.loads((p / "project.json").read_text())
    pj["film"] = {"kind": "story"}
    pj["artist"] = D.get("artist_on_project", W["artist"])
    pj["instrumental"] = False
    pj["look"].update({**D.get("look", {}), "accent": t["palette"][2], "style_family": W["style"]})
    pj["plates"].update(D.get("plates", {"provider": "openai", "openai_quality": "high"}))
    pj["budget"].update(D.get("budget", {}))
    pj.setdefault("edit", {})
    pj["edit"].update({"style": "flow", "credit": kit.text("end_credit")})
    pj["world"] = {"hour": t["hour"], "palette": t["palette"], "particles": t["particles"], "ring": t["ring"],
                   "n": t["n"], "album": W["album"]}
    (p / "project.json").write_text(json.dumps(pj, indent=2, ensure_ascii=False) + "\n")
    plates = [{"plate": "world-test", "set": t["hour"], "aspect": "16:9",
               "prompt": f"{t['test']}, {W['style']}, {W['no_text']}"}]
    f = p / "board" / "src-plates.json"
    f.write_text(json.dumps(plates, indent=1, ensure_ascii=False))
    r1 = subprocess.run(SF + ["board", "set", "--project", str(p), "--plates", str(f)], capture_output=True, text=True)
    r2 = subprocess.run(SF + ["plates", "book", "--project", str(p), "--provider", "openai"], capture_output=True, text=True)
    b = json.loads(r2.stdout or "{}")
    print(slug, json.loads(r1.stdout or "{}").get("ok"), b.get("est_usd"), b.get("problems") or r2.stderr[-300:] if not b.get("ok", True) else b.get("problems"))
