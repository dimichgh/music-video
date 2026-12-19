"""Splice real-speed clips (a dance, a performance) into a film's existing edit, as a new cut. The edit it starts from
is left exactly as it is; the new cut goes to its own file, which flow.py renders with FLOW_EDL=<name>.

    python splice.py <project> --cuts 119.5283,134.5223,149.5242 --clips c-dance-a,c-dance-b --out flow-v3b.json
                     [--from flow.json] [--style-from f014] [--move hold] [--skip c-dance-b:4:2.0] [--id-prefix d]

--cuts     N+1 song times for N clips: clip k plays from cuts[k] to cuts[k+1]. Put them on downbeats (beats.json).
--clips    clip ids under clips/, each prepared with album/clip_prep.py (frames + meta.json).
--style-from  the shot whose section, pulse and particle amount the clips take (default: the shot at the first cut).
--move     camera move on the clips. Keep "hold": two moves restart the zoom at every join (Life 01 v3 had a 3.8% snap).
--skip     clip:frames:seconds drops whole frames early in a clip to pull it back onto the beat (Life 01: the second
           half came back ~170 ms late; 4 frames over 2 s fixed it). Measure first; see references/dance-reference.md.

Shots wholly inside the spliced span are dropped; the shots on either side are trimmed to meet it (the outgoing one
ends on a cut, the incoming one keeps its own transition). Each clip starts a fraction of a frame in (clip_t0) so its
frames land exactly on the output frames: at speed 1.0 an offset grid would blend every frame from two neighbours and
ghost fast footwork.
"""
import argparse
import json
import sys
from pathlib import Path

FPS = 24


def clip_meta(proj: Path, cid: str) -> dict:
    f = proj / "clips" / cid / "meta.json"
    if not f.exists():
        sys.exit(f"{cid}: no frames yet (run scripts/album/clip_prep.py on clips/{cid})")
    return json.loads(f.read_text())


def start_image(proj: Path, cid: str) -> str:
    cj = proj / "clips" / f"{cid}.json"
    return json.loads(cj.read_text()).get("start") if cj.exists() else None


def splice(proj: Path, cuts, clips, src="flow.json", out_name="flow-spliced.json", style_from=None, move="hold",
           skips=None, prefix="d"):
    if len(cuts) != len(clips) + 1 or any(b <= a for a, b in zip(cuts, cuts[1:])):
        sys.exit("--cuts needs one more time than --clips, increasing")
    t_in, t_out = cuts[0], cuts[-1]
    e = json.loads((proj / "edit" / src).read_text())
    base = (next(s for s in e["shots"] if s["id"] == style_from) if style_from
            else next(s for s in e["shots"] if s["t0"] <= t_in < s["t1"]))
    out = []
    for s in e["shots"]:
        if s["t1"] <= t_in or s["t0"] >= t_out:
            out.append(s)
            continue
        if s["t0"] < t_in:
            out.append({**s, "t1": t_in})
        if s["t1"] > t_out:
            out.append({**s, "t0": t_out})
    skips = skips or {}
    new = []
    for k, cid in enumerate(clips):
        t0, t1 = cuts[k], cuts[k + 1]
        new.append({**{key: base[key] for key in ("section", "pulse", "particle_amt") if key in base},
                    "id": f"{prefix}{k + 1:02d}", "t0": t0, "t1": t1, "kind": "clip",
                    "tin": {"kind": "cut", "dur": 0.0},
                    "img": start_image(proj, cid), "depth": None, "plate": None,
                    "move": move, "focus": [0.5, 0.5], "amp": 0.6,
                    **({"skip": skips[cid]} if cid in skips else {}),
                    "clip": f"clips/{cid}", "clip_meta": clip_meta(proj, cid), "speed": 1.0,
                    "clip_t0": ((t0 * FPS) % 1) / FPS})
    out = sorted(out + new, key=lambda s: s["t0"])
    for a, b in zip(out, out[1:]):
        if abs(a["t1"] - b["t0"]) > 1e-6:
            sys.exit(f"gap or overlap between {a['id']} ({a['t1']}) and {b['id']} ({b['t0']})")
    cut = {**e, "shots": out, "built_from": f"{src} + scripts/dance/splice.py"}
    (proj / "edit" / out_name).write_text(json.dumps(cut, indent=1))
    print(json.dumps({"wrote": f"edit/{out_name}", "shots": [(s["id"], round(s["t0"], 3), round(s["t1"], 3), s["kind"])
                                                              for s in out if t_in - 10 < s["t1"] and s["t0"] < t_out + 10]}))
    return cut


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--cuts", required=True, help="comma-separated song times, one more than clips")
    ap.add_argument("--clips", required=True, help="comma-separated clip ids")
    ap.add_argument("--out", required=True, help="new edit file under edit/, e.g. flow-v3.json")
    ap.add_argument("--from", dest="src", default="flow.json")
    ap.add_argument("--style-from")
    ap.add_argument("--move", default="hold")
    ap.add_argument("--skip", action="append", default=[], help="clip:frames:seconds")
    ap.add_argument("--id-prefix", default="d")
    a = ap.parse_args()
    skips = {}
    for x in a.skip:
        cid, frames, over = x.split(":")
        skips[cid] = {"frames": int(frames), "over": float(over)}
    splice(a.project, [float(x) for x in a.cuts.split(",")], a.clips.split(","), a.src, a.out, a.style_from, a.move,
           skips, a.id_prefix)


if __name__ == "__main__":
    main()
