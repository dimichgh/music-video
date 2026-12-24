# Muse Video 2 and story-film tools (from "Frozen Love", 2026-12)

Copy these into `<project>/tools/`; they expect the film folder at `<project>/film` (made by `sf init`). Run the Python
ones with the skill's Python (`$S/.venv/bin/python`); `muse.py` needs only the standard library.

```bash
mkdir -p tools/bin && cp $S/scripts/muse/*.py $S/scripts/muse/*.swift tools/
for t in faces people slowmo; do swiftc -O tools/$t.swift -o tools/bin/$t; done      # slowmo needs macOS 26
```

| Tool | What it does |
|---|---|
| `muse.py` | uploads; Muse Image 2 (`mimage` through OpenRouter, `image` at Meta), gpt-image (`oimage`); Muse Video submit/poll through OpenRouter (the default), Meta or a reseller (`--via beat`, see `references/providers.md`); a budget gate against `project.json` `budget.usd_cap`; a ledger line for every paid call. Every paid call needs `--approved "<the person's words>"`; `--dry` shows the request without sending it |
| `critic.py --clip ID [--take N]` or `--image PATH` | `sheet.jpg`, `faces.jpg`, `report.json`: eyes to the lens, motion, beat, people count. Ignore its lips number |
| `check_take.py` | the audio copy against the song window, and a review copy with the master remuxed |
| `align_song.py` | letter-level word times -> `film/analysis/words-aligned.json`; run it before any lip-sync prompt (English only) |
| `lip_choice.py OUT T0 T1 CLIP...` | numbered takes of one line with the song, for the director's pick |
| `lip_strip.py CLIP OUT.jpg` | the mouth every second frame with the word sung then |
| `cut.py status\|render` | the film from `film/edit/timeline.json` + `film/board/shots.json`, frame-exact, with `--version` |
| `flash.py FILE...` | the flash-safety check on any finished file, Shorts too |
| `slowmo slow IN.mov OUT.mov` | 4x frames by Apple's on-device interpolation, for slowing a phrase. Its `sr` mode is super resolution: never on faces |

Clip specs live in `film/clips/<id>.json`: `duration`, `ratio`, `images`, `videos`, `audios` (`{path, t0, t1}` windows),
`prompt`, and optionally `people` (how many should be seen) and `reseller_ok` (the person's words).

`cut.py` reads the board `sf board` writes (`id`, `t0`, `t1`, `set`, `framing`, `action`). `timeline.json` maps a shot id to `{"kind": "clip|draft|still|freeze", "world", "src", "in": seconds, "ok"}`. A scene cut
finer than the board is one entry with `"_covers": [shot ids]` and `"cuts": [{"src", "from": frame, "frames"}]`.
`"_versions": {"name": {entries that differ}}` makes a second version.

What works and why: `references/muse.md`, `references/film-production.md`.
