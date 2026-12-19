# The visual album (club music)

For house, afro, deep, techno or any club track, vocal or not: the picture follows the music's measured structure
instead of illustrating words. Every track gets its own world; stills are moved in code to the beat and the phrasing;
a few generated clips add life; each film gets a vertical Short; the album gets one continuous video with chapters.
Built for the album "Life" (nine tracks, 117 to 125 BPM, 45 minutes; `examples/life/`).

## The album folder

```
<album>/
  album.json                 the album: worlds per track, style lines, channel, text templates  (examples/life/album.json)
  prompts/plates/<slug>.json [{plate, tags, prompt, pilot?}]   the stills, in story order
  prompts/chains/<slug>.json {base, steps[]}                   the zoom chain
  prompts/clips.json         {slug: [[plate, model, motion prompt], ...]}
  <slug>/                    one songfilm project per track (sf init), in album order
  album/                     the continuous album video
  review/                    contact sheets
```

Every album tool finds the album from `MV_ALBUM=<album>` (or the nearest folder above holding album.json):

```bash
S=<this skill's folder>; export MV_ALBUM=<album>; PY=$S/.venv/bin/python
```

## album.json

- `album`, `artist`, `channel` (shown in the end credit), `channel_handle` (in records), `album_video` (once the album
  video is up: every film and Short then links it), `youtube.token`.
- `style`: one line added to every still prompt (Life: cinematic Afro-surrealist fine-art photograph, vast negative
  space, every figure a distant silhouette with no visible face). `no_text`: the ending of every prompt.
- `device`: the through-line that appears in every world (Life: the ring of light that breathes with the kick).
- `tracks`: one world per slug, in album order: `n` (as shown: "01", "4.5"), `hour` (the light: "storm-violet night",
  "gold sunrise"), `palette` (4 hex, dark to light; [2] is the accent), `particles`, `ring` (the device in this world),
  `test` (the world-test plate prompt), `suffix` (added to every plate prompt of the track); optional
  `description_extra` (paragraphs for this film's description).
- `hero`: the plate a track's thumbnail uses (default world-test). `clip_tail`: added to every clip prompt.
- `project_defaults`: written into each project.json by setup_projects.py (look, plate provider, budget).
- `text`: every title, description paragraph and tag list, as templates with `{title}`, `{artist}`, `{album}`, `{n}`,
  `{hour}`, `{bpm}`, `{tag}` (#TitleInCamelCase), `{title_lower}`, `{album_lower}`, `{album_video}`, `{channel}`:
  film_title, film_intro, film_album_link, look, credits, film_hashtags, film_tags, short_title, short_intro,
  short_album_link, short_hashtags, short_tags, album_title, album_intro, album_hashtags, album_tags, end_credit.

## The steps

| Step | Command | Notes |
|---|---|---|
| Projects | `sf init --song <track.wav> --out $MV_ALBUM/<slug>` per track, `sf listen all --project …` | stems, words, the beat grid |
| Structure | `$PY $S/scripts/album/house_analysis.py <project> …` | analysis/house.json: per-bar stem energy, sections (intro, build, groove, vocal, breakdown, drop, outro) on 4-bar phrases, key, sung lines |
| Concept | pitch 3 looks, the person picks one; write album.json worlds | Life: "Golden Hour Ritual" — the light moves from a violet storm at night through dawn to a firelit golden hour |
| Set up | `$PY $S/scripts/album/setup_projects.py` | project.json look/budget per album.json, books each world-test plate |
| Pilot | one track all the way through first (stills, chain, render, check), then the rest | the person sees one finished film before the batch spend |
| Stills + chains | `zsh $S/scripts/recipes/stills.sh "<the yes, verbatim>"` (or `album/plates_run.py`, `album/zoomchain.py` per track) | gpt-image through `sf plates gen`: every call passes the spend gate |
| First cut (v1) | `zsh $S/scripts/recipes/finish.sh` | picks, depth prep, `flow_edit.py`, `flow.py render/encode`, flash check, `publish_prep.py` |
| Clips | `$PY $S/scripts/album/clips_rollout.py --text "<the yes>"` | about 2 per film; Veo 3.1 Fast at 1080p, Seedance 2.0 at 720p; 8 s each, played at half speed |
| Second cut (v2) | `zsh $S/scripts/recipes/finish_clips.sh` | clip_prep, edit with clips, render into render/flow-v2 (v1 kept), Shorts, sidecars |
| Album video | `$PY $S/scripts/album/album.py all` | endless (re-render the end-card stretch of every film but the last), assemble, encode, flash, publish |
| Look | `album/film_sheet.py --frames=flow-v2 <slug>`, `album/sheet.py <slug>` | one frame per shot / every picked plate, in review/ |
| Release | `references/youtube-release.md` | |

## The edit (flow_edit.py) and the renderer (flow.py)

Pacing follows house phrasing (a bar is about 2 s): drum-less sections hold 8-bar shots with depth dissolves; builds
4-bar shots; full sections 4-bar shots cut on the downbeat; the first 8 bars after a breakdown 2-bar cuts. Into a drop:
a zoom-through landing on its downbeat; into the groove from a build: a flare. One 4-bar kaleidoscope sits mid-way
through each long full section (at most two per film). The zoom chain takes the longest drum-less stretch.

The renderer draws each frame as a pure function of song time: depth parallax on every still, a zoom pulse on every
beat (downbeats stronger, scaled by the drum envelope), highlights that bloom on the kick, light leaks that follow the
vocal, the world's particles and grade, grain; the title over the first shot and the credits over the last.

- **The pulses follow the beat grid, not detected kicks.** The kick detector found clean kicks in four of nine Life
  tracks; the grid and the drum energy give one consistent feel everywhere.
- **It resumes by skipping frames that already exist** in the output folder. To re-render a stretch, delete those
  frames first (or render into a new folder).
- **Another cut is another edit file:** `FLOW_EDL=flow-v3.json` renders edit/flow-v3.json; render into its own folder
  (`--frames flow-v3`). Frames outside the changed shots are identical, so copy them (`cp -c`) from the earlier cut and
  render only the changed span (recipes/dance.sh does this).
- **Clip shots:** `speed` (0.5 = half speed), `clip_t0` (start offset), `skip` ({frames, over}: drop whole frames to
  re-sync), `move` ("hold" = base zoom and beat pulse only). A clip's camera moves at 60% of its `amp`.
- Encode writes `out/<name>.mp4` plus `-review` and `-small` copies, each checked with ffprobe; every `"ok"` in
  `out/<name>-encode.json` must be true (Life's recipes counted 4).

## Rules from Life

- **Never literal.** The sung images (rain, a river, a bending tree, a seed under stone, fire, light through cracks)
  appear as symbols in each world, never as an illustration of a line. No text in any image.
- **Silhouettes only:** every figure is distant and faceless. It suits the look and keeps Seedance's real-person
  filter from declining.
- **No flashes.** Every film and Short passes `sf check flash` (WCAG) before upload; clip prompts ask for steady
  light and no lightning strikes.
- **Keep every version:** v1 (stills), v2 (clips), v3 (a dance) each get their own edit, render folder and out files;
  an earlier upload stays on the channel (private or unlisted) when a new cut replaces it.
- **Cost:** nine films with all their stills, zoom chains and 15 clips came to $27.39 (per-film cap $3.30). A 15 s
  Seedance 2.0 clip at 1080p with a reference video costs $6.86 (input seconds are billed too).
