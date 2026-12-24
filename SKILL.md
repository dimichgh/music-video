---
name: music-video
description: Make music videos and visual albums, and release them on YouTube. Two modes. (1) A film cut to one recording (lyric, story or performance; an existing song, a Suno song or a DAW Pro song) with measured listening, a storyboard with an audit, stills from gpt-image or Midjourney, motion from Veo, Seedance or Meta Muse Video 2 with lip sync, a spend gate and six checkpoints where the person decides; story films with continuing characters, 3D drafts, continuity checks, free repairs and several versions. (2) A visual album for club music (afro, deep, any house or electronic): a world per track, stills moved in code to the measured beat and phrasing (depth parallax, beat pulses, zoom chains, kaleidoscopes), a few generated clips, a vertical Short per track, and one continuous album video with chapters. Also: splicing a real dance into a film from a faceless grey-box reference (Seedance reference mode) and checking it lands on the beat; YouTube upload that survives dropped or intercepted connections, schedules, releases, re-cuts with every link repointed, credits and album links. Use when asked to turn a song or an album into videos, make visualizers, Shorts or a full-album video, put a dance into a music video, upload or schedule music videos on YouTube, or continue a songfilm or visual-album project.
---

# music-video

Music videos made by an agent (the production) with a person (the director) deciding at checkpoints. Built from three
productions: "I Knew Too Much, a Dead Man Used to Say" (a story film, comic-book cut; the songfilm toolkit, adapted from
the Claudia skill and wiki by anabology) and the album "Life" by dimasmusic (nine afro and deep house visuals, Shorts,
a 45-minute album video, a Georgian dance spliced into one film, all released on YouTube) and "Frozen Love" by dimasmusic (a
story film with two leads, a singer and a flash mob, drafted in 3D and filmed with Muse Video 2). `examples/life/` is the
album's settings, prompts and recipes, kept as a worked example.

| Mode | When | Read |
|---|---|---|
| Film for one song (lyric, story, performance) | a song with words to illustrate or a story to tell; a lead on camera; lip sync | this page, then `references/start.md` |
| Story film from generated shots | continuing characters, places and props across many scenes; 3D drafts; repairs; several versions | also `references/film-production.md` and `references/muse.md` |
| Visual album / visualizer | club music, instrumental or vocal; no literal illustration; many tracks with one look | `references/album-house.md` |
| A real dance in a film | the person brings a dance recording that fits a stretch of the song | `references/dance-reference.md` |
| Release on YouTube | upload, schedule, go public, replace a cut, credit, link the album | `references/youtube-release.md` |

The folder: `scripts/sf.py` + `scripts/sf/` (the songfilm CLI), `scripts/album/` (the visual-album tools),
`scripts/dance/`, `scripts/youtube/` (upload with resume, release, relink, credits, album links, records),
`scripts/recipes/` (the album's production steps as runnable scripts), `scripts/kit.py` (where things are: the skill,
the album, its `album.json`, the channel token). Nothing outside this folder is needed except the keys, the YouTube
token and the downloaded models (`references/toolkit.md#setup`).

## Start

```bash
S=<this skill's folder>
$S/.venv/bin/python $S/scripts/sf.py doctor                     # first: what works on this machine
$S/.venv/bin/python $S/scripts/sf.py init --song "<song.wav>" --suno pack.md      # or --lyrics sheet.txt [--style s.txt]
$S/.venv/bin/python $S/scripts/sf.py listen all --project ~/Documents/songfilm/<slug>
```

No `.venv` yet: `bash $S/setup.sh` (also builds `bin/person_masks` and installs the YouTube client). `init` makes the film folder (default `~/Documents/songfilm/<slug>`) with a
byte-identical copy of the song; the source file is never touched. An existing song goes straight to listening;
making a new one is `references/song.md`. Then hold the first conversation (`references/start.md`): every question in
one message, each with a default, plus three pitches.

Below, `sf` means `$S/.venv/bin/python $S/scripts/sf.py`. Every command prints one JSON object; name the project on
every command (`--project`). Run long steps (`listen all`, `clips poll --wait`) in the background.

## The rules that carry the quality

1. **Six checkpoints, nothing else asks.** Concept · the song by ear · the lead · the board · prompts before spend ·
   v1. Show one artefact, ask one question with a default, record the answer verbatim (`sf decide`).
2. **Measured, not eyeballed.** Words timed by alignment and checked by ear before the board; cuts on a beat grid that
   follows the song's tempo curve; the copied audio of a sung take compared with the song (whether the *lips* fit is the
   director's call, never a score); spend from the provider's bill.
3. **Every line gets a picture or graphic that explains it** in a lyric film (the default). A story film
   (project.json `film.kind: "story"`) follows story beats cut to the song's sections and hits instead, with no lyrics
   on screen unless the person asks. Either way one through-line device runs through every shot.
4. **Fix the source, never the frame.** A wrong picture gets a new prompt, a re-roll or an edit, and what was built on
   it is re-made.
5. **Silence never approves spending.** Nothing spends without a locked prompt and the person's recorded yes; one yes
   pays for one run; a pilot clip before any batch; a quality complaint freezes all spending (`sf spend freeze`).
6. **Never alter an image to get it past a filter.** A decline is free and final on that service.
7. **Keys stay secret:** read only into request headers, never printed, logged or written to the film folder.
8. **Respect the network you're on.** If a service is blocked here, run its jobs on another machine the person owns
   (`references/providers.md#openrouter-through-another-machine`); don't route this machine's traffic around a filter.

## Stages

| Stage | Commands | Read |
|---|---|---|
| Brief, concept | `sf init`, `sf decide --gate concept` | `references/start.md` |
| Song (only when making one) | Suno pack by hand, or DAW Pro's MCP tools | `references/song.md` |
| Listening and the ear check | `sf listen all`, `analysis/report.md`, `analysis/earcheck/*.mp4` | `references/toolkit.md` |
| The lead (or the world): canon, four test plates | `sf plates book/gen/ingest/sheet/pick` | `references/stills.md` |
| Storyboard and audit | `sf board draft/set/audit/sheet` | `references/storyboard.md` |
| Plates | `sf plates …` (Midjourney: the person runs `plates/prompts.md`, drops files in `plates/inbox`) | `references/stills.md` |
| Clips | `sf clips models/new/window/lock/estimate`, `sf spend approve`, `sf clips submit/poll` | `references/motion-clips.md` |
| Edit, render, checks, encode | `sf plates prep` (depth), `sf edit build`, `sf render [--draft]`, `sf check sheets/flash/history`, `sf render --encode` | `references/roadmap.md` |
| The comic-book cut and its sound | project.json `edit.style: "comic"` + `edit.comic`, `sf edit build`, `sf render`, `sf mix`, `sf render --encode --audio` | `references/roadmap.md` |
| Sync check, covers, lyric gate, pace, the reviewer, 9:16 | specified, not built yet | `references/roadmap.md` |

## With or without a lead

A lead on camera is identity **text** (a full form for close shots, a short far form for wide shots, age and
ethnicity pinned, never "young"), tested on four plates before any batch. On-camera singing needs lip sync: Seedance
2.x on OpenRouter with the clean vocal window at an HTTPS URL. Without that, sung lines become shadows, backs,
silhouettes, hands and type, and Veo carries the motion. Muse Video 2 (OpenRouter) also lip-syncs: a chest-up
close-up with the vocal stem alone as `@Audio1` (`references/muse.md`). With no person on screen, the canon becomes a world canon:
places, props, palette, the device.

## Providers

gpt-image (OpenAI) for stills by API; Midjourney by hand; Veo (Gemini API) for motion without lip sync; OpenRouter for
Seedance and Muse Video 2 lip sync and other models, directly or through an SSH relay on another machine (`settings.local.json`). Keys:
environment variables, the macOS Keychain (service `songfilm`) or `~/.config/songfilm/keys.env`. Prices, request
shapes and the relay: `references/providers.md`. DAW Pro (optional) is a listening room and a song generator; its
tempo readout is one average, never the grid.

## Where to look

| Need | Read |
|---|---|
| Checkpoints, scales, spending, the first conversation | `references/start.md` |
| Every command, the film folder, analysis files, constants | `references/toolkit.md` |
| Keys, prices, API shapes, the relay, hosting a vocal window | `references/providers.md` |
| The lead's canon, plates, Midjourney and gpt-image | `references/stills.md` |
| Shots, graphics, story films, cut rhythm, the audit, the board sheet | `references/storyboard.md` |
| Moving shots, prompts like a script, lip sync | `references/motion-clips.md` |
| A whole story film: drafts, first and last frames, continuity, crowds, repairs, the edit list, versions, vertical Shorts | `references/film-production.md` |
| Muse Video 2 and Muse Image 2: access, audio copy, lip sync, flash-mob dance, realistic story acting, faces and casting, the critic | `references/muse.md` |
| Action, camera moves, cuts inside a clip, coverage, realism in the edit | `references/action-and-camera.md` |
| Making a song (only when there isn't one) | `references/song.md` |
| The edit, the renderer, the checks; what is specified but not built (sync check, covers, lyric gate) | `references/roadmap.md` |
| What went wrong, and the rule each failure left | `references/failures.md` |
| The visual album: worlds, plates, zoom chains, the flow renderer, clips, Shorts, the album video, `album.json` | `references/album-house.md` |
| A real dance spliced in: grey-box reference, Seedance reference mode, beat check, the dance Short | `references/dance-reference.md` |
| YouTube: upload with resume, metadata, AI label, schedule, release, re-cuts and relinks, credits, records | `references/youtube-release.md` |

## Credits

The visual-album and YouTube tools come from the "Life" production (2026-11). 
Method adapted from the Claudia wiki and skill (claudia.gallery) by anabology: the six checkpoints, the board audit,
script-like clip prompts, the clean vocal window and measured lip sync, and most of the failure rules come from the
three Claudia films. songfilm generalizes them to any song and any lead and adds the toolkit. Credit "method adapted
from the Claudia wiki by anabology" in any making-of.
