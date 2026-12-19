"""init / decide / status: the film folder and its logs (references/toolkit.md)."""
from __future__ import annotations

import shutil
from pathlib import Path

from common import (Project, emit, fail, ffprobe, file_sha, log, now, read_json, slugify, today,
                    update_json, write_json)
from lyrics import canonical_sheet, parse_sheet, split_suno_prompt

DIRS = ["audio/stems", "audio/windows", "lyrics", "analysis", "board", "plates/inbox", "plates/cands",
        "plates/sheets", "clips", "edit", "render", "out"]

DEFAULT_PROJECT = {
    "schema": 1,
    "scale": "quick",
    "fps": 24,
    "size": [1920, 1080],
    "lead": None,          # {"name", "canon": full identity text, "far": short form, "never": [...]}
    "cast": {},            # other recurring people: {"key": "identity text"}
    "look": {"mode": "native", "accent": None, "style_family": "", "fonts": {}, "hero_plate": None,
             "density": "budgeted", "texture": None},
    "plates": {"provider": "midjourney", "mj_params": "--ar 16:9 --raw", "mj_profile": None,
               "openai_model": None, "openai_quality": "high", "edit_provider": "openai"},
    "motion": {"provider": "veo", "veo_model": None, "openrouter_model": None, "resolution": "720p"},
    "budget": {"usd_target": None, "usd_cap": None, "confirm_over_usd": 5, "motion_s": None, "frozen": False},
    "banned": [],
    "audio": {"tempo_range": None, "downbeat_phase": None, "hits": {"add": [], "drop": []}, "name_map": {}},
    "board": {"lead_min": 0.7, "max_clips": None, "pace": {}},
    "gates": {"concept": None, "song": None, "lead": None, "board": None, "prompts": None, "v1": None},
}


def cmd_init(a) -> None:
    song = Path(a.song).expanduser().resolve()
    if not song.exists():
        fail(f"song not found: {song}")
    title = a.title or song.stem.lstrip("+-( ").split(", v")[0].strip()
    slug = slugify(a.slug or title)
    root = Path(a.out).expanduser().resolve() if a.out else Path("~/Documents/songfilm").expanduser() / slug
    if (root / "project.json").exists() and not a.force:
        fail(f"project already exists: {root}", hint="pass --force to re-init (logs are kept)")
    for d in DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)

    # the master: a byte-identical copy; the source is never touched
    dst = root / "audio" / f"song{song.suffix.lower()}"
    if not dst.exists() or file_sha(dst) != file_sha(song):
        shutil.copy2(song, dst)
    probe = ffprobe(dst)
    astream = next(s for s in probe["streams"] if s["codec_type"] == "audio")

    # lyrics + style: from a pasted Suno prompt, or separate files
    sheet_text, style, voice, exclude = None, "", "", ""
    if a.suno:
        raw = Path(a.suno).expanduser().read_text()
        (root / "lyrics" / "suno-prompt.md").write_text(raw)
        parts = split_suno_prompt(raw)
        sheet_text = parts.get("lyrics")
        style, voice, exclude = parts.get("style", ""), parts.get("voice", ""), parts.get("exclude", "")
    if a.lyrics:
        sheet_text = Path(a.lyrics).expanduser().read_text()
    if a.style:
        style = Path(a.style).expanduser().read_text().strip()
    problems = []
    if sheet_text:
        canon = canonical_sheet(sheet_text)
        (root / "lyrics" / "lyrics.txt").write_text(canon)
        sheet = parse_sheet(canon)
        disp = root / "lyrics" / "display.txt"
        if not disp.exists() or a.force:
            disp.write_text("\n".join(" ".join(l["words"]) for l in sheet["lines"]) + "\n")
        n_lines, n_words = len(sheet["lines"]), sum(len(l["words"]) for l in sheet["lines"])
        if any(ch.isdigit() for l in sheet["lines"] for ch in l["text"]):
            problems.append("digits in the sheet: spell numbers as sung (the display can show digits)")
    elif not a.instrumental:
        problems.append("no lyrics given: `listen stems` + `listen words` transcribe the vocal to analysis/transcript.json; draft lyrics/lyrics.txt from it, correct it by ear, then `listen words --force`")
        n_lines = n_words = 0
    else:
        n_lines = n_words = 0
    style_text = "\n\n".join(x for x in (style, f"Voice: {voice}" if voice else "",
                                         f"Exclude: {exclude}" if exclude else "") if x)
    if style_text:
        (root / "lyrics" / "style.txt").write_text(style_text + "\n")

    import re
    bpm = re.search(r"(\d{2,3})\s*bpm", style_text, re.I)
    data = read_json(root / "project.json") or {}
    base = {**DEFAULT_PROJECT, **data}
    base.update({
        "name": slug, "title": title, "artist": a.artist or data.get("artist", ""),
        "song": str(dst.relative_to(root)), "song_source": str(song), "song_sha256": file_sha(dst),
        "duration": round(float(probe["format"]["duration"]), 3),
        "sample_rate": int(astream.get("sample_rate", 0)), "channels": astream.get("channels"),
        "instrumental": bool(a.instrumental),
        "bpm_hint": float(bpm.group(1)) if bpm else None,
        "song_mode": "existing",   # existing | suno | daw-pro | generated
        "created": data.get("created", now()),
    })
    if a.scale:
        base["scale"] = a.scale
    if a.aspect:
        base["size"] = {"16:9": [1920, 1080], "9:16": [1080, 1920], "1:1": [1080, 1080],
                        "4:5": [1080, 1350]}[a.aspect]
    write_json(root / "project.json", base)

    for name, body in (("BRIEF.md", f"# Brief: {title}\n\nThe director's ask, verbatim, dated.\n\n"),
                       ("DECISIONS.md", f"# Decisions: {title}\n\nVerbatim, dated. A later entry supersedes an "
                                        "earlier one; never edit an old entry.\n"),
                       ("RUNS.md", "# Runs\n\nOne line per long or delegated run: id, script, arguments, what, when.\n"),
                       ("ledger.jsonl", "")):
        if not (root / name).exists():
            (root / name).write_text(body)
    if a.brief:
        with open(root / "BRIEF.md", "a") as fh:
            fh.write(f"## {today()} · director\n\n{Path(a.brief).expanduser().read_text().strip()}\n\n")
    write_status(Project(root), stage="init", note="project created")
    emit({"ok": True, "project": str(root), "song": str(dst), "duration": base["duration"],
          "sample_rate": base["sample_rate"], "bpm_hint": base["bpm_hint"],
          "lyric_lines": n_lines, "lyric_words": n_words, "problems": problems,
          "next": "sf.py listen all --project " + str(root)})


def cmd_decide(a) -> None:
    p = Project(a.project)
    head = f"## {today()} · {a.by} · {a.stage}"
    if a.supersedes:
        head += f" · supersedes {a.supersedes}"
    entry = f"\n{head}\n\"{a.text.strip()}\"\n"
    if a.effect:
        entry += f"→ {a.effect.strip()}\n"
    with open(p.path("DECISIONS.md"), "a") as fh:
        fh.write(entry)
    if a.gate:
        def setgate(d):
            d.setdefault("gates", {})[a.gate] = {"at": now(), "by": a.by, "text": a.text.strip(),
                                                 **({"hash": a.hash} if a.hash else {})}
            return d
        p.update(setgate)
    emit({"ok": True, "logged": head, "gate": a.gate})


def write_status(p: Project, stage: str | None = None, note: str | None = None, running: str | None = None,
                 needs: str | None = None) -> dict:
    st = read_json(p.path("status.json"), {}) or {}
    if stage:
        st["stage"] = stage
    if note:
        st["note"] = note
    if running is not None:
        st["running"] = running
    if needs is not None:
        st["needs_person"] = needs
    st["updated"] = now()
    write_json(p.path("status.json"), st)
    spend = [e for e in p.ledger_entries()]
    real = sum(float(e.get("real_usd") or 0) for e in spend)
    est = sum(float(e.get("est_usd") or 0) for e in spend if e.get("status") not in ("declined", "failed"))
    gates = p.data.get("gates", {})
    lines = [f"# Status: {p.data.get('title')}", "", f"Updated {st['updated']}", "",
             f"- **Stage:** {st.get('stage', '?')}", f"- **Note:** {st.get('note', '')}",
             f"- **Running:** {st.get('running') or 'nothing'}",
             f"- **Needs the person:** {st.get('needs_person') or 'nothing'}",
             f"- **Spend:** ${real:.2f} confirmed by providers, ${est:.2f} estimated, {len(spend)} paid calls",
             f"- **Budget:** target {p.get('budget.usd_target')}, cap {p.get('budget.usd_cap')}, "
             f"frozen {p.get('budget.frozen')}", "", "## Checkpoints", ""]
    for g in ("concept", "song", "lead", "board", "prompts", "v1"):
        v = gates.get(g)
        lines.append(f"- {g}: " + (f"passed {v['at']} ({v['by']}): \"{v['text'][:80]}\"" if v else "open"))
    p.path("STATUS.md").write_text("\n".join(lines) + "\n")
    return st


def cmd_status(a) -> None:
    p = Project(a.project)
    st = write_status(p, stage=a.stage, note=a.note, running=a.running, needs=a.needs)
    have = {name: p.path(name).exists() for name in
            ("analysis/words.json", "analysis/beats.json", "analysis/hits.json", "board/shots.json",
             "board/audit.json", "plates/picks.json", "edit/edl.json")}
    emit({"ok": True, "status": st, "files": have, "gates": p.data.get("gates"),
          "status_md": str(p.path("STATUS.md"))})
