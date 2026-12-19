"""spend: nothing is spent without a locked prompt and a recorded yes.

    sf.py spend approve  --project P --scope plates|clips|edits [--only ids] [--usd N] --text "<their yes, verbatim>"
    sf.py spend status   --project P          the ledger, estimates vs provider-reported cost
    sf.py spend freeze   --project P          the stop switch: nothing may spend until unfreeze
    sf.py spend unfreeze --project P --text "<their words>"

An approval covers exact items: each plate job's or clip request's hash at the time of the yes.
Change a prompt and its approval is stale. Silence never approves spending.
"""
from __future__ import annotations

import json

from common import Project, emit, fail, now, read_json, update_json, write_json


def approvals(p: Project) -> list:
    return read_json(p.path("approvals.json"), []) or []


def current_items(p: Project, scope: str, only: set | None) -> tuple[dict, float]:
    """{item_id: hash} and the estimate for what would be approved now."""
    if scope == "plates":
        jobs = read_json(p.path("plates", "jobs.json"), {}) or {}
        items = {k: v["hash"] for k, v in jobs.items() if not only or k in only}
        est = sum(v.get("est_usd", 0) for k, v in jobs.items() if k in items)
        return items, est
    if scope == "clips":
        items, est = {}, 0.0
        for f in sorted(p.path("clips").glob("*.json")):
            c = json.loads(f.read_text())
            if c.get("status") != "locked" or (only and c["id"] not in only):
                continue
            items[c["id"]] = c["hash"]
            est += c.get("est_usd", 0)
        return items, est
    fail(f"unknown scope {scope}")


DEAD = ("declined", "failed", "refused", "cancelled")


def spent_usd(p: Project) -> float:
    """Spent or committed: the provider's cost when it reported one, else the estimate. An async job
    has a submit entry and a final entry; it counts once."""
    total, jobs = 0.0, {}
    for e in p.ledger_entries():
        if e.get("job"):
            j = jobs.setdefault(e["job"], {"est": 0.0, "real": None, "dead": False})
            j["est"] = max(j["est"], float(e.get("est_usd") or 0))
            if e.get("real_usd") is not None:
                j["real"] = float(e["real_usd"])
            j["dead"] |= e.get("status") in DEAD
        elif e.get("status") not in DEAD:
            total += float(e.get("real_usd") or e.get("usage_usd") or e.get("est_usd") or 0)
    return total + sum(j["real"] if j["real"] is not None else (0.0 if j["dead"] else j["est"]) for j in jobs.values())


def gate(p: Project, scope: str, item: str, item_hash: str, est_usd: float, used: int = 0) -> None:
    """Raise unless this exact item may spend now. One approval pays for one run: `used` is how many
    runs of this exact request already happened."""
    if p.get("budget.frozen"):
        fail("spending is frozen (the stop switch)", hint="sf.py spend unfreeze --text '<the person's words>'")
    if scope == "edits":
        allowance = sum(a.get("usd", 0) for a in approvals(p) if a["scope"] == "edits")
        spent = sum(float(e.get("est_usd") or 0) for e in p.ledger_entries() if e.get("scope") == "edits")
        if spent + est_usd > allowance + 1e-9:
            fail(f"edit allowance used: ${spent:.2f} of ${allowance:.2f}",
                 hint="sf.py spend approve --scope edits --usd N --text '<their yes>'")
    else:
        n = sum(1 for a in approvals(p) if a["scope"] == scope and a["items"].get(item) == item_hash)
        if not n:
            fail(f"{scope} item {item} has no approval for its current prompt (hash {item_hash})",
                 hint="show the person the prompt and the cost, then sf.py spend approve ... --text '<their yes>'")
        if used >= n:
            fail(f"{scope} item {item}: this exact request already ran {used}x on {n} approval(s); a retake needs its own yes",
                 hint="sf.py spend approve --scope " + scope + " --only " + item + " --text '<their yes>'")
    cap = p.get("budget.usd_cap")
    if cap:
        spent = spent_usd(p)
        if spent + est_usd > float(cap):
            fail(f"over the cap: ${spent:.2f} so far + ${est_usd:.2f} > ${cap}", hint="ask for a new cap")


def cmd_spend(a) -> None:
    p = Project(a.project)
    if a.what == "approve":
        if not a.text:
            fail("--text must carry the person's yes, verbatim")
        if not a.scope:
            fail("--scope plates|clips|edits")
        only = set(a.only.split(",")) if a.only else None
        if a.scope == "edits":
            if not a.usd:
                fail("--usd N: the edit allowance")
            entry = {"at": now(), "scope": "edits", "usd": float(a.usd), "items": {}, "text": a.text}
        else:
            items, est = current_items(p, a.scope, only)
            if not items:
                fail(f"nothing to approve in {a.scope}",
                     hint="plates: run `plates book` first; clips: `clips lock` them first")
            entry = {"at": now(), "scope": a.scope, "items": items, "est_usd": round(est, 2), "text": a.text}
        update_json(p.path("approvals.json"), lambda d: (d or []) + [entry], [])
        with open(p.path("DECISIONS.md"), "a") as fh:
            fh.write(f"\n## {entry['at'][:10]} · director · spend ({a.scope})\n\"{a.text}\"\n→ approved "
                     f"{len(entry['items']) or ''} {a.scope} {'$' + str(entry.get('est_usd', entry.get('usd')))}\n")
        emit({"ok": True, "approved": entry})
    elif a.what == "status":
        led = p.ledger_entries()
        by: dict = {}
        for e in led:
            k = f"{e.get('provider')}/{e.get('kind')}"
            r = by.setdefault(k, {"calls": 0, "est_usd": 0.0, "provider_usd": 0.0, "usage_usd": 0.0, "declined": 0})
            r["calls"] += not e.get("final")
            r["est_usd"] += float(e.get("est_usd") or 0) if e.get("status") not in DEAD else 0
            r["provider_usd"] += float(e.get("real_usd") or 0)          # billed, as the provider reported it
            r["usage_usd"] += float(e.get("usage_usd") or 0)            # priced from the provider's token counts
            r["declined"] += e.get("status") in ("declined", "refused")
        emit({"ok": True, "by_provider": by, "spent_or_committed_usd": round(spent_usd(p), 2),
              "frozen": p.get("budget.frozen"), "cap": p.get("budget.usd_cap"),
              "note": "Quote real spend only from the provider: OpenRouter reports cost per job; check OpenAI and "
                      "Google billing consoles for theirs. The estimate is never quoted as spend."})
    elif a.what == "freeze":
        p.update(lambda d: {**d, "budget": {**d.get("budget", {}), "frozen": True}})
        emit({"ok": True, "frozen": True, "next": "stop every running job that can spend; confirm at each provider "
                                                  "that nothing is queued; log the person's words as a rule"})
    elif a.what == "unfreeze":
        if not a.text:
            fail("--text: the person's words lifting the freeze")
        p.update(lambda d: {**d, "budget": {**d.get("budget", {}), "frozen": False}})
        with open(p.path("DECISIONS.md"), "a") as fh:
            fh.write(f"\n## {now()[:10]} · director · spend unfrozen\n\"{a.text}\"\n")
        emit({"ok": True, "frozen": False})
