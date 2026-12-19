# Example: the album "Life" (dimasmusic, 2026-11)

Nine afro and deep house tracks, 45 minutes. Made with this skill's visual-album mode and released on YouTube
(@d-mass-music) on 2026-11-28; song 01 carries a Georgian dance spliced in from a grey-box reference.

| File | What |
|---|---|
| `album.json` | the album's settings: the nine worlds, the style lines, the channel, and every title, description and tag as templates. Generating the films' and Shorts' YouTube text from it reproduces what was uploaded word for word (checked 2026-11-29) |
| `prompts/plates/`, `prompts/chains/`, `prompts/clips.json` | the stills, zoom chains and clip prompts per track |
| `ANALYSIS.md` | the measured structure of the nine tracks and what it meant for the pictures |
| `recipes/` | the scripts as they ran during the production, with the paths of the time (`~/Views/life-album/tools`, `~/Views/songfilm`). Kept for the record; the runnable versions are `scripts/recipes/` |
| `recipes/write_specs.py`, `recipes/edl_v3.py` | the one-off generators for the prompts and for 01's dance cut (`scripts/dance/splice.py` replaces the latter) |

The project folders (`<album>/<slug>/`, the renders and the uploads) are not part of the skill: they lived in
`~/Documents/songfilm/life/`. To work on that album again, put album.json and prompts/ at the album folder's root and
run the tools with `MV_ALBUM=<that folder>`.

What happened on YouTube, and the decisions behind it, are in the album folder: `album/RELEASE.md`, each film's
`RUNS.md` and `STATUS.md`.
