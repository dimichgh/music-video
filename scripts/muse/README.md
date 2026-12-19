# Muse Video 2 tools (from "Frozen Love", 2026-12-18)

Copy these into `<project>/tools/`; they expect the film folder at `<project>/film` (made by `sf init`).

- `muse.py`: uploads, Muse Image (Meta direct), gpt-image (`oimage`), Muse Video submit/poll through OpenRouter
  (`--via openrouter`, the default) or Meta direct, a budget gate against `project.json` `budget.usd_cap`, and a
  ledger line for every paid call (`film/ledger.jsonl`). Every paid call needs `--approved "<the person's words>"`.
  Clip specs live in `film/clips/<id>.json`: `duration`, `ratio`, `images`, `audios` (`{path, t0, t1}` windows),
  `prompt`.
- `critic.py --clip ID [--take N]` or `--image PATH`: `sheet.jpg`, `faces.jpg` and `report.json` (lens, motion, lips,
  beat). Needs `bin/faces`.
- `faces.swift`: build with `swiftc -O faces.swift -o bin/faces`. It prints one JSON line per frame with yaw, pitch,
  roll, mouth, eyes and horizontal gaze, from Apple Vision.
- `check_take.py`: checks the audio copy against the song window and writes a review copy with the master remuxed.

What works and why: `references/muse.md`.
