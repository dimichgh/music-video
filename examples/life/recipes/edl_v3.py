"""Life recipe, kept for the record; scripts/dance/splice.py does this for any film (see recipes/dance.md).
Film 01 v3: v2's edit with the Georgian dance in 1:59.5-2:29.5. Writes edit/flow-v3.json; edit/flow.json (v2)
is left exactly as it is.

    ~/Views/songfilm/.venv/bin/python edl_v3.py <project dir>

The public cut is v3b (`--fixed` -> edit/flow-v3b.json, https://youtu.be/OY_Dk5PxgPo); v3 is kept, private.
The dance enters on the downbeat at 119.528 s, a bar before "We fall, leaves fall", with a cut. Its two halves play
at real speed. Measured against beats.json, the steps repeat every 0.5 s, the song's beat. In c-dance-a they land on
the beat in two of three 5 s windows (the middle one is too weak to call); c-dance-b came back ~170 ms late, which
v3b fixes by dropping 4 frames. c-dance-a until the beat at 134.522 s, then c-dance-b,
which starts from c-dance-a's last frame, until the downbeat at 149.524 s. It replaces v2's f014 (the spinning
dancer), f015 and f016. f013 is cut short at the dance's start and f017 starts later, with its usual dissolve.
Run clip_prep.py first so both clips have frames and meta.json.
Each clip starts a fraction of a frame in (clip_t0), so its frames land exactly on the output frames: at speed 1.0 an
offset grid would blend every frame from two neighbours and ghost the footwork.
"""
import json
import sys
from pathlib import Path

T_IN, T_MID, T_OUT = 119.5283, 134.5223, 149.5242


def meta(proj: Path, cid: str) -> dict:
    f = proj / "clips" / cid / "meta.json"
    if not f.exists():
        raise SystemExit(f"{cid}: no frames yet (run clip_prep.py)")
    return json.loads(f.read_text())


def main(proj: Path, name: str = "flow-v3.json", fixed: bool = False):
    """fixed (v3b): hold the camera through the dance (two pushes restarted the zoom at the join, a 3.8% snap) and
    drop 4 frames over the first 2 s of the second half, whose steps landed ~170 ms after the beat."""
    e = json.loads((proj / "edit/flow.json").read_text())
    base = next(s for s in e["shots"] if s["id"] == "f014")          # v2's clip shot: pulse, particles, section
    out = []
    for s in e["shots"]:
        if s["t1"] <= T_IN or s["t0"] >= T_OUT:
            out.append(s)
            continue
        if s["t0"] < T_IN:                                             # f013: ends where the dance cuts in
            out.append({**s, "t1": T_IN})
        if s["t1"] > T_OUT:                                            # f017: starts where the dance ends
            out.append({**s, "t0": T_OUT})
    dance = []
    for sid, cid, t0, t1 in (("d01", "c-dance-a", T_IN, T_MID), ("d02", "c-dance-b", T_MID, T_OUT)):
        m = meta(proj, cid)
        dance.append({**{k: base[k] for k in ("section", "pulse", "particle_amt")},
                      "id": sid, "t0": t0, "t1": t1, "kind": "clip",
                      "tin": {"kind": "cut", "dur": 0.0},
                      "img": f"clips/c-dancer-spin/last.png", "depth": None, "plate": None,
                      "move": "hold" if fixed else "push", "focus": [0.5, 0.5], "amp": 0.6,
                      **({"skip": {"frames": 4, "over": 2.0}} if fixed and sid == "d02" else {}),
                      "clip": f"clips/{cid}", "clip_meta": m, "speed": 1.0,
                      # the shot starts between output frames; start the clip by the same fraction so each output
                      # frame lands on one of its frames (no in-between blending, which ghosts fast footwork)
                      "clip_t0": ((t0 * 24) % 1) / 24})
    out = sorted(out + dance, key=lambda s: s["t0"])
    for a, b in zip(out, out[1:]):
        if abs(a["t1"] - b["t0"]) > 1e-6:
            raise SystemExit(f"gap or overlap between {a['id']} ({a['t1']}) and {b['id']} ({b['t0']})")
    v3 = {**e, "shots": out, "built_from": "flow.json (v2) + tools/dance/edl_v3.py"}
    (proj / "edit" / name).write_text(json.dumps(v3, indent=1))
    print(json.dumps({"wrote": f"edit/{name}", "shots": [(s["id"], round(s["t0"], 3), round(s["t1"], 3), s["kind"])
                                                              for s in out if 110 < s["t1"] and s["t0"] < 160]}))


if __name__ == "__main__":
    fixed = "--fixed" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--fixed"]
    main(Path(args[0]), "flow-v3b.json" if fixed else "flow-v3.json", fixed)
