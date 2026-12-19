"""edit: the edit list. Every shot resolved to what plays at each song time (roadmap.md, "The edit list").

    sf.py edit build --project P        edit/edl.json from the board, the picks and the delivered takes

Derived data, never edited by hand: re-run after any board, pick or take change (`sf render` refuses an edit list
older than the board). One entry per shot, covering every frame:

    {id, t0, t1, source: take|plate|still|design, file, clip_t0, speed, hold, take_s, grade, treatment, hit, adjust,
     devices, chapter}

- A take plays from `clip_t0` at `speed`; when it runs out it slows, at most to 0.8x, then holds its last frame.
- `hit` is the song time a slam, a still or a take's lettering lands on: the strongest impact inside the shot, else its
  first downbeat.
- With project.json edit.style "comic" it also writes edit/pages.json, the comic book's pages and camera plan (comic.py).
- Per-shot fixes the edit needs (a take's in-point, an exposure lift, its sound's level or tuning, playing it backwards)
  live in project.json `edit.shots` {shot: {clip_t0, speed, gain, lift, sound_db, sound_cents, reverse}}, not on the
  board, so they never move the board's hash. The sound keys reach the entry as `sound` (sfx.py). A reversed take plays
  from its last frame, `clip_t0` counted from that end, picture and sound alike; check it has nothing that falls,
  pours or rises (rain, smoke) before reversing it.
Sung shots (lip sync chains, covers) are specified in roadmap.md and not resolved here yet: building fails on one.
"""
from __future__ import annotations

from common import Project, emit, fail, ffprobe, now, sha, write_json

MIN_SPEED = 0.8                    # a take slows at most this much before it holds its last frame
HIT_MIN = 0.3                      # an impact this strong can carry a slam
CHAPTER_TOL = 0.02                 # chapter bounds are written to 0.01 s, shot starts to 0.0001 s


def _take(p: Project, clip_id: str) -> dict:
    c = p.load(f"clips/{clip_id}.json")
    takes = [t for t in c.get("takes") or [] if t.get("status") == "delivered"]
    if not takes:
        fail(f"clip {clip_id} has no delivered take")
    t = takes[-1]
    probe = ffprobe(p.path(t["file"]))
    v = next(s for s in probe["streams"] if s.get("codec_type") == "video")
    num, den = (int(x) for x in v["r_frame_rate"].split("/"))
    return {"file": t["file"], "take_s": float(probe["format"]["duration"]), "fps": num / den,
            "size": [int(v["width"]), int(v["height"])]}


def _hit(t0: float, t1: float, hits: list, downbeats: list) -> tuple[float, str]:
    inside = [h for h in hits if t0 - 1e-3 <= h["t"] < t1 - 0.25 and h.get("score", 0) >= HIT_MIN]
    if inside:
        return max(inside, key=lambda h: h["score"])["t"], "H"
    db = [d for d in downbeats if t0 - 1e-3 <= d < t1 - 0.25]
    return (db[0], "B") if db else (t0, "F")


def build(p: Project) -> dict:
    b = p.load("board/shots.json")
    picks = p.load("plates/picks.json")
    hits = (p.load("analysis/hits.json") or {}).get("hits") or []
    downbeats = (p.load("analysis/beats.json") or {}).get("downbeats") or []
    over = p.get("edit.shots") or {}
    pgrade = {x["plate"]: x.get("grade") for x in b.get("plates", [])}
    chapters = b.get("chapters") or []
    shots, problems = b["shots"], []
    dur = float(b.get("duration") or p.data.get("duration"))
    for k, s in enumerate(shots):
        end = shots[k + 1]["t0"] if k + 1 < len(shots) else dur
        if abs(s.get("t1", end) - end) > 1e-3:
            problems.append(f"{s['id']}: ends at {s.get('t1')} but the next shot starts at {end}")
    if shots and shots[0]["t0"] > 1e-3:
        problems.append(f"the first shot starts at {shots[0]['t0']}, not 0")
    edl = []
    for k, s in enumerate(shots):
        t0, t1 = float(s["t0"]), float(shots[k + 1]["t0"] if k + 1 < len(shots) else dur)
        o = over.get(s["id"]) or {}
        e = {"id": s["id"], "t0": round(t0, 4), "t1": round(t1, 4), "tier": s["motion_tier"],
             "grade": s.get("grade") or pgrade.get(s.get("plate")) or {"mode": "bw", "keep": []},
             "treatment": s.get("treatment"), "devices": s.get("devices") or [],
             "adjust": {k2: o[k2] for k2 in ("gain", "lift") if k2 in o},
             "chapter": next((c["name"] for c in chapters if c.get("t0", 0) - CHAPTER_TOL <= t0 < c.get("t1", 0) - CHAPTER_TOL),
                             None)}
        if any(k2 in o for k2 in ("sound_db", "sound_cents")):
            e["sound"] = {k2: o[k2] for k2 in ("sound_db", "sound_cents") if k2 in o}
        if o.get("reverse"):
            e["reverse"] = True
        tier = s["motion_tier"]
        if tier == "sung":
            problems.append(f"{s['id']}: sung shots are not resolved yet (roadmap.md, the edit list)")
            continue
        if tier == "motion":
            if not s.get("clip"):
                problems.append(f"{s['id']}: a motion shot with no clip")
                continue
            try:
                tk = _take(p, s["clip"])
            except Exception as err:  # noqa: BLE001 - collect every problem, then fail once
                problems.append(f"{s['id']}: {err}")
                continue
            clip_t0 = float(o.get("clip_t0", 0.0))
            left = max(tk["take_s"] - clip_t0, 1e-3)
            speed = float(o.get("speed") or (1.0 if left >= t1 - t0 else max(MIN_SPEED, left / (t1 - t0))))
            hit, key = _hit(t0, t1, hits, downbeats)
            e.update({"source": "take", "clip": s["clip"], "file": tk["file"], "clip_t0": clip_t0, "speed": round(speed, 4),
                      "hold": left / speed < (t1 - t0) - 1 / p.fps, "take_s": round(tk["take_s"], 4),
                      "take_fps": tk["fps"], "take_size": tk["size"], "hit": round(hit, 4), "hit_key": key})
        elif tier in ("plate3d", "still"):
            pk = picks.get(s.get("plate") or "")
            if not pk:
                problems.append(f"{s['id']}: plate {s.get('plate')} has no pick")
                continue
            hit, key = _hit(t0, t1, hits, downbeats)
            e.update({"source": "plate" if tier == "plate3d" else "still", "plate": s["plate"], "file": pk["file"],
                      "hit": round(hit, 4), "hit_key": key})
        elif tier == "design":
            e.update({"source": "design", "file": None})
        else:
            problems.append(f"{s['id']}: unknown motion tier {tier!r}")
            continue
        edl.append(e)
    if problems:
        fail(f"{len(problems)} shots can't be resolved", problems=problems)
    return {"version": 1, "built": now(), "board": sha((p.path("board/shots.json")).read_bytes()), "fps": p.fps,
            "size": list(p.size), "duration": dur, "shots": edl}


def cmd_edit(a) -> None:
    p = Project(a.project)
    if a.what == "build":
        edl = build(p)
        write_json(p.path("edit", "edl.json"), edl)
        book = None
        if (p.get("edit.style") or "cut") == "comic":
            from comic import build_book, check_templates
            bad = check_templates()
            if bad:
                fail("comic page templates are broken", problems=bad)
            book = build_book(p, edl)
            write_json(p.path("edit", "pages.json"), book)
        by = {}
        for e in edl["shots"]:
            by[e["source"]] = by.get(e["source"], 0) + 1
        emit({"ok": True, "edl": p.rel(p.path("edit", "edl.json")), "shots": len(edl["shots"]), "sources": by,
              "slowed": [e["id"] for e in edl["shots"] if e.get("speed", 1) < 1],
              "held": [e["id"] for e in edl["shots"] if e.get("hold")],
              "adjusted": {e["id"]: e["adjust"] for e in edl["shots"] if e["adjust"]},
              **({"pages": len([g for g in book["pages"] if g["kind"] == "page"]), "fillers": book["fillers"],
                  "moves": {k: sum(1 for r in book["plan"] if r["out"] == k) for k in
                            ("open", "whip", "page", "turn", "close", "cut")}} if book else {}),
              "next": "sf render --project P --draft (a quick look), then sf render --project P"})
