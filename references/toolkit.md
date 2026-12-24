# The toolkit

Every command, what it reads and writes, and the constants it uses. Run with the skill's own Python:

```bash
<skill>/.venv/bin/python <skill>/scripts/sf.py <command> --project <film folder> [...]
```

Below, `sf` stands for that. Each command prints exactly one JSON object on stdout (`{"ok": true, …}` or
`{"ok": false, "error": …, "hint": …}`); progress goes to stderr. Name the project on every command. Commands read
and write only inside the film folder and never touch the source song.

## The film folder

```
<film>/
  project.json          settings and decisions (below)
  DECISIONS.md          the director's words, verbatim and dated; never edited, only superseded
  STATUS.md, status.json  where the film is, what runs, what is needed (rewritten by `sf status`)
  BRIEF.md, RUNS.md
  approvals.json        each spend approval: scope, {item: hash}, the person's words
  ledger.jsonl          every paid call: provider, model, item, job, est_usd, real_usd, status
  audio/song.<ext>      a byte-identical copy of the master
  audio/stems/          vocals, drums, bass, other (htdemucs)
  audio/windows/        clean vocal windows for sung clips (WAV sent, MP3 to listen)
  lyrics/               lyrics.txt (the sheet as sung), display.txt (as shown), style.txt, suno-prompt.md
  analysis/             transcript.json, words.json, beats.json, hits.json, report.md, earcheck/spot-N.mp4
  board/                shots.json, audit.json, sheet/page-NN.jpg, board.pdf
  plates/               prompts.md, jobs.json, inbox/, cands/<plate>/<n>.png, sheets/, picks.json, ingest.json
  clips/                <id>.json, <id>/start.png, <id>/take-N.mp4
  previs/               <shot>.json (the spec), <shot>.mp4, <shot>.first.png, <shot>.strip.jpg (Blender)
  edit/, render/, out/  the edit list, rendered frames, deliverables (roadmap.md)
```

`project.json` keys: `scale`, `fps` (24), `size` ([1920, 1080]), `duration`, `bpm_hint`, `film` (`kind`: `"lyric"`,
the default, or `"story"`; set by hand, `storyboard.md`), `lead` (`{name, canon, far, never}` or null), `cast`,
`look` (`mode`, `accent`, `style_family`, `fonts`, `hero_plate`, `density`, `texture`, `spots`, `spot_fx`,
`max_spots`),
`plates` (`provider`, `mj_params`, `openai_model`, `openai_quality`, `edit_provider`), `motion` (`provider`,
`veo_model`, `openrouter_model`, `resolution`), `budget` (`usd_target`, `usd_cap`, `motion_s`, `frozen`), `banned`,
`audio` (`tempo_range`, `downbeat_phase`, `hits.add/drop`, `name_map`), `board` (`lead_min`, `max_clips`, `pace`),
`gates` (one entry per checkpoint).

## Commands

| Command | Does | Writes |
|---|---|---|
| `sf doctor` | packages, ffmpeg, where each key comes from (never its value), network reach (ok/blocked/unreachable), the OpenRouter relay and, through it, whether the OpenRouter key can run models (`openrouter_key`), cached models, DAW Pro | nothing |
| `sf init --song F [--suno P \| --lyrics F --style F] [--brief F] [--out DIR]` | a film folder for any song; a pasted Suno prompt is split into style, voice and lyrics | the folder |
| `sf decide --project F --text "…" [--gate G --hash H]` | logs the director's words; `--gate` records a checkpoint | DECISIONS.md, gates |
| `sf status --project F [--stage --note --running --needs]` | the film's state in one page | STATUS.md |
| `sf listen all\|stems\|words\|beats\|hits\|report --project F` | the clock everything hangs off | audio/stems, analysis/* |
| `sf board draft\|set\|audit\|sheet\|show\|hash --project F` | the storyboard (`storyboard.md`); `set --plates F --replace-plates` makes the file's list the whole plate list instead of upserting | board/* |
| `sf plates book\|gen\|ingest\|sheet\|pick\|edit\|list --project F` | stills (`stills.md`) | plates/* |
| `sf plates prep --project F [--only K] [--force]` | a depth map per picked plate (Depth Anything V2 Small, Apache-2.0, from the local Hugging Face cache only; the person approves the ~100 MB download once); skips a plate whose pick hasn't changed | plates/prep/<plate>/depth.png, depth.json |
| `sf clips models\|new\|window\|lock\|estimate\|submit\|poll\|list` | moving shots (`motion-clips.md`); `new --previs` drives the camera from previs/<shot>.mp4, `new --ref IMAGE` (repeatable, reference mode only) adds image references after the start image, such as a character sheet or a set; `new --sound` gives a motion clip the scene's own sound (Seedance 2.x prices it the same as silent; `sf mix` plays it, a song-only cut leaves it out) | clips/*, audio/windows |
| `sf look --project F --image P \| --cands [--only --mode --keep --white]` | the grade: black and white, spot colour (per-hue saturation, brightness, glow), faded colour, negative (white figures on black, from a high-key plate), `--white` hues glowing white (blood) | plates/graded/*, plates/sheets/graded-NN.jpg |
| `sf previs --project F --shot S [--spec P]` | a grey-box Blender render of one shot's camera and blocking (`motion-clips.md`); an actor takes `cadence` (steps per second, 1.8) and `swing` (leg swing in radians, 0.45), about 2.8 and 0.8 for a run | previs/<shot>.mp4, .first.png, .strip.jpg |
| `sf edit build --project F` | the edit list: every shot resolved to its take (in-point, speed, hold), plate (treatment, hit) or title card; per-shot fixes from project.json `edit.shots` {shot: {clip_t0, speed, gain, lift, sound_db, sound_cents, reverse}} (sound_db and sound_cents move or retune a take's own sound in `sf mix`; reverse plays a take backwards, picture and sound); derived, never edited by hand (`roadmap.md`). With `edit.style: "comic"` also the comic book: pages of panels, fillers, the camera plan | edit/edl.json, edit/pages.json |
| `sf render --project F [--from T --to T] [--draft] [--workers N]` | the frames, a pure function of song time, in parallel and resumable; plates move by their treatment (with depth parallax when plates/prep/<plate>/depth.png exists), takes play graded, the camera punches on the track on plates only; with `edit.style: "comic"` the comic book's frames (`comic.py`) | render/frames (draft: render/draft); comic: render/comic (render/comic-draft) |
| `sf mix --project F [--from T --to T] [--name v2]` | the comic cut's sound under the master: takes made with `--sound` play their own sound while their panel plays, whooshes on the camera's moves, paper on the page turns; levels follow the song; the master is never altered, the bus gives way under the ceiling | render/mix/<name>.wav, <name>-sfx.wav, <name>.json |
| `sf render --project F --encode [--draft] [--name v1] [--from T --to T] [--audio F]` | the frames with the master (or a mix from `sf mix`): BT.709-tagged master (crf 16), review copy (crf 20), an 854-wide copy under 30 MB to send; each checked with ffprobe; `--from/--to` encodes an excerpt with the song from the same time | out/<name>.mp4, -review.mp4, -small.mp4 |
| `sf check sheets\|flash\|history --project F` | contact sheets per chapter (first, middle, last frame of every shot); WCAG 2.3.1 general flash on the encoded film; frames rendered fresh against frames rendered after others (HISTORY-INDEPENDENT) | render/sheets/* |
| `sf host put\|rm\|list [--file P --name N]` | a direct HTTPS link for a file a provider must fetch (one secret gist, `settings.local.json` → `host`) | the gist |
| `sf spend approve\|status\|freeze\|unfreeze --project F` | the spend gate | approvals.json, DECISIONS.md |

## Listening (`sf listen`)

**stems:** htdemucs through its Python API (split, overlap 0.25), written as 16-bit WAV at the song's rate. On an
Apple-silicon Mac the whole `listen all` took about 85 s for a 5-minute song (stems 13 s, transcription 48 s).

**words:** Whisper large-v3-turbo (MLX) transcribes the vocal stem with word times; the sheet's words are aligned to
the heard words by global alignment (Needleman-Wunsch; one heard word may cover two sheet words and the reverse; a
`name_map` in project.json maps names the transcriber spells differently). Long words get their start refined on the
vocal energy; words the transcriber missed are placed between their placed neighbours and flagged. Manual fixes
(`"src": "manual"` in words.json) survive re-runs. Writes `analysis/words.json`:
`words[] {i, w, line, wi, t0, t1, conf, src}`, `lines[] {line, text, section, delivery, sung, placed, t0, t1}`,
`gaps[]` (≥ 2 s), `flags[]` (most urgent first: letters, missing, order, gap, verylow, length, lowconf) and
`take_vs_sheet` (words the take seems to sing differently: the director confirms them by ear).

**Before a lip-sync prompt, align by letter.** These word times are good enough to cut on, not to sing on: on "Frozen
Love" 78 of 375 were 0.35 s or more off. `scripts/muse/align_song.py` (in the project's `tools/`) writes
`analysis/words-aligned.json` from the same words and the vocal stem in under a minute. English only: its model knows the letters A-Z.

**beats:** never one BPM. Local tempo from 16 s windows every 2 s, median-filtered into a tempo curve, then dynamic
programming beat tracking on that curve (tightness 1600, so beats stay regular). Downbeats by two votes: kick energy
and chord changes (synced on explicit beat boundaries). `analysis/beats.json`: `beats`, `downbeats`, `tempo` (the
curve), `tempo_summary` (median, range), `fit` (how well the grid explains the onsets, against the best steady grid),
`downbeat_phase`, `downbeat_votes`. Override with `audio.tempo_range` and `audio.downbeat_phase` when a check says so.

**hits:** kick, snare and hat onsets from band envelopes of the drum stem (snare and hat onsets within 45 ms of a kick
dropped); `kick_reliable` (false when kicks spread evenly across the bar, as with brushes or bass bleed); impacts
(the strongest moments, snapped to downbeats; add or drop by hand in `audio.hits`); risers that land on an impact;
fills; vocal entries; 24 fps envelopes per stem; bar energies 0–9 per stem; sections from the sheet's tags and the
aligned words, snapped to downbeats, with instrumental sections of four bars or more named on their own.

**report:** `analysis/report.md` (tempo, sections, flags, take-vs-sheet, the grid's fit) and five ear-check clips
(`analysis/earcheck/spot-N.mp4`, 960×540, the words on screen, each lit at its aligned time, unplaced words in red).
The director answers each: ok, early or late.

## The spend gate (`sf spend`)

- `approve --scope plates|clips --only ids --text "<their yes>"` records the exact hash of each item. `--scope edits
  --usd N` approves an allowance for plate edits.
- One approval pays for one run of that exact request. A retake needs a new approval of that item (`--only`).
- Every paid command checks: not frozen, approved at this hash, under the cap (`budget.usd_cap`; spent = the
  provider's reported cost when known, else the estimate; an async job counts once).
- `status`: estimates and provider-reported costs per provider. Quote only the provider's numbers as spend.
- `freeze` is the stop switch; `unfreeze --text` needs the person's words.

## Setup

`bash <skill>/setup.sh` creates `<skill>/.venv` with uv (Python 3.11) and the pinned packages in `requirements.txt`
(the toolkit plus the Google client for YouTube), builds `bin/person_masks` (Apple Vision, for the dance reference),
checks ffmpeg and runs `sf doctor`.

What the skill needs outside its own folder (keep these when moving projects off this machine):

| What | Where | Used by |
|---|---|---|
| Whisper large-v3-turbo MLX (`mlx-community/whisper-large-v3-turbo-asr-fp16`, ~1.5 GB) | Hugging Face cache (`~/.cache/huggingface/hub`) | word timing (`sf listen`) |
| Depth Anything V2 Small (`depth-anything/Depth-Anything-V2-Small-hf`, ~190 MB) | Hugging Face cache | depth parallax (`sf plates prep`) |
| htdemucs (~80 MB) | `~/.cache/torch/hub/checkpoints` | stems (`sf listen`) |
| API keys (OpenAI, Gemini, OpenRouter) | environment, macOS Keychain (service `songfilm`) or `~/.config/songfilm/keys.env` | plates, clips |
| YouTube OAuth token(s) | `~/.config/songfilm/youtube-token-<channel>.json` | `scripts/youtube` |
| OpenRouter relay and the reference host (gist) | `settings.local.json` (this machine only) | Seedance from a network that blocks OpenRouter; `sf host` |

Models download on first use when missing. On a network that intercepts TLS a download can fail, so don't delete a
model on the assumption it can be fetched again.
