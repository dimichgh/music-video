"""Lyric sheets: parse a pasted Suno/ACE-Step prompt, the canonical sheet, and display tokens.

Canonical `lyrics/lyrics.txt` (one parser for every tool):
  * a line starting with `[` is never sung. `[Verse 1 - noir groove]` opens a section (its name
    is in SECTION_WORDS); any other bracket line (`[spoken, intimate]`, `[tape hiss]`) is a cue
    that applies to the following lines of that section.
  * every other non-blank line is one lyric line, spelled as sung. A leading inline tag
    (`[ghost harmony] I knew too much`) is a cue for that line only and is stripped.
`lyrics/display.txt`: the Nth non-bracket line shows the Nth lyric line (see `tokens`).
"""
from __future__ import annotations

import re
from pathlib import Path

from common import norm_token

SECTION_WORDS = ("intro", "verse", "pre-chorus", "prechorus", "pre chorus", "chorus", "post-chorus",
                 "postchorus", "hook", "refrain", "bridge", "breakdown", "break", "drop", "build",
                 "interlude", "instrumental", "solo", "outro", "coda", "final chorus", "tag", "turn",
                 "spoken", "rap", "middle 8", "middle eight")
KIND = [("pre", "pre"), ("post", "post"), ("final chorus", "chorus"), ("chorus", "chorus"),
        ("hook", "chorus"), ("refrain", "chorus"), ("verse", "verse"), ("intro", "intro"),
        ("outro", "outro"), ("coda", "outro"), ("bridge", "bridge"), ("middle", "bridge"),
        ("breakdown", "breakdown"), ("turn", "breakdown"), ("drop", "drop"), ("build", "pre"),
        ("interlude", "instrumental"), ("instrumental", "instrumental"), ("solo", "instrumental"),
        ("break", "instrumental")]
DELIVERY = [("whisper", "whisper"), ("spoken", "spoken"), ("speak", "spoken"), ("narrat", "spoken"),
            ("chant", "chant"), ("shout", "chant"), ("rap", "spoken"), ("belt", "sung"), ("sung", "sung")]

_TAGS = re.compile(r"\[([^\]]*)\]")
_HEADER = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 /'&-]{0,38}?)\s*((?:\[[^\]]*\]\s*)*)$")


def _is_section_name(name: str) -> bool:
    n = name.lower().strip()
    return any(n == w or n.startswith(w + " ") or n.startswith(w + "/") or n.startswith(w + " /")
               or re.match(rf"^{re.escape(w)}\s*\d+$", n) for w in SECTION_WORDS)


def section_kind(name: str) -> str:
    n = name.lower()
    for key, kind in KIND:
        if key in n:
            return kind
    return "other"


def delivery_of(cues: list[str], default: str = "sung") -> str:
    text = " ".join(cues).lower()
    if "whisper to belt" in text or "whisper-to-belt" in text:
        return default
    for key, d in DELIVERY:
        if key in text:
            return d
    return default


# ----------------------------------------------------------------------------- Suno prompt

def split_suno_prompt(text: str) -> dict:
    """Split a pasted prompt with 'Styles:' / 'Voice:' / 'Lyrics:' blocks (any order, any case).
    Text before any label counts as lyrics when there is no Lyrics label."""
    blocks: dict[str, list[str]] = {}
    cur = None
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if line.strip().startswith("```"):
            continue
        m = re.match(r"^\s*(styles?|style of music|voice|vocals?|lyrics|title|exclude(?: styles)?)\s*:\s*(.*)$",
                     line, re.I)
        if m:
            label = m.group(1).lower()
            cur = ("style" if label.startswith("style") else "voice" if label.startswith(("voice", "vocal"))
                   else "exclude" if label.startswith("exclude") else label)
            blocks.setdefault(cur, [])
            if m.group(2).strip():
                blocks[cur].append(m.group(2).strip())
            continue
        blocks.setdefault(cur or "lyrics", []).append(line)
    out = {k: "\n".join(v).strip() for k, v in blocks.items()}
    return out


def canonical_sheet(lyrics: str) -> str:
    """Normalise a pasted lyric block to the canonical sheet: bare section names
    ("Verse 1 [noir groove]") become "[Verse 1 - noir groove]"."""
    out: list[str] = []
    for raw in lyrics.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            if out and out[-1] != "":
                out.append("")
            continue
        m = _HEADER.match(line)
        if m and _is_section_name(m.group(1)) and not line.startswith("["):
            name = m.group(1).strip()
            cues = [c.strip() for c in _TAGS.findall(m.group(2) or "") if c.strip()]
            if out and out[-1] != "":
                out.append("")
            out.append(f"[{name}{' - ' + ', '.join(cues) if cues else ''}]")
            continue
        out.append(line)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------- the sheet

def parse_sheet(text: str) -> dict:
    """-> {"sections": [{i, name, kind, cues, lines: [line idx]}],
           "lines": [{line, text, section, delivery, cues, words: [display words], norms: [...]}]}"""
    sections: list[dict] = []
    lines: list[dict] = []
    section_cues: list[str] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("["):
            inner = _TAGS.findall(line)
            rest = _TAGS.sub("", line).strip()
            if rest:   # "[ghost harmony] I knew too much…" - an inline cue on a sung line
                pass
            else:
                first = inner[0] if inner else ""
                name, _, cue = first.partition(" - ")
                if len(inner) == 1 and _is_section_name(name):
                    sections.append({"i": len(sections), "name": name.strip(), "kind": section_kind(name),
                                     "cues": [c.strip() for c in cue.split(",") if c.strip()], "lines": []})
                    section_cues = list(sections[-1]["cues"])
                else:
                    section_cues = section_cues + [c.strip() for t in inner for c in t.split(",") if c.strip()]
                continue
        inline = [c.strip() for t in _TAGS.findall(line) for c in t.split(",") if c.strip()]
        body = _TAGS.sub("", line).strip()
        if not body:
            continue
        if not sections:
            sections.append({"i": 0, "name": "Song", "kind": "verse", "cues": [], "lines": []})
        words = body.split()
        norms = [norm_token(w) for w in words]
        keep = [(w, n) for w, n in zip(words, norms) if n]   # "—" alone is not a word
        idx = len(lines)
        lines.append({"line": idx, "text": body, "section": sections[-1]["i"],
                      "delivery": delivery_of(inline or section_cues, delivery_of(sections[-1]["cues"])),
                      "cues": inline, "words": [w for w, _ in keep], "norms": [n for _, n in keep]})
        sections[-1]["lines"].append(idx)
    return {"sections": sections, "lines": lines}


def load_sheet(path: Path) -> dict:
    return parse_sheet(Path(path).read_text())


# ----------------------------------------------------------------------------- display tokens

_TOKEN = re.compile(r"(.*?)\|(\d+)")
_MARK = re.compile(r"\*(.+?)\*|~(.+?)~|_(.+?)_")


def display_lines(path: Path) -> list[str]:
    return [l.strip() for l in Path(path).read_text().split("\n") if l.strip() and not l.strip().startswith("[")]


def tokens(display: str, n_words: int) -> list[dict]:
    """`TEXT|n` shows TEXT for the next n sung words; text after the last `|n` is split on
    whitespace, one word each. Markers: *accent* ~strike~ _mono_. `|0` rides on the next token.
    -> [{"text", "w0", "w1" (exclusive), "style"}]; raises if the line doesn't consume n_words."""
    out: list[dict] = []
    pos = 0
    rest = display
    pending: list[dict] = []
    for m in _TOKEN.finditer(display):
        chunk, n = m.group(1).strip(), int(m.group(2))
        rest = display[m.end():]
        tok = _styled(chunk)
        if n == 0:
            pending.append(tok)
            continue
        for p in pending:
            out.append({**p, "w0": pos, "w1": pos + n})
        pending = []
        out.append({**tok, "w0": pos, "w1": pos + n})
        pos += n
    if _TOKEN.search(display) is None:
        rest = display
    for word in rest.split():
        tok = _styled(word)
        for p in pending:
            out.append({**p, "w0": pos, "w1": pos + 1})
        pending = []
        out.append({**tok, "w0": pos, "w1": pos + 1})
        pos += 1
    if pos != n_words:
        raise ValueError(f"display line {display!r} consumes {pos} words, the lyric line has {n_words}")
    return out


def _styled(chunk: str) -> dict:
    m = _MARK.fullmatch(chunk.strip())
    if not m:
        return {"text": chunk, "style": None}
    if m.group(1):
        return {"text": m.group(1), "style": "accent"}
    if m.group(2):
        return {"text": m.group(2), "style": "strike"}
    return {"text": m.group(3), "style": "mono"}
