"""board: the storyboard as data (board/shots.json), written by commands that check every value.

    sf.py board draft  --project P [--force]      cut every section at its pace, on beats; creative fields TODO
    sf.py board set    --project P --shot s012 --field framing=CU --field 'type=[{"line":4,"mode":"subtitle"}]'
    sf.py board set    --project P --from edits.json      {shot_id: {field: value}} or {"shots": [...]}
    sf.py board set    --project P --plates plates.json   [{plate, set, prompt, aspect}] upserted
    sf.py board set    --project P --plates plates.json --replace-plates   the list replaces board.plates
    sf.py board set    --project P --meta meta.json       {treatment, device, chapters, default_type, ...}
    sf.py board audit  --project P                       every gate; ok=false while any fails
    sf.py board sheet  --project P                       board/sheet/page-NN.jpg + board/board.pdf
    sf.py board hash   --project P                       the hash an approval is recorded against

The gates are references/storyboard.md#the-audit. The approval is recorded against the board's
hash, so any later change makes it stale.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

from common import Project, emit, fail, read_json, sha, write_json

FRAMINGS = ("ECU", "CU", "MCU", "MS", "MWS", "WS", "FS", "EWS", "OTS", "INSERT", "POV", "AERIAL")
TIERS = ("still", "plate3d", "motion", "sung", "design")
TYPE_MODES = ("subtitle", "coverline", "masthead", "stack", "mass", "title", "surface", "none")
KEYS = ("W", "B", "H", "F", "T")
PLACEHOLDER = re.compile(r"\b(TODO|TBD|FIXME|lorem ipsum|XXX)\b|^\s*\.\.\.\s*$|^\s*$", re.I)
CREATIVE = ("set", "framing", "action", "camera", "motion_tier", "plate")
DEFAULT_PACE = {"instrumental": 3.0, "intro": 3.0, "verse": 2.5, "pre": 2.0, "chorus": 2.4, "post": 2.4,
                "bridge": 4.0, "breakdown": 2.0, "drop": 1.6, "outro": 4.0, "other": 3.0}
TEXT_FIELDS = ("set", "action", "camera", "chrome", "notes", "transition_in", "treatment")


def is_story(p: Project) -> bool:
    """A story film: the song is the score, the shots tell their own story, no lyrics on screen
    (project.json film.kind: "story"; the default "lyric" types and explains every line)."""
    return p.get("film.kind", "lyric") == "story"


def board_path(p: Project) -> Path:
    return p.path("board", "shots.json")


def load_board(p: Project) -> dict:
    b = read_json(board_path(p))
    if not b:
        fail("no board yet", hint="sf.py board draft --project ...")
    return b


BOOKKEEPING = {"clip", "used_by", "lines"}   # written by other commands; they must not stale an approval


def board_hash(b: dict) -> str:
    def strip(d):
        return {k: v for k, v in d.items() if k not in BOOKKEEPING} if isinstance(d, dict) else d
    core = {"shots": [strip(s) for s in b.get("shots", [])], "plates": [strip(x) for x in b.get("plates", [])],
            **{k: b.get(k) for k in ("chapters", "treatment", "device", "default_type")}}
    return sha(json.dumps(core, sort_keys=True, ensure_ascii=False), 20)


def words_of(p: Project) -> tuple[list, list]:
    wj = p.load("analysis/words.json", required=False) or {"words": [], "lines": []}
    sung = {l["line"] for l in wj["lines"] if l.get("sung")}
    return [w for w in wj["words"] if w["t0"] is not None and w["line"] in sung], wj["lines"]


# ============================================================================ draft

def draft(p: Project, force: bool) -> dict:
    if board_path(p).exists() and not force:
        fail("board/shots.json exists", hint="--force redrafts it (the old one is kept as shots.prev.json)")
    if board_path(p).exists():
        board_path(p).replace(p.path("board", "shots.prev.json"))
    bm = p.load("analysis/beats.json")
    beats, downs = np.array(bm["beats"]), set(round(d, 4) for d in bm["downbeats"])
    words, lines = words_of(p)
    line_starts = sorted(l["t0"] for l in lines if l.get("t0") is not None)
    pace = {**DEFAULT_PACE, **(p.get("board.pace") or {})}
    cuts = []
    for s in bm["sections"]:
        t0, t1 = s["t0"], s["t1"]
        L = float(pace.get(s["name"].lower(), pace.get(s["kind"], 3.0)))
        cuts.append(t0)
        t = t0
        while t + 1.6 * L <= t1:
            target = t + L
            cand = beats[(beats >= t + 0.6 * L) & (beats <= min(t + 1.5 * L, t1 - 0.6 * L))]
            if not len(cand):
                break

            def cost(c: float) -> float:
                straddle = any(w["t0"] < c - 0.03 < w["t1"] for w in words)
                near_line = min((abs(c - x) for x in line_starts), default=9.0)
                return (abs(c - target) + (1.5 if straddle else 0.0) - (0.25 if round(c, 4) in downs else 0.0)
                        - (0.4 if near_line < 0.35 else 0.0))
            c = float(min(cand, key=cost))
            cuts.append(c)
            t = c
    cuts = sorted(set(round(c, 4) for c in cuts))
    dur = bm["duration"]
    shots = []
    for k, c in enumerate(cuts):
        t1 = cuts[k + 1] if k + 1 < len(cuts) else dur
        sec = next(s for s in bm["sections"] if s["t0"] - 1e-6 <= c < s["t1"])
        shots.append({"id": f"s{k + 1:03d}", "t0": c, "t1": round(t1, 4), "section": sec["name"],
                      "lines": sorted({w["line"] for w in words if c - 1e-6 <= w["t0"] < t1}),
                      "set": "TODO", "lead_on_screen": False, "framing": "TODO", "action": "TODO", "camera": "TODO",
                      "motion_tier": "TODO", "plate": None, "clip": None, "type": [], "devices": [],
                      "treatment": None, "transition_in": "cut", "chrome": "", "accent": None, "notes": ""})
    b = {"version": 1, "duration": dur, "treatment": "TODO", "device": "TODO", "chapters": [],
         "default_type": None, "plates": [], "shots": shots}
    write_json(board_path(p), b)
    lens = [s["t1"] - s["t0"] for s in shots]
    return {"shots": len(shots), "mean_s": round(float(np.mean(lens)), 2), "median_s": round(float(np.median(lens)), 2),
            "pace": pace, "by_section": {f"{s['i']}:{s['name']}": sum(1 for x in shots if s["t0"] - 1e-6 <= x["t0"] < s["t1"])
                                         for s in bm["sections"]}}


# ============================================================================ set

def _parse_value(v: str):
    try:
        return json.loads(v)
    except json.JSONDecodeError:
        return v


def check_shot(s: dict, plates: set, problems: list) -> None:
    sid = s.get("id", "?")
    if s.get("framing") not in (None, "TODO") and s["framing"] not in FRAMINGS:
        problems.append(f"{sid}: unknown framing {s['framing']!r} (use {', '.join(FRAMINGS)})")
    if s.get("motion_tier") not in (None, "TODO") and s["motion_tier"] not in TIERS:
        problems.append(f"{sid}: unknown motion_tier {s['motion_tier']!r} (use {', '.join(TIERS)})")
    for t in s.get("type") or []:
        if t.get("mode") not in TYPE_MODES:
            problems.append(f"{sid}: unknown type mode {t.get('mode')!r}")
        if not isinstance(t.get("line"), int):
            problems.append(f"{sid}: a type entry needs an integer line")
    for d in s.get("devices") or []:
        if d.get("key") not in KEYS:
            problems.append(f"{sid}: device {d.get('kind')} needs a timing key W/B/H/F/T, got {d.get('key')!r}")
        if not d.get("kind"):
            problems.append(f"{sid}: a device without a kind")
    for k, c in enumerate(s.get("cuts") or [], 1):   # cuts inside one generation (references/action-and-camera.md)
        if not isinstance(c.get("beats"), (int, float)) or c["beats"] <= 0:
            problems.append(f"{sid}: cut {k} needs a positive number of beats")
        if c.get("framing") not in FRAMINGS:
            problems.append(f"{sid}: cut {k} has unknown framing {c.get('framing')!r}")
        if not c.get("action"):
            problems.append(f"{sid}: cut {k} needs an action")
    if s.get("cuts") and s.get("motion_tier") != "motion":
        problems.append(f"{sid}: cuts belong to a motion shot (one generation holding several shots)")
    if s.get("plate") and s["plate"] not in plates:
        problems.append(f"{sid}: plate {s['plate']!r} is not in board.plates")
    if "prompt" in s:
        problems.append(f"{sid}: prompts live on plates (board.plates[].prompt), not on shots")
    for f in TEXT_FIELDS:
        v = s.get(f)
        if isinstance(v, str) and v.strip() and PLACEHOLDER.search(v) and v != "TODO":
            problems.append(f"{sid}: placeholder text in {f}")


def cmd_set(p: Project, a) -> dict:
    b = load_board(p)
    changed = []
    if a.meta:
        meta = json.loads(Path(a.meta).read_text())
        for k, v in meta.items():
            if k in ("shots", "plates"):
                fail("use --from for shots and --plates for plates")
            b[k] = v
        changed.append("meta:" + ",".join(meta))
    if a.plates:
        new = json.loads(Path(a.plates).read_text())
        cur = {} if getattr(a, "replace_plates", False) else {x["plate"]: x for x in b.get("plates", [])}
        for x in new:
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", x.get("plate", "")):
                fail(f"plate key {x.get('plate')!r}: use lowercase letters, digits and dashes")
            if not x.get("prompt") or PLACEHOLDER.search(x["prompt"]):
                fail(f"plate {x['plate']}: needs a real prompt")
            cur[x["plate"]] = {**cur.get(x["plate"], {}), **x}
        b["plates"] = list(cur.values())
        changed.append(f"plates:{len(new)}" + (" (replaced)" if getattr(a, "replace_plates", False) else ""))
    by_id = {s["id"]: s for s in b["shots"]}
    if a.src:
        src = json.loads(Path(a.src).read_text())
        if isinstance(src, list):
            src = {"shots": src}
        if isinstance(src, dict) and "shots" in src:
            b["shots"] = src["shots"]
            for s in b["shots"]:   # `clips new` links a shot's clip; it holds while the shot keeps its plate
                old = by_id.get(s["id"], {})
                if not s.get("clip") and old.get("clip") and old.get("plate") == s.get("plate"):
                    s["clip"] = old["clip"]
            by_id = {s["id"]: s for s in b["shots"]}
            changed.append(f"shots replaced:{len(b['shots'])}")
        else:
            for sid, fields in src.items():
                if sid not in by_id:
                    fail(f"unknown shot {sid}")
                by_id[sid].update(fields)
                changed.append(sid)
    if a.shot:
        if a.shot not in by_id:
            fail(f"unknown shot {a.shot}")
        for kv in a.field:
            k, _, v = kv.partition("=")
            by_id[a.shot][k.strip()] = _parse_value(v)
        changed.append(a.shot)
    # keep the tiling consistent when a boundary moved
    b["shots"].sort(key=lambda s: s["t0"])
    for k in range(len(b["shots"]) - 1):
        nxt = b["shots"][k + 1]
        if abs(b["shots"][k]["t1"] - nxt["t0"]) > 1e-6:
            b["shots"][k]["t1"] = nxt["t0"]
    problems: list[str] = []
    plates = {x["plate"] for x in b.get("plates", [])}
    for s in b["shots"]:
        check_shot(s, plates, problems)
    if problems:
        fail("refused: fix these and resend", problems=problems)
    words, _ = words_of(p)
    for s in b["shots"]:     # lines follow the times
        s["lines"] = sorted({w["line"] for w in words if s["t0"] - 1e-6 <= w["t0"] < s["t1"]})
    for x in b.get("plates", []):
        x["used_by"] = [s["id"] for s in b["shots"] if s.get("plate") == x["plate"]]
    write_json(board_path(p), b)
    return {"changed": changed, "hash": board_hash(b)}


# ============================================================================ audit

def audit(p: Project) -> dict:
    b = load_board(p)
    bm = p.load("analysis/beats.json")
    beats = np.array(bm["beats"])
    impacts = np.array([h["t"] for h in (p.load("analysis/hits.json", required=False) or {}).get("hits", [])])
    words, lines = words_of(p)
    shots = sorted(b["shots"], key=lambda s: s["t0"])
    dur = bm["duration"]
    story = is_story(p)
    fails: dict[str, list] = {k: [] for k in ("tile", "cuts", "words_typed", "graphics", "story", "lead_share",
                                              "motion_budget", "clip_windows", "plates_unique", "banned", "treatments",
                                              "spots", "todo")}
    warns: list[str] = []

    # tile
    if abs(shots[0]["t0"]) > 1e-3:
        fails["tile"].append(f"first shot starts at {shots[0]['t0']}")
    if abs(shots[-1]["t1"] - dur) > 0.05:
        fails["tile"].append(f"last shot ends at {shots[-1]['t1']}, the song at {dur}")
    for a_, b_ in zip(shots, shots[1:]):
        if abs(a_["t1"] - b_["t0"]) > 1e-3:
            fails["tile"].append(f"{a_['id']}→{b_['id']}: {'gap' if b_['t0'] > a_['t1'] else 'overlap'} "
                                 f"{a_['t1']:.3f}/{b_['t0']:.3f}")
    # cuts on beats (or a declared hit)
    for s in shots[1:]:
        d = float(np.min(np.abs(beats - s["t0"])))
        on_impact = len(impacts) and float(np.min(np.abs(impacts - s["t0"]))) <= 0.03
        if d > 0.03 and not on_impact and not (s.get("hit") is not None and abs(s["hit"] - s["t0"]) < 1e-3):
            near = float(beats[np.argmin(np.abs(beats - s["t0"]))])
            fails["cuts"].append(f"{s['id']} cut {s['t0']:.3f} is {d * 1000:.0f} ms off the beat (nearest {near:.3f})")
    # every sung word typed (a lyric film; a story film types no lyrics)
    default = b.get("default_type")
    lyric_off = story or (p.get("look.lyrics") or {}).get("mode") == "off"
    relies = 0
    for s in shots if not story else []:
        typed = {t["line"] for t in s.get("type") or [] if t.get("mode") != "none"}
        for ln in s.get("lines", []):
            if ln not in typed:
                if default or lyric_off:
                    relies += 1
                else:
                    fails["words_typed"].append(f"{s['id']}: line {ln} is sung here but not typed")
    # one explaining graphic per lyric line (a lyric film)
    density = p.get("look.density", "budgeted")
    explained = {d.get("line") for s in shots for d in s.get("devices") or [] if d.get("line") is not None}
    missing = [l["line"] for l in lines if l.get("sung") and l["line"] not in explained] if not story else []
    if missing:
        (warns.append if density == "sparse" else fails["graphics"].append)(
            f"lines without an explaining graphic: {missing[:20]}{' …' if len(missing) > 20 else ''}")
    kinds = [d.get("kind") for s in shots for d in s.get("devices") or [] if d.get("line") is not None]
    if kinds and len(set(kinds)) < 6 and density != "sparse":
        warns.append(f"only {len(set(kinds))} kinds of explaining graphic (use at least six)")
    # a story film: every chapter carries its story beat
    if story:
        if not b.get("chapters"):
            fails["story"].append("a story film needs board.chapters, each with a beat (what happens)")
        for ch in b.get("chapters") or []:
            if not ch.get("beat") or PLACEHOLDER.search(str(ch["beat"])):
                fails["story"].append(f"chapter {ch.get('name')}: no story beat")
    # lead share
    if p.get("lead"):
        on = sum(s["t1"] - s["t0"] for s in shots if s.get("lead_on_screen"))
        share = on / dur
        target = float(p.get("board.lead_min", 0.7))
        if share < target:
            fails["lead_share"].append(f"lead on screen {share:.0%} < {target:.0%}: convert prop inserts, don't relabel")
        elif share > 0.85:
            warns.append(f"lead on screen {share:.0%}: leave room for inserts")
        bar = float(np.median(np.diff(bm["downbeats"])))
        run_t, gap = 0.0, 4 if story else 2       # a story film cuts away to its other characters
        for s in shots:
            run_t = 0.0 if s.get("lead_on_screen") else run_t + (s["t1"] - s["t0"])
            if run_t > gap * bar + 0.05:
                warns.append(f"{s['id']}: more than {gap} bars without the lead")
                run_t = -1e9
    # motion budget + windows
    moving = [s for s in shots if s.get("motion_tier") in ("motion", "sung")]
    secs = sum(s["t1"] - s["t0"] for s in moving)
    cap_s, cap_n = p.get("budget.motion_s"), p.get("board.max_clips")
    if cap_s and secs > cap_s:
        fails["motion_budget"].append(f"{secs:.0f} s of motion/sung shots > budget {cap_s} s: demote the weakest to plate3d")
    if cap_n and len(moving) > cap_n:
        fails["motion_budget"].append(f"{len(moving)} clips > {cap_n}")
    gaps = sorted(w["t1"] for w in words)
    for s in moving:
        L = s["t1"] - s["t0"]
        if s["motion_tier"] == "sung":
            if L > 8 + 1e-3:
                fails["clip_windows"].append(f"{s['id']}: a sung shot of {L:.1f} s; one window covers at most 8 s: split it")
            inside = [w for w in words if w["t0"] < s["t0"] < w["t1"]]
            if inside:
                fails["clip_windows"].append(f"{s['id']}: the window starts inside the word '{inside[0]['w']}'")
        elif L > 12.0 + 1e-3:
            fails["clip_windows"].append(f"{s['id']}: a motion shot of {L:.1f} s (clips run 4-12 s): split it")
    # plates unique, start frames distinct
    use: dict[str, list] = {}
    for s in shots:
        if s.get("plate"):
            use.setdefault(s["plate"], []).append(s)
    for plate, ss in use.items():
        if len(ss) > 1:
            moments = {s.get("moment") for s in ss}
            if None in moments or len(moments) > 1:
                fails["plates_unique"].append(f"plate {plate} on {', '.join(s['id'] for s in ss)} "
                                              "(one image per shot, unless one continuous moment: set the same 'moment')")
    starts: dict[str, list] = {}
    for c in sorted(p.path("clips").glob("*.json")):
        cj = json.loads(c.read_text())
        declined = cj.get("takes") and all(t.get("status") == "declined" for t in cj["takes"])
        if cj.get("start") and not declined:   # a clip only ever declined is over on that service; its frame is free
            starts.setdefault(cj["start"], []).append(cj.get("alt_of") or cj["id"])   # A/B takes count once
    for st, ids in starts.items():
        ids = sorted(set(ids))
        if len(ids) > 1:
            fails["plates_unique"].append(f"clips {', '.join(ids)} start from the same frame {st}")
    # banned words, everywhere
    banned = [w.lower() for w in p.get("banned", []) or []]
    if banned:
        blob = json.dumps(b, ensure_ascii=False).lower()
        for w in banned:
            if re.search(rf"\b{re.escape(w)}\b", blob):
                fails["banned"].append(f"banned word '{w}' appears in the board")
    # spot colours: black and white plus at most look.max_spots hues per shot; a chapter over it is a warning
    max_spots = int(p.get("look.max_spots", 2))
    pgrade = {x["plate"]: x.get("grade") for x in b.get("plates", [])}
    for s in shots:
        g = s.get("grade") or pgrade.get(s.get("plate")) or {}
        if len(g.get("keep") or []) > max_spots:
            fails["spots"].append(f"{s['id']}: {len(g['keep'])} spot colours ({', '.join(g['keep'])}) > {max_spots}")
    for ch in b.get("chapters") or []:
        hues = {h for s in shots if ch.get("t0", 0) - 1e-3 <= s["t0"] < ch.get("t1", 0) - 1e-3
                for h in ((s.get("grade") or pgrade.get(s.get("plate")) or {}).get("keep") or [])}
        if len(hues) > max_spots:
            warns.append(f"chapter {ch.get('name')}: {len(hues)} spot colours ({', '.join(sorted(hues))}) > {max_spots}")
    # treatments
    prev = None
    for s in shots:
        if s.get("motion_tier") == "plate3d":
            if not s.get("treatment"):
                fails["treatments"].append(f"{s['id']}: a 2.5D shot needs a treatment (a still with a slow zoom is not a shot)")
            elif prev is not None and s["treatment"] == prev:
                fails["treatments"].append(f"{s['id']}: treatment '{s['treatment']}' twice in a row")
            prev = s.get("treatment")
        else:
            prev = None
    # to do
    for s in shots:
        for f in CREATIVE:
            v = s.get(f)
            if f == "plate":
                if not v and s.get("motion_tier") not in ("design",):
                    fails["todo"].append(f"{s['id']}: no plate (null only for pure motion design: motion_tier 'design')")
            elif v in (None, "", "TODO") or (isinstance(v, str) and PLACEHOLDER.search(v)):
                fails["todo"].append(f"{s['id']}: {f} is not written")
    for f in ("treatment", "device"):
        if not b.get(f) or b.get(f) == "TODO":
            fails["todo"].append(f"board.{f} is not written")
    # warnings
    for s in shots:
        if s.get("motion_tier") == "sung":
            pr = next((x["prompt"] for x in b.get("plates", []) if x["plate"] == s.get("plate")), "")
            if re.search(r"(microphone|mic|hand|hair)[^.]{0,40}(mouth|lips)", pr, re.I):
                warns.append(f"{s['id']}: something in front of the mouth on a sung plate")
    trans = [s.get("transition_in", "cut") for s in shots]
    for k in range(1, len(trans)):
        if trans[k] != "cut" and trans[k] == trans[k - 1]:
            warns.append(f"{shots[k]['id']}: transition '{trans[k]}' twice in a row")
    for x in b.get("plates", []):
        if not x.get("used_by"):
            warns.append(f"plate {x['plate']} is used by no shot")
    clips_todo = [f"sf.py clips new --project {p.root} --shot {s['id']} --kind {s['motion_tier']}"
                  for s in moving if not (s.get("clip") and p.path("clips", f"{s['clip']}.json").exists())]
    ok = not any(fails.values())
    res = {"ok": ok, "hash": board_hash(b), "shots": len(shots),
           "fails": {k: v for k, v in fails.items() if v}, "warnings": warns,
           "stats": {"film": "story" if story else "lyric",
                     "mean_shot_s": round(dur / len(shots), 2), "motion_s": round(secs, 1), "clips": len(moving),
                     "lead_share": round(sum(s["t1"] - s["t0"] for s in shots if s.get("lead_on_screen")) / dur, 3),
                     "lines_relying_on_default_type": relies},
           "clips_to_make": clips_todo[:40]}
    write_json(p.path("board", "audit.json"), res)
    return res


# ============================================================================ the board sheet

def sheet(p: Project, pages: str = "all") -> dict:
    from PIL import Image, ImageDraw, ImageFont
    b = load_board(p)
    shots = sorted(b["shots"], key=lambda s: s["t0"])
    words, lines = words_of(p)
    line_text = {l["line"]: l["text"] for l in lines}
    picks = read_json(p.path("plates", "picks.json"), {}) or {}
    flags = set(read_json(p.path("plates", "flags.json"), []) or [])
    story = is_story(p)
    plates = {x["plate"]: x for x in b.get("plates", [])}
    W, H = 1600, 2260
    cols, rows = 3, 4
    pad, head = 28, 120
    cw, ch = (W - pad * (cols + 1)) // cols, (H - head - pad * (rows + 1)) // rows
    f_id, f_txt, f_small, f_head = _font(26, bold=True), _font(20), _font(17), _font(40, bold=True)
    out = p.path("board", "sheet")
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("page-*.jpg"):
        old.unlink()
    imgs = [_cover(p, b, W, H, f_head, f_txt, f_small)]
    per = cols * rows
    for pg in range(0, len(shots), per):
        im = Image.new("RGB", (W, H), (245, 243, 238))
        d = ImageDraw.Draw(im)
        d.text((pad, 36), f"{p.data.get('title')} · board · {pg // per + 1}/{(len(shots) + per - 1) // per}",
               font=f_head, fill=(30, 30, 30))
        for k, s in enumerate(shots[pg: pg + per]):
            x = pad + (k % cols) * (cw + pad)
            y = head + pad + (k // cols) * (ch + pad)
            d.rectangle([x, y, x + cw, y + ch], fill=(255, 255, 255), outline=(200, 200, 200))
            fh = int(cw * 9 / 16)
            pk = picks.get(s.get("plate") or "", {})
            src = p.path(pk["file"]) if pk.get("file") else None
            graded = p.path("plates", "graded", s.get("plate") or "-", f"{pk.get('cand')}.jpg")
            if src and graded.exists():          # show the look, not the colour plate
                src = graded
            if src and src.exists():
                th = Image.open(src).convert("RGB")
                th.thumbnail((cw, fh))
                im.paste(th, (x + (cw - th.width) // 2, y))
            else:
                d.rectangle([x, y, x + cw, y + fh], fill=(40, 40, 44))
                pr = plates.get(s.get("plate") or "", {}).get("prompt", "") or s.get("action", "")
                _wrap(d, pr[:260], (x + 12, y + 12), cw - 24, f_small, (200, 200, 200), max_lines=9)
            label, chips = _grade_label(s, plates)
            if label:
                tw = int(d.textlength(label, font=f_small)) + 20 + 22 * len(chips)
                d.rectangle([x + 8, y + fh - 38, x + 8 + tw, y + fh - 8], fill=(15, 15, 15))
                for i, rgb in enumerate(chips):
                    d.rectangle([x + 16 + 22 * i, y + fh - 31, x + 32 + 22 * i, y + fh - 15], fill=rgb)
                d.text((x + 18 + 22 * len(chips), y + fh - 33), label, font=f_small, fill=(235, 235, 235))
            if s.get("plate") in flags:
                d.rectangle([x + cw - 92, y + 8, x + cw - 8, y + 40], fill=(200, 40, 40))
                d.text((x + cw - 84, y + 11), "FACE?", font=f_small, fill=(255, 255, 255))
            ty = y + fh + 8
            d.text((x + 10, ty), f"{s['id']}  {s['t0']:.2f}–{s['t1']:.2f}  {s.get('framing', '')}  {s.get('motion_tier', '')}",
                   font=f_id, fill=(20, 20, 20))
            ty += 34
            lyr = "" if story else " / ".join(line_text.get(ln, "") for ln in s.get("lines", []))
            ty = _wrap(d, f"♪ {lyr}" if lyr else f"[{s.get('section')}]", (x + 10, ty), cw - 20, f_txt, (90, 60, 140), 2)
            ty = _wrap(d, s.get("action", ""), (x + 10, ty + 4), cw - 20, f_small, (40, 40, 40), 3)
            dev = next((dv for dv in s.get("devices") or [] if dv.get("line") is not None), None)
            if s.get("cuts"):
                plan = " | ".join(f"{c['framing']} {c['beats']}b" for c in s["cuts"])
                _wrap(d, f"cuts: {plan}", (x + 10, ty + 4), cw - 20, f_small, (180, 80, 40), 2)
            elif story and s.get("camera"):
                _wrap(d, f"camera: {s['camera']}", (x + 10, ty + 4), cw - 20, f_small, (180, 80, 40), 2)
            elif dev:
                what = (dev.get("params") or {}).get("what") or dev.get("what") or json.dumps(dev.get("params", {}))[:80]
                _wrap(d, f"▣ {dev.get('kind')}: {what}",
                      (x + 10, ty + 4), cw - 20, f_small, (180, 80, 40), 2)
        imgs.append(im)
    sel = range(len(imgs)) if pages == "all" else [int(x) for x in pages.split(",")]
    files = []
    for k in sel:
        f = out / f"page-{k:02d}.jpg"
        imgs[k].save(f, quality=88)
        files.append(str(f))
    imgs[0].save(p.path("board", "board.pdf"), save_all=True, append_images=imgs[1:], resolution=150)
    return {"pages": files, "pdf": str(p.path("board", "board.pdf"))}


def _cover(p, b, W, H, f_head, f_txt, f_small):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), (245, 243, 238))
    d = ImageDraw.Draw(im)
    d.text((60, 60), p.data.get("title", ""), font=f_head, fill=(20, 20, 20))
    y = _wrap(d, "Treatment: " + str(b.get("treatment", "")), (60, 140), W - 120, f_txt, (30, 30, 30), 14)
    y = _wrap(d, "Through-line device: " + str(b.get("device", "")), (60, y + 20), W - 120, f_txt, (30, 30, 30), 8)
    bm = p.load("analysis/beats.json")
    y += 40
    d.text((60, y), "Chapter map", font=f_txt, fill=(20, 20, 20))
    y += 40
    chapters = b.get("chapters") or [{"name": s["name"], "t0": s["t0"], "t1": s["t1"]} for s in bm["sections"]]
    total = bm["duration"]
    plates = {x["plate"]: x for x in b.get("plates", [])}
    for c in chapters:
        x0 = 60 + int((W - 120) * c["t0"] / total)
        x1 = 60 + int((W - 120) * c["t1"] / total)
        inside = [s for s in b.get("shots", []) if c["t0"] - 1e-3 <= s["t0"] < c["t1"] - 1e-3]
        chips = list(dict.fromkeys(rgb for s in inside for rgb in _grade_label(s, plates)[1]))
        d.rectangle([x0, y, max(x0 + 2, x1 - 2), y + 40], fill=_hex(c.get("accent")) or (90, 90, 100))
        for i, rgb in enumerate(chips):
            w = max(1, (x1 - 2 - x0) // len(chips))
            d.rectangle([x0 + i * w, y + 26, x0 + (i + 1) * w, y + 40], fill=rgb)
        y2 = y + 50
        d.text((x0, y2 + (chapters.index(c) % 3) * 22), c["name"][:18], font=f_small, fill=(40, 40, 40))
    y += 140
    for c in chapters:
        what = f"{c['beat']} ({c.get('set', '')})" if c.get("beat") else f"{c.get('set', '')} {c.get('light', '')}"
        y = _wrap(d, f"{c['t0']:6.1f}–{c['t1']:6.1f}  {c['name']}: {what}", (60, y), W - 120, f_small, (50, 50, 50), 3)
    return im


SPOT_RGB = {"red": (215, 20, 40), "yellow": (240, 196, 40), "blue": (40, 110, 235)}


def _grade_label(s: dict, plates: dict) -> tuple[str, list]:
    """'B&W + red' and its colour chips, from the shot's grade or its plate's."""
    g = s.get("grade") or (plates.get(s.get("plate") or "") or {}).get("grade") or {}
    mode, keep = g.get("mode"), [k for k in g.get("keep") or [] if k in SPOT_RGB]
    if g.get("white"):
        return "B&W + glowing white", [(250, 250, 250)]
    if mode == "negative":
        return "negative", [(250, 250, 250)]
    if mode == "bw" or (mode == "spot" and not keep):
        return "B&W", []
    if mode == "spot":
        return "B&W + " + " + ".join(keep), [SPOT_RGB[k] for k in keep]
    if mode == "faded":
        return "faded colour", [(150, 140, 120)]
    if mode == "native":
        return "ungraded", []
    return "", []


def _hex(h):
    if not h or not isinstance(h, str) or not h.startswith("#") or len(h) != 7:
        return None
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _wrap(d, text, xy, width, font, fill, max_lines=3) -> int:
    x, y = xy
    words, line, n = str(text).split(), "", 0
    for w in words:
        test = (line + " " + w).strip()
        if d.textlength(test, font=font) > width and line:
            d.text((x, y), line, font=font, fill=fill)
            y += int(font.size * 1.25)
            n += 1
            line = w
            if n >= max_lines:
                return y
        else:
            line = test
    if line and n < max_lines:
        d.text((x, y), line, font=font, fill=fill)
        y += int(font.size * 1.25)
    return y


def _font(size: int, bold: bool = False):
    from PIL import ImageFont
    cands = (["/System/Library/Fonts/Supplemental/Arial Bold.ttf"] if bold else []) + [
        "/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for f in cands:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def cmd_board(a) -> None:
    p = Project(a.project)
    if a.what == "draft":
        emit({"ok": True, **draft(p, a.force), "next": "write treatment/device/plates/shots with `board set`, then `board audit`"})
    elif a.what == "set":
        emit({"ok": True, **cmd_set(p, a)})
    elif a.what == "audit":
        emit(audit(p))
    elif a.what == "sheet":
        emit({"ok": True, **sheet(p, a.pages)})
    elif a.what == "hash":
        emit({"ok": True, "hash": board_hash(load_board(p))})
    elif a.what == "show":
        b = load_board(p)
        emit({"ok": True, "treatment": b.get("treatment"), "device": b.get("device"), "plates": len(b.get("plates", [])),
              "table": [f"{s['id']} {s['t0']:7.2f}-{s['t1']:7.2f} {s['section'][:14]:<14} {str(s.get('framing')):<6} "
                        f"{str(s.get('motion_tier')):<8} {s.get('plate') or '-':<18} L{s.get('lines')}" for s in b["shots"]]})
