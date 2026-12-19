"""comic: the film as a comic book. Pages of panels, the camera flying between them (the director's v2 brief).

    project.json edit.style = "comic"  ->  `sf edit build` also writes edit/pages.json, `sf render` draws it

Each chapter is a page (a long chapter two) of panels on a 12 x 12 grid of 16:9 cells with even gutters. Story shots
are the target panels; filler panels (other candidates of this film's own plates, cropped round their detail, from
other chapters) make the page busy, as if there were more stories on it, and are never visited. The camera visits the
targets in story order, not reading order, so a move can cross several panels:

- it lands on a panel on the shot's start (the musical cut) and the panel plays: a plate with its treatment and depth,
  a take from its first frame; a target panel is a square block of cells, within 2-6 % of 16:9, so landing fills the
  frame with the panel and crops that sliver;
- on leaving, the panel freezes on the frame it reached: a whip across the page near full zoom (next to a short shot),
  a pull out to the whole page and in again (between two long shots), or a page turn (between chapters); the camera
  rests at least MIN_GAP between two moves (the director: "transition only once we spend 8+ seconds after last one"),
  so between moves it cuts straight from panel to panel and several shots play as one stretch;
- a visited panel keeps its last frame on the page; a panel not yet reached shows its first.

The book opens on the song's first hit (the cover: the album as the series, the song as the issue) and closes on the
back cover with the credit lines (project.json edit.credit). Chapter captions and lettering on chosen shots
(edit.comic.captions, edit.comic.letters) are on by default and off with false / [].

Every frame is a pure function of song time like the rest of the renderer: panel states, the camera and the page turns
come from the plan, never carried from frame to frame; fast moves are motion-blurred from sub-frames.
"""
from __future__ import annotations

import math
import zlib

import numpy as np

from common import Project, read_json

PAGE_W, PAGE_H = 3840, 2160            # page units; the page is 16:9 like the frame
GRID = 12                             # cells per side; a cell is 16:9
MARGIN = 0.04                         # page margin, each side, of the page's size
GUTTER = 0.011                        # between panels, of the page width
BORDER = 0.0042                       # ink line round a panel, of the page width
PAGE_VIEW = 1.08                      # the camera's page view shows this much of the page width
DESK = 0.08                           # desk drawn round the page layer, of the page size
LAYER = 0.75                          # page layer pixels per page unit
MAX_TARGETS = 7                       # story panels on one page; a longer chapter takes two pages
FILLER_PX = 1600                      # a filler's picture is kept at most this wide
PAPER = (196, 190, 178)               # aged newsprint under a dim lamp: not white, since every pull-out is a swing
INK = (12, 12, 12)
DESK_RGB = (17, 15, 13)
T_WHIP, T_PAGE, T_TURN = 0.42, 1.0, 1.5   # the longest transition of each kind (s), from the outgoing shot's tail
MIN_HOLD = 0.6                        # a panel plays at least this long between landing and leaving
PAGE_MIN_S = 3.0                      # both shots this long: pull out to the whole page between them; else a whip
MIN_GAP = 8.0                         # the camera rests at least this long between two moves (s); between them it cuts
MOVES = ("open", "whip", "page", "turn", "close")
CROPS = ((None, 1.0), (0.3, 1.35), (0.7, 1.6))   # a filler's crop: (anchor x, None = its detail; zoom), more variety
OPEN_S = 1.0                          # the cover opens on the first hit and lands on the first panel this much later
KICK, KICK_DECAY = 0.03, 0.08         # the camera lands a little inside the panel and settles (s)
FADE_IN, FADE_OUT = 1.2, 1.6
SHUTTER = 0.5                         # motion blur over half the frame interval (a 180-degree shutter)
BLUR_STEP, BLUR_MAX = 5.0, 24         # a sub-frame for every 5 px the page moves on screen in that time, at most 24
TYPEWRITER = "/System/Library/Fonts/Supplemental/AmericanTypewriter.ttc"
LETTERING = "/System/Library/Fonts/Supplemental/Impact.ttf"

# Page layouts, (x, y, w, h, kind) in cells; T is a story panel (always square, so near 16:9), F a filler.
TEMPLATES = {
    3: [[(0, 0, 8, 8, "T"), (8, 0, 4, 4, "T"), (8, 4, 4, 4, "T"), (0, 8, 4, 4, "F"), (4, 8, 4, 4, "F"), (8, 8, 4, 4, "F")],
        [(0, 0, 12, 2, "F"), (0, 2, 6, 6, "T"), (6, 2, 6, 6, "T"), (0, 8, 4, 4, "F"), (4, 8, 4, 4, "T"), (8, 8, 4, 4, "F")]],
    4: [[(0, 0, 8, 8, "T"), (8, 0, 4, 4, "T"), (8, 4, 4, 4, "T"), (0, 8, 4, 4, "F"), (4, 8, 4, 4, "T"), (8, 8, 4, 4, "F")],
        [(0, 0, 6, 6, "T"), (6, 0, 6, 3, "F"), (6, 3, 3, 3, "T"), (9, 3, 3, 3, "F"), (0, 6, 4, 4, "T"), (0, 10, 4, 2, "F"),
         (4, 6, 6, 6, "T"), (10, 6, 2, 6, "F")]],
    5: [[(0, 0, 6, 6, "T"), (6, 0, 3, 3, "T"), (9, 0, 3, 3, "F"), (6, 3, 3, 3, "F"), (9, 3, 3, 3, "T"), (0, 6, 4, 4, "T"),
         (0, 10, 4, 2, "F"), (4, 6, 6, 6, "T"), (10, 6, 2, 6, "F")],
        [(0, 0, 4, 4, "T"), (4, 0, 4, 4, "T"), (8, 0, 4, 4, "T"), (0, 4, 12, 2, "F"), (0, 6, 6, 6, "T"), (6, 6, 6, 6, "T")]],
    6: [[(0, 0, 6, 6, "T"), (6, 0, 3, 3, "T"), (9, 0, 3, 3, "T"), (6, 3, 6, 3, "F"), (0, 6, 3, 3, "T"), (3, 6, 3, 3, "T"),
         (0, 9, 6, 3, "F"), (6, 6, 6, 6, "T")],
        [(0, 0, 4, 4, "T"), (4, 0, 4, 4, "T"), (8, 0, 4, 4, "T"), (0, 4, 4, 4, "T"), (4, 4, 4, 4, "F"), (8, 4, 4, 4, "T"),
         (0, 8, 6, 4, "F"), (6, 8, 4, 4, "T"), (10, 8, 2, 4, "F")]],
    7: [[(0, 0, 6, 6, "T"), (6, 0, 3, 3, "T"), (9, 0, 3, 3, "T"), (6, 3, 3, 3, "T"), (9, 3, 3, 3, "F"), (0, 6, 4, 4, "T"),
         (4, 6, 4, 4, "T"), (8, 6, 4, 4, "T"), (0, 10, 12, 2, "F")],
        [(0, 0, 12, 2, "F"), (0, 2, 4, 4, "T"), (4, 2, 4, 4, "T"), (8, 2, 4, 4, "T"), (0, 6, 3, 3, "T"), (3, 6, 3, 3, "T"),
         (6, 6, 6, 6, "T"), (0, 9, 3, 3, "T"), (3, 9, 3, 3, "F")]],
}


def ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * x * (x * (6 * x - 15) + 10)


def check_templates() -> list:
    """Every template tiles the 12 x 12 grid exactly once; story panels are square."""
    bad = []
    for n, variants in TEMPLATES.items():
        for v, cells in enumerate(variants):
            grid = np.zeros((GRID, GRID), int)
            for x, y, w, h, kind in cells:
                grid[y:y + h, x:x + w] += 1
                if kind == "T" and w != h:
                    bad.append(f"{n}/{v}: story panel {x},{y} is {w}x{h}")
            if (grid != 1).any() or sum(c[4] == "T" for c in cells) != n:
                bad.append(f"{n}/{v}: does not tile the page with {n} story panels")
    return bad


# ----------------------------------------------------------------------------- the book (derived in `edit build`)

def _block(x, y, w, h) -> list:
    mx, my = MARGIN * PAGE_W, MARGIN * PAGE_H
    cw, ch, g = (PAGE_W - 2 * mx) / GRID, (PAGE_H - 2 * my) / GRID, GUTTER * PAGE_W
    return [int(round(mx + x * cw + g / 2)), int(round(my + y * ch + g / 2)), int(round(w * cw - g)),
            int(round(h * ch - g))]


def _filler_pool(p: Project, edl: dict) -> list:
    """Other candidates of this film's plates: the plates in edit.comic.filler_plates when it is set (atmosphere, not
    the story's turns: a filler on page 2 must not show how the film ends), else any plate the lead is not on (an early
    candidate can carry an old face style) and not in edit.comic.filler_skip."""
    import os
    board = p.load("board/shots.json")
    picks = read_json(p.path("plates", "picks.json"), {}) or {}
    cfg = p.get("edit.comic") or {}
    allow, skip = cfg.get("filler_plates"), set(cfg.get("filler_skip") or [])
    entry = {e["id"]: e for e in edl["shots"]}
    pool = []
    for s in board["shots"]:
        key = s.get("plate")
        if not key or s["id"] not in entry:
            continue
        if (key not in allow) if allow else (key in skip or s.get("lead_on_screen")):
            continue
        d = p.path("plates", "cands", key)
        if not d.exists():
            continue
        pick = os.path.basename((picks.get(key) or {}).get("file", ""))
        for f in sorted(d.iterdir()):
            if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and f.name != pick:
                pool.append({"file": p.rel(f), "plate": key, "chapter": entry[s["id"]].get("chapter"),
                             "grade": entry[s["id"]].get("grade")})
    return pool


def _assign(slots: list, shots: list) -> list:
    """Biggest panels to the shots that carry most (a take, a long shot); then, among panels of one size, the order
    that makes the camera travel furthest between consecutive shots."""
    import itertools
    weight = {e["id"]: (e["t1"] - e["t0"]) + 2.5 * (e["source"] == "take") for e in shots}
    order = sorted(range(len(slots)), key=lambda i: -slots[i][2] * slots[i][3])
    ranked = sorted(shots, key=lambda e: (-weight[e["id"]], e["t0"]))
    got = {ranked[r]["id"]: order[r] for r in range(len(ranked))}
    seq = [e["id"] for e in shots]

    def travel(g):
        c = [(slots[g[s]][0] + slots[g[s]][2] / 2, slots[g[s]][1] + slots[g[s]][3] / 2) for s in seq]
        return sum(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(c, c[1:]))
    sizes = {}
    for sid, i in got.items():
        sizes.setdefault(slots[i][2] * slots[i][3], []).append(sid)
    for group in sizes.values():
        if 1 < len(group) <= 6:
            idx = [got[s] for s in group]
            best = max(itertools.permutations(idx), key=lambda perm: travel({**got, **dict(zip(group, perm))}))
            got.update(dict(zip(group, best)))
    return [got[e["id"]] for e in shots]


def _page(pid: str, chapter: str, mine: list, variant: int, pool: list, used: set) -> dict:
    n = len(mine)
    tpl = TEMPLATES[min(max(n, 3), MAX_TARGETS)]
    cells = list(tpl[variant % len(tpl)])
    tslots = [c for c in cells if c[4] == "T"]
    while len(tslots) > n:                              # spare story slots become fillers, smallest first
        spare = min(tslots, key=lambda c: c[2] * c[3])
        tslots.remove(spare)
        cells[cells.index(spare)] = spare[:4] + ("F",)
    rects = [_block(*c[:4]) for c in tslots]
    where = _assign(rects, mine)
    panels = [{"id": f"{pid}-{e['id']}", "kind": "target", "shot": e["id"], "rect": rects[where[k]]}
              for k, e in enumerate(mine)]
    others = [(x, v) for v in range(len(CROPS)) for x in pool if x["chapter"] != chapter] or \
             [(x, v) for v in range(len(CROPS)) for x in pool]
    h = zlib.crc32(pid.encode())
    for j, c in enumerate(c for c in cells if c[4] == "F"):
        if not others:
            break
        cand, v = next((o for o in (others[(h + 7 * j + 13 * s) % len(others)] for s in range(len(others)))
                        if (o[0]["file"], o[1]) not in used), others[(h + j) % len(others)])
        used.add((cand["file"], v))
        panels.append({"id": f"{pid}-f{j}", "kind": "filler", "shot": None, "rect": _block(*c[:4]),
                       "src": cand["file"], "plate": cand["plate"], "grade": cand["grade"], "crop": v,
                       "flip": bool((h >> j) & 1) ^ (v == 1)})
    return {"id": pid, "kind": "page", "chapter": chapter, "panels": panels}


def _plan(shots: list, pages: list, beats: list) -> list:
    """The camera's plan: one row per shot with its landing (arrive), when the camera leaves it (freeze) and how (out).
    The cover opening, the page turns and the closing are fixed by the pages; the other moves are chosen so the camera
    rests at least MIN_GAP between any two moves (as many as fit, after a take or a long shot when there is a choice),
    and everywhere else it cuts straight from panel to panel, like a film."""
    page_of, panel_of = {}, {}
    for pg in pages:
        if pg["kind"] in ("cover", "back"):
            page_of[pg["shot"]] = pg["id"]
        for pn in pg.get("panels", []):
            if pn.get("shot"):
                page_of[pn["shot"]], panel_of[pn["shot"]] = pg["id"], pn["id"]
    n = len(shots)
    must = {}
    for k in range(n - 1):
        a, b = page_of[shots[k]["id"]], page_of[shots[k + 1]["id"]]
        if a == "cover":
            must[k] = "open"
        elif b == "back":
            must[k] = "close"
        elif a != b:
            must[k] = "turn"
    arrive = []
    for k, e in enumerate(shots):
        if k == 0:
            arrive.append(0.0)
        elif must.get(k - 1) == "open":
            land = e["t0"] + OPEN_S
            beat = next((b for b in beats if b >= land - 0.02), land)
            arrive.append(min(max(beat, e["t0"]), e["t1"] - MIN_HOLD))
        else:
            arrive.append(e["t0"])

    def kind(k):
        if k in must:
            return must[k]
        e, nx = shots[k], shots[k + 1]
        return "page" if min(e["t1"] - e["t0"], nx["t1"] - nx["t0"]) >= PAGE_MIN_S else "whip"

    def window(k):
        """When the move after shot k starts (its panel freezes) and ends (the next panel lands)."""
        typ = kind(k)
        if typ == "open":
            return shots[k + 1]["t0"], arrive[k + 1]                    # the cover turns on the hit itself
        span = arrive[k + 1] - arrive[k]
        want = {"whip": min(T_WHIP, 0.24 * span), "page": max(0.5, min(T_PAGE, 0.42 * span)),
                "turn": min(T_TURN, 0.5 * span), "close": min(T_TURN, 0.5 * span)}[typ]
        return arrive[k + 1] - max(0.2, min(want, span - MIN_HOLD)), arrive[k + 1]

    def worth(k):
        e = shots[k]
        return 0.3 * (e["source"] == "take") + 0.2 * min(1.0, (e["t1"] - e["t0"]) / 4)

    chosen = dict(must)
    fixed = sorted(must)
    for left, right in zip([None] + fixed, fixed + [None]):            # between two fixed moves, the most free moves
        free = range(0 if left is None else left + 1, n - 1 if right is None else right)
        end_l = 0.0 if left is None else window(left)[1]
        start_r = math.inf if right is None else window(right)[0]
        best = {}                                                       # k -> ((moves, worth), previous move)
        for k in free:
            s0 = window(k)[0]
            opts = [((1, worth(k)), None)] if s0 - end_l >= MIN_GAP else []
            opts += [((best[j][0][0] + 1, best[j][0][1] + worth(k)), j) for j in best
                     if s0 - window(j)[1] >= MIN_GAP]
            if opts:
                best[k] = max(opts, key=lambda o: o[0])
        last = [k for k in best if start_r - window(k)[1] >= MIN_GAP]
        k = max(last, key=lambda j: best[j][0]) if last else None
        while k is not None:
            chosen[k] = kind(k)
            k = best[k][1]
    rows = []
    for k, e in enumerate(shots):
        out = None if k == n - 1 else chosen.get(k, "cut")
        frz = e["t1"] if out is None else arrive[k + 1] if out == "cut" else window(k)[0]
        rows.append({"shot": e["id"], "page": page_of[e["id"]], "panel": panel_of.get(e["id"]), "t0": e["t0"],
                     "t1": e["t1"], "arrive": round(arrive[k], 4), "freeze": round(frz, 4), "out": out})
    return rows


def build_book(p: Project, edl: dict) -> dict:
    shots = edl["shots"]
    beats = (p.load("analysis/beats.json", required=False) or {}).get("beats") or []
    pool = _filler_pool(p, edl)
    pages, used = [], set()
    if shots and shots[0]["source"] == "design":
        pages.append({"id": "cover", "kind": "cover", "shot": shots[0]["id"], "panels": []})
    body = [e for e in shots if e["source"] != "design"]
    n = 0
    for ch in dict.fromkeys(e["chapter"] for e in body):
        mine = [e for e in body if e["chapter"] == ch]
        parts = math.ceil(len(mine) / MAX_TARGETS)
        size = math.ceil(len(mine) / parts)
        for i in range(parts):
            n += 1
            pages.append(_page(f"p{n:02d}", ch, mine[i * size:(i + 1) * size], n, pool, used))
    if len(shots) > 1 and shots[-1]["source"] == "design":
        pages.append({"id": "back", "kind": "back", "shot": shots[-1]["id"], "panels": []})
    return {"version": 1, "built": edl["built"], "board": edl["board"], "page": [PAGE_W, PAGE_H], "pages": pages,
            "plan": _plan(shots, pages, beats), "fillers": len(pool)}


# ----------------------------------------------------------------------------- drawing it

def _fit(img: np.ndarray, aspect: float) -> np.ndarray:
    """The centre of a picture cropped to an aspect (a panel a little wider or narrower than the frame)."""
    h, w = img.shape[:2]
    if w / h > aspect * 1.002:
        cw = int(round(h * aspect))
        return img[:, (w - cw) // 2:(w - cw) // 2 + cw]
    if w / h < aspect / 1.002:
        ch = int(round(w / aspect))
        return img[(h - ch) // 2:(h - ch) // 2 + ch]
    return img


class ComicRenderer:
    """frame(f) -> uint8 RGB: the page under the camera at song time f / fps, every panel in its state."""

    def __init__(self, p: Project, edl: dict, book: dict, scale: float = 1.0):
        from render import LRU, Renderer
        self.p, self.edl, self.book = p, edl, book
        self.r = Renderer(p, edl, scale)
        self.r.takes.n = 3
        self.W, self.H, self.fps = self.r.W, self.r.H, edl["fps"]
        self.shots = {e["id"]: e for e in edl["shots"]}
        self.plan = book["plan"]
        self.arr = [r["arrive"] for r in self.plan]
        self.row = {r["shot"]: r for r in self.plan}
        self.prev_out = {r["shot"]: (self.plan[i - 1]["out"] if i else None) for i, r in enumerate(self.plan)}
        self.pages = {pg["id"]: pg for pg in book["pages"]}
        self.panel = {pn["id"]: pn for pg in book["pages"] for pn in pg.get("panels", [])}
        cfg = p.get("edit.comic") or {}
        self.captions = cfg.get("captions", True)
        self.letters = {x["shot"]: x for x in cfg.get("letters") or []}
        self.series = cfg.get("series") or ""
        self.cover_plate = cfg.get("cover_plate")
        self.title = p.data.get("title") or ""
        self.accent = tuple(int(p.get("look.accent", "#C8102E").lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        self.duration = edl["duration"]
        self.static, self.layers, self.sprites, self.flips = LRU(40), LRU(3), LRU(32), LRU(2)
        self.live = {}

    # -- the camera
    def panel_view(self, shot: str) -> tuple:
        """The view that fills the frame with the panel: its width, or its height when the panel is the wider."""
        x, y, w, h = self.panel[self.row[shot]["panel"]]["rect"]
        return (x + w / 2, y + h / 2, float(min(w, h * self.W / self.H)))

    @staticmethod
    def page_view() -> tuple:
        return (PAGE_W / 2, PAGE_H / 2, PAGE_W * PAGE_VIEW)

    def view_of(self, r: dict) -> tuple:
        return self.page_view() if r["page"] in ("cover", "back") else self.panel_view(r["shot"])

    @staticmethod
    def zoom(a: tuple, b: tuple, s: float) -> tuple:
        """Between two views, zooming about the point that stays put on screen (a dolly into the panel, no swing)."""
        (ax, ay, aw), (bx, by, bw) = a, b
        w = math.exp((1 - s) * math.log(aw) + s * math.log(bw))
        if abs(bw - aw) < 1e-6 * aw:
            return (ax + (bx - ax) * s, ay + (by - ay) * s, w)
        fx, fy = (ax * bw - bx * aw) / (bw - aw), (ay * bw - by * aw) / (bw - aw)
        return (fx + (ax - fx) * w / aw, fy + (ay - fy) * w / aw, w)

    @staticmethod
    def whip(a: tuple, b: tuple, s: float) -> tuple:
        """Across the page: the centre travels on an eased line, the zoom backs off mid-move by the distance."""
        (ax, ay, aw), (bx, by, bw) = a, b
        e = ease(s)
        peak = min(PAGE_W * PAGE_VIEW, max(aw, bw) * 1.25 + 0.55 * math.hypot(bx - ax, by - ay))
        lc = 2 * math.log(peak) - 0.5 * (math.log(aw) + math.log(bw))
        lw = (1 - e) ** 2 * math.log(aw) + 2 * e * (1 - e) * lc + e * e * math.log(bw)
        return (ax + (bx - ax) * e, ay + (by - ay) * e, math.exp(lw))

    def camera(self, t: float) -> dict:
        import bisect
        k = max(0, bisect.bisect_right(self.arr, t) - 1)
        r = self.plan[k]
        if r["out"] is None or t < r["freeze"] or k + 1 >= len(self.plan):
            v = self.view_of(r)
            if r["panel"] and self.prev_out.get(r["shot"]) in MOVES and t >= r["arrive"]:
                v = (v[0], v[1], v[2] * (1 - KICK * math.exp(-(t - r["arrive"]) / KICK_DECAY)))
            return {"mode": "view", "page": r["page"], "view": v, "moving": False}
        nx = self.plan[k + 1]
        u = min(max((t - r["freeze"]) / max(nx["arrive"] - r["freeze"], 1e-6), 0.0), 1.0)
        a, b, pv, typ = self.view_of(r), self.view_of(nx), self.page_view(), r["out"]
        if typ == "whip":
            return {"mode": "view", "page": r["page"], "view": self.whip(a, b, u), "moving": True}
        if typ == "page":
            if u < 0.42:
                return {"mode": "view", "page": r["page"], "view": self.zoom(a, pv, ease(u / 0.42)), "moving": True}
            if u < 0.58:
                return {"mode": "view", "page": r["page"], "view": pv, "moving": False}
            return {"mode": "view", "page": r["page"], "view": self.zoom(pv, b, ease((u - 0.58) / 0.42)), "moving": True}
        lo, hi = {"turn": (0.3, 0.68), "close": (0.32, 0.8), "open": (0.0, 0.5)}[typ]
        if u < lo:
            return {"mode": "view", "page": r["page"], "view": self.zoom(a, pv, ease(u / lo)), "moving": True}
        if u < hi:
            return {"mode": "flip", "from": r["page"], "to": nx["page"], "v": ease((u - lo) / (hi - lo)),
                    "t_from": r["freeze"], "t_to": nx["arrive"]}
        if typ == "close":
            return {"mode": "view", "page": nx["page"], "view": pv, "moving": False}
        return {"mode": "view", "page": nx["page"], "view": self.zoom(pv, b, ease((u - hi) / (1 - hi))), "moving": True}

    # -- the frame
    def frame(self, f: int) -> np.ndarray:
        t = f / self.fps
        self.live = {}                                  # a live panel is drawn once per frame, whatever the sub-frames
        cam = self.camera(t)
        if cam["mode"] == "flip":
            img = self._flip(cam)
        elif cam["moving"]:
            acc, n = None, self._samples(t)
            for dt in np.linspace(-0.5, 0.5, n) * SHUTTER / self.fps:
                c = self.camera(t + dt)
                if c["mode"] != "view":
                    c = cam
                x = self._compose(c["page"], c["view"], t, f).astype(np.float32)
                acc = x if acc is None else acc + x
            img = acc / n
        else:
            img = self._compose(cam["page"], cam["view"], t, f).astype(np.float32)
        if cam["mode"] == "view" and cam["page"] == "cover":
            img = 255 - (255 - img) * (1 - 0.55 * self.r._rain({"id": "cover"}, t)[..., None])
        rng = np.random.default_rng(f + 7919)
        img = img + rng.normal(0, 2.4, img.shape[:2]).astype(np.float32)[..., None]
        fade = min(1.0, ease(t / FADE_IN), ease((self.duration - t) / FADE_OUT))
        return np.clip(img * fade, 0, 255).astype(np.uint8)

    def _samples(self, t: float) -> int:
        """Sub-frames for the motion blur: enough that copies of an edge sit at most BLUR_STEP px apart on screen."""
        h = 0.5 * SHUTTER / self.fps
        a, b = self.camera(t - h), self.camera(t + h)
        if a["mode"] != "view" or b["mode"] != "view":
            return 3
        (ax, ay, aw), (bx, by, bw) = a["view"], b["view"]
        s = self.W / (0.5 * (aw + bw))
        travel = math.hypot(bx - ax, by - ay) * s + abs(math.log(bw / aw)) * 0.5 * math.hypot(self.W, self.H)
        return int(min(BLUR_MAX, max(3, math.ceil(travel / BLUR_STEP))))

    def _affine(self, view: tuple) -> tuple:
        cx, cy, vw = view
        s = self.W / vw
        return s, cx - vw / 2, cy - vw * self.H / self.W / 2

    def _compose(self, page_id: str, view: tuple, t: float, f: int, live: bool = True) -> np.ndarray:
        import cv2
        s, ox, oy = self._affine(view)
        layer, lx, ly = self._layer(page_id)
        M = np.float32([[s / LAYER, 0, (lx - ox) * s], [0, s / LAYER, (ly - oy) * s]])
        canvas = cv2.warpAffine(layer, M, (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                borderValue=DESK_RGB)
        pg = self.pages[page_id]
        thick = max(1, int(round(BORDER * PAGE_W * s)))
        lettered = []
        for pn in pg.get("panels", []):
            x, y, w, h = pn["rect"]
            sx0, sy0, sx1, sy1 = (x - ox) * s, (y - oy) * s, (x + w - ox) * s, (y + h - oy) * s
            if sx1 < -thick or sy1 < -thick or sx0 > self.W + thick or sy0 > self.H + thick:
                continue
            img = _fit(self._panel_img(pn, t, f, live), w / h)
            self._paste(canvas, img, sx0, sy0, sx1, sy1)
            cv2.rectangle(canvas, (int(round(sx0 - thick / 2)), int(round(sy0 - thick / 2))),
                          (int(round(sx1 + thick / 2)), int(round(sy1 + thick / 2))), INK, thick, cv2.LINE_AA)
            if pn.get("shot") in self.letters:
                lettered.append(pn)
        for pn in lettered:                              # lettering may break out of its panel, so it goes on last
            self._letters(canvas, pn, t, s, ox, oy)
        if self.captions and pg["kind"] == "page":
            self._caption(canvas, pg, s, ox, oy)
        return canvas

    def _paste(self, canvas, img, sx0, sy0, sx1, sy1) -> None:
        """Warp a panel's picture into its rectangle on screen, through a region of interest only."""
        import cv2
        x0, y0 = max(0, int(math.floor(sx0))), max(0, int(math.floor(sy0)))
        x1, y1 = min(self.W, int(math.ceil(sx1))), min(self.H, int(math.ceil(sy1)))
        if x1 <= x0 or y1 <= y0:
            return
        if (sx1 - sx0) < 0.8 * img.shape[1]:            # shrinking: area-average first, then place
            img = cv2.resize(img, (max(1, int(round(sx1 - sx0))), max(1, int(round(sy1 - sy0)))),
                             interpolation=cv2.INTER_AREA)
        h, w = img.shape[:2]
        M = np.float32([[(sx1 - sx0) / w, 0, sx0 - x0], [0, (sy1 - sy0) / h, sy0 - y0]])
        roi = canvas[y0:y1, x0:x1].copy()
        canvas[y0:y1, x0:x1] = cv2.warpAffine(img, M, (x1 - x0, y1 - y0), dst=roi, flags=cv2.INTER_LINEAR,
                                              borderMode=cv2.BORDER_TRANSPARENT)

    # -- what a panel shows
    def _entry(self, sid: str) -> dict:
        """The shot as its panel plays it: from landing to leaving (a slam or a still lands on its hit)."""
        r, e = self.row[sid], self.shots[sid]
        x = {**e, "t0": r["arrive"], "t1": max(r["freeze"], r["arrive"] + 1 / self.fps)}
        if "hit" in e:
            x["hit"] = max(e["hit"], r["arrive"])
        return x

    def _panel_img(self, pn: dict, t: float, f: int, live: bool) -> np.ndarray:
        if pn["kind"] == "filler":
            return self._filler(pn)
        sid = pn["shot"]
        r = self.row[sid]
        if live and r["arrive"] <= t < r["freeze"]:
            if sid not in self.live:
                self.live[sid] = self.r.content(self._entry(sid), t, f)
            return self.live[sid]
        state, tc = ("first", r["arrive"]) if t < r["arrive"] else ("last", r["freeze"] - 1 / self.fps)
        return self.static.get_or((sid, state), lambda: self.r.content(self._entry(sid), tc, int(round(tc * self.fps))))

    def _filler(self, pn: dict) -> np.ndarray:
        def make():
            import cv2
            from look import grade
            img = cv2.cvtColor(cv2.imread(str(self.p.path(pn["src"]))), cv2.COLOR_BGR2RGB)
            if pn.get("flip"):
                img = np.ascontiguousarray(img[:, ::-1])
            _, _, w, h = pn["rect"]
            ih, iw = img.shape[:2]
            sx, sy = self.r._subject(img, None)
            ax, zoom = CROPS[pn.get("crop", 0)]
            sx = sx if ax is None else ax
            a = w / h
            cw, ch = (iw, iw / a) if iw / ih < a else (ih * a, ih)     # cover crop to the panel, round the detail
            cw, ch = cw / zoom, ch / zoom
            cx = min(max(sx * iw, cw / 2), iw - cw / 2)
            cy = min(max(sy * ih, ch / 2), ih - ch / 2)
            crop = img[int(cy - ch / 2):int(cy + ch / 2), int(cx - cw / 2):int(cx + cw / 2)]
            if crop.shape[1] > FILLER_PX:
                crop = cv2.resize(crop, (FILLER_PX, int(round(FILLER_PX * crop.shape[0] / crop.shape[1]))),
                                  interpolation=cv2.INTER_AREA)
            g = pn.get("grade") or {"mode": "bw", "keep": []}
            return grade(crop, g.get("mode", "bw"), g.get("keep") or [], seed=zlib.crc32(pn["id"].encode()) & 0xFFFF,
                         grain=self.r.grain, fx=self.r.fx, white=g.get("white"), curve=self.r.curve)
        return self.static.get_or(("filler", pn["id"]), make)

    # -- the page under the panels
    def _layer(self, page_id: str) -> tuple:
        """The page as a static picture with the desk round it: paper (or the cover art) and its shadow."""
        def make():
            import cv2
            dx, dy = DESK * PAGE_W, DESK * PAGE_H
            W, H = int((PAGE_W + 2 * dx) * LAYER), int((PAGE_H + 2 * dy) * LAYER)
            rng = np.random.default_rng(zlib.crc32(page_id.encode()))
            desk = np.empty((H, W, 3), np.float32)
            desk[:] = DESK_RGB
            desk += cv2.resize(rng.normal(0, 3, (H // 8, W // 8)).astype(np.float32), (W, H))[..., None]
            x0, y0, x1, y1 = int(dx * LAYER), int(dy * LAYER), int((dx + PAGE_W) * LAYER), int((dy + PAGE_H) * LAYER)
            shadow = np.zeros((H, W), np.float32)
            off = int(0.012 * PAGE_W * LAYER)
            shadow[y0 + off:y1 + off, x0 + off // 2:x1 + off // 2] = 1
            shadow = cv2.GaussianBlur(shadow, (0, 0), 0.01 * PAGE_W * LAYER)
            desk *= (1 - 0.7 * shadow)[..., None]
            pw, ph = x1 - x0, y1 - y0
            kind = self.pages[page_id]["kind"]
            face = (self._cover(pw, ph) if kind == "cover" else self._back(pw, ph) if kind == "back"
                    else self._paper(pw, ph, rng, page_id))
            desk[y0:y1, x0:x1] = face
            return np.clip(desk, 0, 255).astype(np.uint8), -dx, -dy
        return self.layers.get_or(page_id, make)

    def _paper(self, w: int, h: int, rng, page_id: str) -> np.ndarray:
        import cv2
        from PIL import Image, ImageDraw
        x = np.empty((h, w, 3), np.float32)
        x[:] = PAPER
        x += cv2.resize(rng.normal(0, 5, (h // 6, w // 6)).astype(np.float32), (w, h))[..., None]
        x += rng.normal(0, 3, (h, w)).astype(np.float32)[..., None]
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        r = np.hypot((xx - w * 0.45) / w, (yy - h * 0.4) / h)
        x *= (1.0 - 0.32 * np.clip(r, 0, 1) ** 1.6)[..., None]         # a lamp's pool, darker toward the edges
        num = sum(1 for pg in self.book["pages"] if pg["kind"] == "page" and pg["id"] <= page_id)
        im = Image.fromarray(np.clip(x, 0, 255).astype(np.uint8))       # the page number, bottom outer corner
        d = ImageDraw.Draw(im)
        font = self._font(int(h * 0.022), "type")
        label = str(num)
        tw = d.textlength(label, font=font)
        d.text((w * (1 - MARGIN * 0.55) - tw / 2, h * (1 - MARGIN * 0.62)), label, font=font, fill=(60, 56, 50))
        return np.asarray(im, np.float32)

    def _font(self, size: int, which: str = "title"):
        from PIL import ImageFont
        return ImageFont.truetype(self.r.font if which == "title" else TYPEWRITER, max(8, size))

    def _cover(self, w: int, h: int) -> np.ndarray:
        """The cover: a plate as cover art, the album as the series on the masthead, the song as the issue."""
        import cv2
        from PIL import Image, ImageDraw
        from look import grade
        picks = read_json(self.p.path("plates", "picks.json"), {}) or {}
        art = np.full((h, w, 3), 10, np.float32)
        if self.cover_plate and self.cover_plate in picks:
            img = cv2.cvtColor(cv2.imread(str(self.p.path(picks[self.cover_plate]["file"]))), cv2.COLOR_BGR2RGB)
            img = cv2.resize(_fit(img, w / h), (w, h), interpolation=cv2.INTER_CUBIC)
            art = grade(img, "bw", [], seed=3, grain=0.0, fx=self.r.fx, curve=self.r.curve).astype(np.float32)
        top = np.linspace(0, 1, h)[:, None, None] ** 0.5
        art *= 0.35 + 0.65 * top                                        # darker under the masthead
        im = Image.fromarray(np.clip(art, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        if self.series:                                                 # the masthead fills the width
            name = self.series.upper()
            f = self._font(int(h * 0.2))
            f = self._font(int(h * 0.2 * w * 0.9 / d.textlength(name, font=f)))
            box = d.textbbox((0, 0), name, font=f)
            d.text(((w - (box[2] - box[0])) / 2 - box[0], h * 0.05 - box[1]), name, font=f, fill=self.accent,
                   stroke_width=int(h * 0.007), stroke_fill=(0, 0, 0))
        head, _, tail = self.title.upper().partition(",")              # the issue's title, right, in the dark
        y = h * 0.6
        for text, size in ((head.strip() + ("," if tail else ""), 0.105), (tail.strip(), 0.068)):
            if text:
                f = self._font(int(h * size))
                tw = d.textlength(text, font=f)
                d.text((w * 0.94 - tw, y), text, font=f, fill=(245, 245, 240), stroke_width=int(h * 0.005),
                       stroke_fill=(0, 0, 0))
                y += h * size * 1.25
        d.rectangle([int(w * 0.012), int(h * 0.012), int(w * 0.988), int(h * 0.988)], outline=(0, 0, 0),
                    width=int(h * 0.01))
        return np.asarray(im, np.float32)

    def _back(self, w: int, h: int) -> np.ndarray:
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (w, h), (22, 20, 19))
        d = ImageDraw.Draw(im)
        head, _, tail = self.title.upper().partition(",")
        y = h * 0.28
        for text, size in ((head.strip() + ("," if tail else ""), 0.075), (tail.strip(), 0.05)):
            if text:
                f = self._font(int(h * size))
                tw = d.textlength(text, font=f)
                d.text(((w - tw) / 2, y), text, font=f, fill=(236, 234, 228))
                y += h * size * 1.35
        d.rectangle([int(w * 0.42), int(y + h * 0.03), int(w * 0.58), int(y + h * 0.036)], fill=self.accent)
        y += h * 0.09
        for line in self.r.credit:
            f = self._font(int(h * 0.034), "type")
            tw = d.textlength(line, font=f)
            d.text(((w - tw) / 2, y), line, font=f, fill=(200, 198, 192))
            y += h * 0.058
        return np.asarray(im, np.float32)

    def _place(self, canvas, rgba: np.ndarray, sx0: float, sy0: float, sw: float) -> None:
        """Alpha-composite a sprite whose width is sw screen pixels at (sx0, sy0)."""
        import cv2
        h, w = rgba.shape[:2]
        sh = sw * h / w
        x0, y0 = max(0, int(sx0)), max(0, int(sy0))
        x1, y1 = min(self.W, int(sx0 + sw) + 1), min(self.H, int(sy0 + sh) + 1)
        if x1 <= x0 or y1 <= y0 or sw < 4:
            return
        if sw < 0.8 * w:
            rgba = cv2.resize(rgba, (max(1, int(round(sw))), max(1, int(round(sh)))), interpolation=cv2.INTER_AREA)
            h, w = rgba.shape[:2]
        M = np.float32([[sw / w, 0, sx0 - x0], [0, sh / h, sy0 - y0]])
        part = cv2.warpAffine(rgba, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        a = part[..., 3:4].astype(np.float32) / 255
        roi = canvas[y0:y1, x0:x1].astype(np.float32)
        canvas[y0:y1, x0:x1] = (roi * (1 - a) + part[..., :3].astype(np.float32) * a).astype(np.uint8)

    def _caption(self, canvas, pg: dict, s: float, ox: float, oy: float) -> None:
        """The chapter's caption box over the page's top-left corner, typewriter on pale paper."""
        def make():
            from PIL import Image, ImageDraw
            text = (pg.get("chapter") or "").upper()
            f = self._font(84, "type")
            tw = int(ImageDraw.Draw(Image.new("L", (10, 10))).textlength(text, font=f))
            im = Image.new("RGBA", (tw + 120, 150), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.rectangle([0, 0, tw + 119, 149], fill=(232, 226, 212, 255), outline=(10, 10, 10, 255), width=8)
            d.text((60, 22), text, font=f, fill=(12, 12, 12, 255))
            return np.asarray(im)
        rgba = self.sprites.get_or(("caption", pg["id"]), make)
        x, y = MARGIN * PAGE_W * 0.55, MARGIN * PAGE_H * 0.35
        self._place(canvas, rgba, (x - ox) * s, (y - oy) * s, rgba.shape[1] * 0.9 * s)

    def _letters(self, canvas, pn: dict, t: float, s: float, ox: float, oy: float) -> None:
        """Lettering on a shot (BLAM!), popping in on its hit and staying on the panel after."""
        sid = pn["shot"]
        e, cfg = self.shots[sid], self.letters[sid]
        at = max(e.get("hit", e["t0"]), self.row[sid]["arrive"])
        if t < at:
            return

        def make():
            from PIL import Image, ImageDraw, ImageFont
            text = cfg.get("text", "BLAM!")
            f = ImageFont.truetype(LETTERING, 320)
            tw = int(ImageDraw.Draw(Image.new("L", (10, 10))).textlength(text, font=f))
            im = Image.new("RGBA", (tw + 260, 560), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            for k in range(18, 0, -2):                   # a black extrusion down and right, then the letter
                d.text((90 + k, 70 + k), text, font=f, fill=(8, 8, 8, 255), stroke_width=26, stroke_fill=(8, 8, 8, 255))
            d.text((90, 70), text, font=f, fill=(250, 248, 238, 255), stroke_width=26, stroke_fill=(8, 8, 8, 255))
            im = im.transform(im.size, Image.AFFINE, (1, 0.22, -0.11 * im.size[1], 0, 1, 0), resample=Image.BICUBIC)
            return np.asarray(im.rotate(cfg.get("angle", 9), resample=Image.BICUBIC, expand=True))
        rgba = self.sprites.get_or(("letters", sid), make)
        x, y, w, h = pn["rect"]
        pop = 1.0 + 0.35 * max(0.0, 1 - (t - at) / 0.12)
        sw = cfg.get("size", 0.46) * w * pop * s
        cx, cy = (x + cfg.get("x", 0.70) * w - ox) * s, (y + cfg.get("y", 0.30) * h - oy) * s
        self._place(canvas, rgba, cx - sw / 2, cy - sw * rgba.shape[0] / rgba.shape[1] / 2, sw)

    # -- the page turn
    def _flip(self, cam: dict) -> np.ndarray:
        """The page turns over its left edge: the sheet foreshortens and darkens as it lifts, its blank back crosses the
        spine, and the next page waits underneath in the sheet's shadow. Both pages are drawn once per turn."""
        import cv2

        def make():
            a = self._compose(cam["from"], self.page_view(), cam["t_from"], int(cam["t_from"] * self.fps), live=False)
            b = self._compose(cam["to"], self.page_view(), cam["t_to"] - 1e-3, int(cam["t_to"] * self.fps), live=False)
            return a, b
        a, b = self.flips.get_or((cam["from"], cam["to"]), make)
        s, ox, oy = self._affine(self.page_view())
        x0, y0, x1, y1 = (0 - ox) * s, (0 - oy) * s, (PAGE_W - ox) * s, (PAGE_H - oy) * s
        th = math.pi * cam["v"]
        out = b.astype(np.float32)
        lift = 0.10 * math.sin(th) * (y1 - y0)
        src = np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
        if th < math.pi / 2:
            xr = x0 + (x1 - x0) * math.cos(th)
            dst = np.float32([[x0, y0], [xr, y0 - lift], [xr, y1 + lift], [x0, y1]])
            sheet, shade = a, 1 - 0.5 * math.sin(th)
            band = np.clip((np.arange(self.W, dtype=np.float32) - xr) / (0.08 * self.W), 0, 1)
            out *= (1 - 0.45 * math.sin(th) * (1 - band))[None, :, None]   # the sheet's shadow on the next page
        else:
            xl = x0 - (x1 - x0) * math.cos(math.pi - th)
            dst = np.float32([[xl, y0 - lift], [x0, y0], [x0, y1], [xl, y1 + lift]])
            sheet = np.empty_like(a)
            sheet[:] = (np.array(PAPER) * 0.8).astype(np.uint8)            # the sheet's blank back
            shade = 0.55 + 0.45 * (-math.cos(th))
        H = cv2.getPerspectiveTransform(src, dst)
        page = np.zeros((self.H, self.W), np.float32)
        page[max(0, int(y0)):int(math.ceil(y1)), max(0, int(x0)):int(math.ceil(x1))] = 1
        m = cv2.warpPerspective(page, H, (self.W, self.H), flags=cv2.INTER_LINEAR)[..., None]
        warped = cv2.warpPerspective(sheet, H, (self.W, self.H), flags=cv2.INTER_LINEAR).astype(np.float32)
        return out * (1 - m) + warped * shade * m
