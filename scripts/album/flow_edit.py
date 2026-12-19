"""Build edit/flow.json for one film from its measured structure (analysis/house.json) and its plates.

    python flow_edit.py <project dir>

Plates come from <album>/prompts/plates/<slug>.json ([{plate, tags, focus?}], in story order) and must exist as
plates/cands/<plate>/<pick>.png (pick from plates/picks.json, else 1). A plate not generated yet is skipped, so a
partial set still builds. The zoom chain, when plates/chain/<slug>-k.png exist (k = 0 innermost), takes the
longest drum-less section of 8 bars or more.

Pacing, from house phrasing (one bar is about 2 s):
  no drums (intro, breakdown, outro)  8-bar shots, depth dissolves of a bar
  build (drums, no bass)              4-bar shots, dissolves of two beats
  full (groove, vocal, drop)          4-bar shots, cut or a one-beat dissolve on the downbeat
  the first 8 bars after a breakdown  2-bar shots, cuts
Section entries: into drums-off a depth dissolve of 2 bars; into a drop a zoom-through landing on its downbeat;
into the full groove from a build a flare. One kaleidoscope of 4 bars sits mid-way through each full section of
24 bars or more (at most two per film).
"""
from __future__ import annotations

import json
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402
QUIET = ("intro", "breakdown", "outro")
LOW_MOVES = ["float", "push", "pull", "float", "drift-r", "push"]
HIGH_MOVES = ["drift-l", "push", "orbit-r", "drift-r", "pull", "orbit-l", "rise", "push"]


def focus_of(path: Path) -> list[float]:
    im = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    im = cv2.resize(im, (192, 108), interpolation=cv2.INTER_AREA).astype(np.float32)
    im = cv2.GaussianBlur(im, (0, 0), 6)
    y, x = np.unravel_index(int(np.argmax(im)), im.shape)
    fx, fy = x / 192, y / 108
    return [round(0.5 + 0.55 * (fx - 0.5), 3), round(0.5 + 0.55 * (fy - 0.5), 3)]   # toward it, not onto it


def build(proj: Path, use_clips: bool = True, out_name: str = "flow.json") -> dict:
    slug = proj.name
    worlds = kit.album(proj)
    wt = worlds["tracks"][slug]
    pj = json.loads((proj / "project.json").read_text())
    house = json.loads((proj / "analysis/house.json").read_text())
    bars = house["bars"]
    edges = [b["t0"] for b in bars] + [bars[-1]["t1"]]
    dur = house["duration"]
    picks = json.loads((proj / "plates/picks.json").read_text()) if (proj / "plates/picks.json").exists() else {}
    pf = kit.prompts("plates", slug, proj)
    spec = json.loads(pf.read_text()) if pf.exists() else []
    if not any(x["plate"] == "world-test" for x in spec):
        spec = [{"plate": "world-test", "tags": ["wide", "hero"]}] + spec
    plates = []
    for x in spec:
        pk_ = picks.get(x["plate"])
        f = proj / (pk_["file"] if isinstance(pk_, dict) else f"plates/cands/{x['plate']}/{pk_ or 1}.png")
        if f.exists():
            d = proj / "plates/prep" / x["plate"] / "depth.png"
            plates.append({**x, "img": str(f.relative_to(proj)), "depth": str(d.relative_to(proj)),
                           "focus": x.get("focus") or focus_of(f), "uses": 0})
    if not plates:
        raise SystemExit(f"{slug}: no plates generated yet")
    clips = {}
    for mf in (sorted((proj / "clips").glob("*/meta.json")) if use_clips else []):
        m = json.loads(mf.read_text())
        if m.get("plate") and not m.get("off"):
            clips[m["plate"]] = {"clip": str(mf.parent.relative_to(proj)), "clip_meta": m,
                                 "speed": m.get("speed", 0.5)}
    chain = sorted((proj / "plates/chain").glob("chain-*.png"), key=lambda q: int(q.stem.split("-")[1]))
    chain = [str(q.relative_to(proj)) for q in chain]

    # sections: fold 1-2 bar slivers into the previous section
    secs = []
    for s in house["sections"]:
        if secs and s["bars"] <= 2 and s["kind"] != "outro":
            secs[-1]["bar1"] = s["bar1"]
            continue
        secs.append(dict(s))
    if len(secs) > 1 and secs[0]["bars"] <= 2:
        secs[1]["bar0"] = 0
        secs = secs[1:]
    for s in secs:
        s["quiet"] = s["kind"] in QUIET or not s["drums"]
        s["full"] = s["drums"] and s["bass"]

    zoom_sec = None
    if len(chain) >= 3:
        cand = [s for s in secs if s["quiet"] and s["bar1"] - s["bar0"] >= 8 and s["bar0"] > 0]
        cand = cand or [s for s in secs if s["quiet"] and s["bar1"] - s["bar0"] >= 8]
        cand = cand or [s for s in secs if not s["bass"] and s["bar1"] - s["bar0"] >= 8 and s["bar0"] > 0]
        if cand:
            zoom_sec = max(cand, key=lambda s: (s["kind"] == "breakdown", s["bar1"] - s["bar0"]))

    shots, kaleidos = [], 0
    prev_quiet = None
    for si, s in enumerate(secs):
        b0, b1 = s["bar0"], s["bar1"]
        nb = b1 - b0
        if s is zoom_sec:
            shots.append({"kind": "zoom", "b0": b0, "b1": b1, "sec": s,
                          "tin": {"kind": "depth", "dur_bars": 2}})
            prev_quiet = True
            continue
        if s["quiet"]:
            lens = [8] * (nb // 8) + ([nb % 8] if nb % 8 else [])
        elif not s["bass"]:
            lens = [4] * (nb // 4) + ([nb % 4] if nb % 4 else [])
        else:
            after_break = prev_quiet is True and si > 0
            lens = ([2, 2, 2, 2] if after_break and nb >= 12 else [])
            rest = nb - sum(lens)
            lens += [4] * (rest // 4) + ([rest % 4] if rest % 4 else [])
        lens = [x for x in lens if x > 0]
        while len(lens) > 1 and lens[-1] < 2:          # no 1-bar shot at a section end
            tail = lens.pop()
            lens[-1] += tail
        kal_at = None
        if s["full"] and nb >= 24 and kaleidos < 2:
            acc, best = 0, None
            for i, x in enumerate(lens):
                if x == 4 and abs(acc + 2 - nb * 0.6) < (best[0] if best else 1e9):
                    best = (abs(acc + 2 - nb * 0.6), i)
                acc += x
            if best:
                kal_at = best[1]
                kaleidos += 1
        b = b0
        for i, x in enumerate(lens):
            if i == 0:
                if si == 0:
                    tin = {"kind": "cut"}
                elif s["quiet"]:
                    tin = {"kind": "depth", "dur_bars": 2}
                elif prev_quiet:
                    tin = {"kind": "zoom-through", "dur_bars": 1} if s["full"] else {"kind": "dissolve", "dur_bars": 1}
                elif s["full"]:
                    tin = {"kind": "flare", "dur_beats": 2}
                else:
                    tin = {"kind": "dissolve", "dur_bars": 1}
            elif s["quiet"]:
                tin = {"kind": "depth", "dur_bars": 1}
            elif not s["bass"]:
                tin = {"kind": "dissolve", "dur_beats": 2}
            elif lens[i - 1] == 2 and x == 2:
                tin = {"kind": "cut"}
            else:
                tin = {"kind": "cut"} if i % 2 else {"kind": "dissolve", "dur_beats": 1}
            shots.append({"kind": "kaleido" if i == kal_at else "plate", "b0": b, "b1": b + x, "sec": s, "tin": tin})
            b += x
        prev_quiet = s["quiet"]

    # after the zoom: the shot that follows lands on the chain's innermost picture, with a flare on the drop
    bar_s = house["bar_s"]
    beat_s = bar_s / 4
    out, recent, lm, hm, kal_used = [], [], 0, 0, set()
    def detail(p):                                   # mirrored detail makes a mandala; mirrored haze makes fog
        im = cv2.imread(str(proj / p["img"]), cv2.IMREAD_GRAYSCALE)
        im = cv2.resize(im, (480, 270), interpolation=cv2.INTER_AREA)
        return float(cv2.Laplacian(im, cv2.CV_32F).var())
    sym = [p for p in plates if set(p.get("tags", [])) & {"sym", "abstract"}] or plates
    sym = sorted(sym, key=detail, reverse=True)[:3]
    for i, sh in enumerate(shots):
        t0, t1 = edges[sh["b0"]], edges[min(sh["b1"], len(edges) - 1)]
        if i == len(shots) - 1:
            t1 = dur
        tr = dict(sh["tin"])
        d = tr.pop("dur_bars", 0) * bar_s + tr.pop("dur_beats", 0) * beat_s
        tr["dur"] = round(min(d, 0.45 * (t1 - t0)), 3)
        quiet, full = sh["sec"]["quiet"], sh["sec"]["full"]
        e = {"id": f"f{i + 1:03d}", "t0": round(t0, 3), "t1": round(t1, 3), "kind": sh["kind"], "tin": tr,
             "section": sh["sec"]["name"], "pulse": 1.0 if full else (0.6 if not quiet else 0.3),
             "particle_amt": 0.55 if quiet else 0.85}
        if sh["kind"] == "zoom":
            plc = proj / "plates/chain/placement.json"
            e.update(chain=chain, direction="in",
                     placement=json.loads(plc.read_text()) if plc.exists() else None)
        else:
            prev = out[-1] if out else None
            if prev and prev["kind"] == "zoom" and chain:
                inner = chain[0]
                cs = kit.prompts("chains", slug, proj)
                base = json.loads(cs.read_text())["base"] if cs.exists() else None
                bp = next((q for q in plates if q["plate"] == base), None)
                if bp:
                    bp["uses"] += 1
                    recent = (recent + [base])[-3:]
                e.update(img=inner, depth=bp["depth"] if bp else None, plate=base, move="push", amp=1.2,
                         focus=[0.5, 0.48])
                e["tin"] = {"kind": "flare", "dur": round(min(beat_s * 2, 0.45 * (t1 - t0)), 3), "gain": 0.55}
            else:
                pool = ([p for p in sym if p["plate"] not in kal_used] or sym) if sh["kind"] == "kaleido" else plates
                if i == 0:
                    pk = plates[0]
                else:
                    want = ("wide", "sky", "abstract", "hero") if quiet else ("figure", "detail", "wide", "hero")
                    pk = min(pool, key=lambda p: (p["plate"] in recent, p["uses"],
                                                  0 if set(p.get("tags", [])) & set(want) else 1,
                                                  pool.index(p) if p["uses"] == 0 else
                                                  zlib.crc32(f"{p['plate']}{p['uses']}".encode())))
                pk["uses"] += 1
                recent = (recent + [pk["plate"]])[-3:]
                if quiet:
                    mv = LOW_MOVES[lm % len(LOW_MOVES)]
                    lm += 1
                else:
                    mv = HIGH_MOVES[hm % len(HIGH_MOVES)]
                    hm += 1
                if pk["uses"] > 1:                      # a second visit: another move, another corner
                    fx, fy = pk["focus"]
                    pk_focus = [round(1 - fx, 3), fy]
                else:
                    pk_focus = pk["focus"]
                e.update(img=pk["img"], depth=pk["depth"], plate=pk["plate"], move=mv, focus=pk_focus,
                         amp=0.8 if quiet else (1.15 if full else 1.0))
                cl = clips.get(pk["plate"])
                if cl and sh["kind"] == "plate":
                    span = (cl["clip_meta"]["n"] - 1) / cl["clip_meta"]["fps"]
                    e.update(kind="clip", clip=cl["clip"], clip_meta=cl["clip_meta"], speed=cl["speed"],
                             clip_use=pk["uses"], clip_span=round(span, 3), plate_amp=e["amp"],
                             amp=0.5 if quiet else 0.7)
                if sh["kind"] == "kaleido":
                    kal_used.add(pk["plate"])
                    e.update(move="push", wedges=6, mix=0.9, bloom=0.35)
        out.append(e)

    # Clip shots must never run past the footage: a shot is on screen from t0 until the next shot's transition has
    # finished, so it needs (length + that tail) x speed seconds of clip. Slow it (not below 0.35x) to fit; a clip
    # marked loopable (calm cloth, water) may ping-pong instead; otherwise the shot goes back to its still.
    for i, e in enumerate(out):
        if e["kind"] != "clip":
            continue
        tail = out[i + 1]["tin"].get("dur", 0) if i + 1 < len(out) else 0
        on = e["t1"] - e["t0"] + tail
        span, speed, loop = e["clip_span"], e["speed"], e["clip_meta"].get("loop", False)
        if on * speed > span and not loop:
            speed = round(span / on, 3)
        if speed < 0.35 and not loop:
            for k in ("clip", "clip_meta", "speed", "clip_use", "clip_span"):
                e.pop(k)
            e.update(kind="plate", amp=e.pop("plate_amp"))
            continue
        need = min(span, on * speed)
        room = span - need
        e.update(speed=speed, clip_t0=round(room * ((e.pop("clip_use") - 1) * 0.618 % 1.0), 3))
        e.pop("clip_span"); e.pop("plate_amp")

    # the zoom picks up the previous shot's plate? no: it opens on its widest image with a depth dissolve
    edl = {
        "fps": 24, "duration": dur, "size": [1920, 1080], "built_from": "flow_edit.py",
        "title": {"song": pj["title"], "n": wt["n"], "album": worlds["album"], "artist": worlds["artist"]},
        "credit": pj.get("edit", {}).get("credit", []),
        "title_window": [1.0, round(min(10.0, max(7.0, out[0]["t1"] - 1.5)), 2)],
        "end_window": [round(dur - 13.0, 2), round(dur - 2.5, 2)],
        "fade_in": 1.2, "fade_out": 2.5,
        "shots": out,
    }
    (proj / "edit").mkdir(exist_ok=True)
    (proj / "edit" / out_name).write_text(json.dumps(edl, indent=1, ensure_ascii=False))
    return edl


if __name__ == "__main__":
    args = sys.argv[1:]
    use_clips, out_name = "--no-clips" not in args, "flow.json"
    if "--out" in args:
        out_name = args[args.index("--out") + 1]
        args = [x for i, x in enumerate(args) if x != "--out" and (i == 0 or args[i - 1] != "--out")]
    for d in [x for x in args if x != "--no-clips"]:
        e = build(Path(d), use_clips, out_name)
        kinds = {}
        for s in e["shots"]:
            kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
        used = {s.get("plate") for s in e["shots"] if s.get("plate")}
        print(f"{Path(d).name}: {len(e['shots'])} shots {kinds}, {len(used)} plates in use")
