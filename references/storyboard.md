# The storyboard

Method adapted from the Claudia wiki (claudia.gallery) by anabology.

The board decides the film: each shot's time, words, place, action, camera, what moves, and the graphic that explains
its line. Plates, clips and the edit all read it from `board/shots.json`, written only through `board` commands that
check every value; never hand-edit it. Below, `sf` is `<skill>/.venv/bin/python <skill>/scripts/sf.py`; every command
names its film with `--project <film>`. Run `listen` first: the draft cuts on `analysis/beats.json`.

## Design before shots

- **The treatment** (`treatment`; this and the next two go in with `sf board set --project <film> --meta meta.json`):
  one paragraph on what the film is.
- **The through-line device** (`device`): one object every shot carries, and that escalates (the Claudia films: a
  split-flap countdown, a safety card with a rope-load readout, a whole desktop OS). The audit fails until both exist.
- **The chapter map** (`chapters`): `[{name, t0, t1, set, light, accent}]`, plus a `beat` in a story film, drawn on
  the sheet's cover.
- **Plants and payoffs** (a payoff's object is on screen before it is sung), and **open questions** for the person:
  likenesses, taboos (into project.json `banned`), anything you invented.

## A shot

| Field | What | Rule |
|---|---|---|
| `id`, `t0`, `t1` | `s001`…, seconds | cuts on beats; shots tile the song; ids fixed once the person has seen them |
| `section`, `lines` | the beat-map section; lyric lines whose words start here | computed |
| `set` | the place, concretely: "an all-night laundromat, one flickering tube", not "a laundromat" | |
| `lead_on_screen` | the lead is recognisable: face, figure or back view | hands and props are inserts |
| `framing` | ECU · CU · MCU · MS · MWS · WS · FS · EWS · OTS · INSERT · POV · AERIAL | |
| `action`, `camera` | what happens, the reaction, the end state; one camera move tied to a sound | |
| `motion_tier`, `treatment` | still · plate3d · motion · sung · design; the 2.5D move family | see "What moves" |
| `plate`, `clip` | a key from `board.plates` (null only on `design`); the clip, written by `clips new` | |
| `type`, `devices` | `[{line, mode, text, placement}]`; `[{kind, line, key, anchor, params}]` | the explaining graphic is a device with a `line` |
| `transition_in`, `chrome`, `accent` | `cut` or a motivated device; what the through-line device shows; hex | |
| `hit`, `moment`, `notes` | a declared hit equal to `t0`; a label shared by shots of one continuous moment; the person's notes, verbatim | |

`board set` refuses the whole write on an unknown framing, tier, type mode or timing key, a device without a `kind`, a
plate missing from `board.plates`, a `prompt` on a shot (prompts live on plates), or placeholder text other than the
draft's bare `TODO`. Each write sorts shots, snaps each `t1` to the next `t0`, recomputes `lines` and `used_by`, and
prints the board hash. Lines count from 0, as in `analysis/words.json`; `sf board show` lists them per shot.

## Words and graphics, line by line

Every voiced line is typed in each shot where its words start, and keeps one mode and position across a cut. Type is
composition, never karaoke. Modes: `subtitle` (sung lines), `coverline` (spoken lines in the plate's empty field),
`masthead` (payoffs, numbers), `stack` (one word per row), `mass` (a wall of micro text, the sung line still drawn),
`title`, `surface` (on a sign, screen or label in the scene), `none` (untyped on purpose; does not count as typed). A
board `default_type` (via `--meta`), or project.json `look.lyrics.mode: "off"`, stands in for missing type.

Every lyric line also gets one graphic that explains it, for anyone who doesn't know the reference. It shows what the
line means (the chart a number implies, the interface a joke is about, a label, a counter); it is drawn from the thing
in frame (in CLODYSSEY a line counting forty plays became forty tally marks cut into the mast); it enters on the word
that names it and moves in beats (counters roll on sixteenths, crops cut on eighths); it escalates, with its sources
in micro-type; it is real, never clip-art; and it reads in one glance on a phone.

| The line is | The graphic |
|---|---|
| a number | a counter, chart, tally or gauge |
| a claim or a category | a classifier tag, label or stamp |
| a process or a place | a plot, leader lines, a departures board, a spec sheet |
| speech or tech | a chat, a terminal, a voice trace |
| a correction | a strike-through or a redaction |

Use six kinds or more (warned below six), never one kind on three lines in a row (check by eye), and give each graphic
a one-line `params.what` for the sheet. Timing keys: `W` a word's time, `B` the beat grid, `H` a track event (kick,
snare, impact, riser, fill), `F` a fixed song time, `T` a keyframe on a take's own frames. A sparse film, where the
person asked for stillness, sets project.json `look.density` to `"sparse"` and logs their words with `sf decide`.

## Story films

A lyric film (the default) types and explains every line, as above. A story film uses the song as its score: the shots
tell their own story (a chase, a fight, a rescue, a betrayal) cut to the song's sections and hits, with no lyrics on
screen unless the person asks. Ask which before any board is built (start.md); for a story film set project.json
`film.kind` to `"story"` (no command writes it) and log the person's words with `sf decide`.

- **Chapters carry the story.** Each chapter gets a `beat`, what happens in it ("he takes the file and runs"). The
  `story` gate fails while `chapters` is empty or a chapter's beat is missing or a placeholder.
- **The device is a MacGuffin:** an object that changes hands, carried by every shot ("the yellow file"). The audit
  still fails without `device`.
- **Action on the hits.** Land each blow, shot or slammed door on an impact (`analysis/hits.json`) or a downbeat; the
  cut rules are the same.
- **The song's meaning, never its pictures.** Read each line for what it means (idiom, metaphor, simile) and let that
  shape the story: who is framed, who betrays whom, how it ends. A figure of speech never becomes a prop or a set: a
  newsman who smiles as he buries the singer is a smear on the news, not a grave; knowledge likened to a loaded gun
  in a coat pocket is knowledge, not a revolver. No shot is designed from a line, and every beat makes sense
  with the sound off. Write the reading down and settle it with the person before the board: one story board built
  partly on stills from a lyric board carried eight literal readings, the whole finale among them.
- **What the audit skips:** the `words_typed` and `graphics` gates. The lead may be off screen for four bars before it
  warns (two in a lyric film), since a story cuts away to its other characters; the share gate (`board.lead_min`) is
  unchanged. `stats.film` says which kind the audit read.
- **The sheet and the book:** a card shows the section and `camera:` in place of the lyric and the graphic, the cover
  lists each chapter's beat, and `plates/prompts.md` leaves out the lyric.

**Rebuilding a board** (a lyric board turned into a story, say) is one `board set`: the new shots whole (`--from` with
`{"shots": [...]}`), the plates the new board keeps (`--plates plates.json --replace-plates`) and the new `--meta`.
Copy each kept plate's entry whole, prompt and refs verbatim, so its job hash, candidates, pick and approval stay
valid, but first check which line each kept plate was drawn for, and re-plate any that pictures a figure of speech.
A shot keeps its clip link through a rebuild while it keeps its plate. Give the new shots ids from a fresh range
(s101 on, say), so none collides with an old clip (`c-<shot>`,
`w-<shot>`) or a previs file named by shot. Sent alone, `--replace-plates` is refused while a shot still names a
dropped plate; `board draft --force` is no way to rebuild either: it numbers from s001 again and empties the plates.

## The hook

People meet the film muted in a feed and decide in about a second. At 1.0 s the frame shows the lead (or the film's
anchor) and one readable line stating the premise. No black frames, no slow title card; the premise on screen by 3 s;
one new piece of information per bar of the intro, nothing sung early; the first joke or turn by about 10 s; a cold
open's words on screen from 0:00. If the key line can't be read on a phone in a freeze frame, enlarge it first.

## Cut rhythm

`board draft` cuts each section at a pace (seconds per shot), always on beats: a cut at each section start, then the
beat nearest the pace that keeps words whole, preferring downbeats and line starts. Creative fields start as `TODO`;
`--force` redrafts and keeps the old board as `shots.prev.json`. Default paces: intro 3.0, verse 2.5, pre 2.0,
chorus 2.4, post 2.4, bridge 4.0, breakdown 2.0, drop 1.6, outro 4.0, instrumental and other 3.0; override them per
section name or kind in project.json `board.pace`. Measured in the Claudia films: ESCAPE VELOCITY cut 141 shots in
306 s (mean 2.17 s, median 1.83 s, about a bar at 131.5 BPM): intro 1.33 s, spoken verse 1.62, sung chorus 2.69,
bridge 2.25, drop 1.58, outro 4.40. CLODYSSEY cut 94 in 190 s.

1. Every cut within 0.03 s of a beat, or on a declared hit (set the shot's `hit` to its `t0`); section changes on
   downbeats or impacts. To keep a word whole, move a cut at most 0.028 s; a held note that straddles is typed twice.
2. Cut rate follows the energy. One project put its busiest picture on its quietest music and was re-animated; the
   calm rebuild ran 0.47 cuts a bar, a 4.0 s mean shot, straight cuts on bar lines.
3. Hold sung close-ups 2–4 s so the lip sync settles; cut faster in spoken verses and drops.
4. Move a cut by setting the later shot's `t0`; merge or split by resending all shots as `{"shots": [...]}` (no delete).
5. Action beats are covered, not shot once: a chase leg, a fight exchange or a gunfight is 3–6 shots of 1–4 beats
   (wide for geography, a handheld medium, a POV or over-the-shoulder, a one-beat insert, a reaction), about 2 s on
   average at the peaks. One Seedance generation can hold 2–4 of them as cuts: write them on the motion shot as
   `"cuts": [{"beats": 6, "framing": "WS", "camera": "handheld, running backward", "action": "…"}, …]` (beats summing
   to the shot's length; the sheet prints them, `board set` checks them). Templates and rules: `action-and-camera.md`.

## The lead's share

With a lead (project.json `lead` set): on screen at least 70% of the runtime (`board.lead_min`). ESCAPE VELOCITY
reached 83%; CLODYSSEY planned 60% around a second main character; above 85% the audit warns. Count honestly, never go
more than two bars without the lead (four in a story film), and raise the share by converting prop inserts (the prop
in the lead's hand, the lead reflected in it), never by relabelling. The lead sings on camera for most sung words: 62%
in ESCAPE VELOCITY.

With no lead (`lead` null) the share gate and the two-bar warning are off. Choose an anchor (a place, a hero object, a
figure never seen clearly, the type itself) and board it like a lead: on screen most of the time, never gone longer
than two bars. To have the audit count it, register it as the lead (stills.md, "No lead").

## What moves, and what it costs

| Tier | What | Cost | Audit |
|---|---|---|---|
| still | a plate moved in code: crops on eighths, stills swapped on beats | free | |
| plate3d | a plate with depth, moved by a `treatment`, never a slow zoom; most non-hero shots | free | a treatment, never the same twice in a row |
| motion | a 4–12 s clip from the plate: a turn, a fall, fabric, water; no mouth forms words | per second | a shot over 12 s fails |
| sung | a clip whose audio reference is the clean vocal of its window | per second, plus covers | the shot fits one window (at most 8 s) and starts outside a word |
| design | pure motion design, no plate | free | the only tier with `plate: null` |

- **A sung shot can be shorter than its window.** The window is 4–8 s of one sung phrase (`clips new` starts it in the
  gap before the first word); the shot uses the part it needs, so a 2.4 s chorus shot is fine, and a shot over 8 s is
  split. Chain windows with alternating framings so a cover cut looks designed (the Claudia films' sung chorus shots
  averaged 2.69 s). Veo cannot lip sync; sung clips go to Seedance on OpenRouter.
- **The budget gate is off until set.** It reads project.json `budget.motion_s` (motion and sung shot seconds) and
  `board.max_clips`: null by default, and no command writes them, so set them in project.json from the person's money
  answer. Prices come from `sf clips models` and `sf clips estimate --project <film>`. Generated seconds ran 1.9x the
  cut in ESCAPE VELOCITY (47 clips, 224 s planned, 421 s generated) and 2.0x in CLODYSSEY; allow about 60% more sung
  seconds for covers. Over budget, demote the weakest motion shots to plate3d.

## Plates on the board

`sf board set --project <film> --plates plates.json` upserts `[{plate, set, prompt, aspect}]` by key (lowercase,
digits, dashes; a real prompt); stills.md covers the prompts. One image per shot: a plate on two shots fails unless both
carry the same `moment`. Two clips never start from one frame: start the second from a sibling candidate or the last
frame of the clip before (`clips new --start <image>`). An unused plate stays and warns; `--replace-plates` makes the
file's list the whole of `board.plates`, dropping the rest (see "Story films" for a rebuild).

## The audit

`sf board audit --project <film>` writes `board/audit.json` and prints `ok`, the hash, failing gates, warnings, `stats`
(`film`: `lyric` or `story`) and `clips_to_make` (a `clips new` line per moving shot without a clip). Run it after
every edit. It exits 1 when a gate fails (`ok` is false); the board goes to the person only when `ok` is true.

| Gate | Fails when | Fix |
|---|---|---|
| tile | the first shot doesn't start at 0, the last misses the song's end by over 0.05 s, or shots gap or overlap | extend a neighbour |
| cuts | a cut over 0.03 s from a beat, unless it lands on an impact in `analysis/hits.json` or the shot's `hit` equals its `t0` | move it to the beat named |
| words_typed | a lyric film: a line voiced in a shot is missing from its `type` | type it, same mode and position |
| graphics | a lyric film: a voiced line no device names (a warning when density is sparse) | add one |
| story | a story film: `chapters` empty, or a chapter's `beat` missing or a placeholder | write what happens in it |
| lead_share | with a lead: on-screen share under `board.lead_min` | convert prop inserts |
| motion_budget | motion and sung shot seconds over `budget.motion_s`, or more such shots than `board.max_clips` | demote to plate3d |
| clip_windows | a sung shot over 8 s or starting inside a word; a motion shot over 12 s | split, or move the cut |
| plates_unique | a plate on shots without one shared `moment`; two clip files with one start image | a sibling or a new plate |
| banned | a project.json `banned` word anywhere in the board | rewrite |
| treatments | a plate3d shot without a treatment, or one repeated on consecutive plate3d shots | pick another |
| spots | a shot's grade keeps more spot colours than `look.max_spots` (a chapter over it is a warning) | drop a hue, or move the shot |
| todo | a shot's `set`, `framing`, `action`, `camera` or `motion_tier` unwritten, no plate off `design`, or the board's `treatment` or `device` unwritten | write it |

Warnings, never failures: a sung shot's plate prompt with a mic, hand or hair at the mouth or lips; the lead above 85%;
more than two bars without the lead (four in a story film); fewer than six graphic kinds; one non-cut transition twice
in a row; an unused plate.

## The sheet

`sf board sheet --project <film>` writes `board/board.pdf` and `board/sheet/page-NN.jpg`: a cover (treatment, device,
chapter map), then 12 cards a page with the picked frame or the prompt's first words, id, time, framing, tier, lyric,
action and graphic. The frame is the graded copy of the pick (`plates/graded/<plate>/<cand>.jpg`, from
`sf look --cands`) when there is one, else the raw pick. A FACE? badge marks the plate keys listed in
`plates/flags.json` (a JSON list kept by hand).
`--pages 0,3` writes only those JPGs (0 is the cover); the PDF holds every page. ESCAPE VELOCITY's ran 13 pages.

## The board checkpoint

Show one artefact, the PDF, and ask one question with a default:

```text
The storyboard for <TITLE> is ready: <N> shots, the lead on screen <X>%, <M> clips (<S> s, about $<E>).
[board.pdf]
Notes by shot id? Faces, repeats, boring moments, story logic, colour. (Default, if you just say ok: approved as is.)
<only if the person set a waiting window:> I'll go ahead in <W> minutes unless you say stop.
```

1. Record the answer verbatim against the board's hash:
   `sf decide --project <film> --stage board --gate board --hash <board hash> --text "<their words>"`.
2. Put each note verbatim on its shot (`sf board set --project <film> --shot s034 --field 'notes=<their words>'`),
   apply all of them (the later note wins a conflict), re-audit, and resend only if asked; notes plus a go mean go.
3. Silence approves the board only inside a waiting window the person set, and never approves spending. While you
   wait, do only free work: the plate prompt book, contact sheets.
4. A creative change after approval makes it stale: say in one line what changed, and ask again. Nothing enforces it:
   compare `sf board hash` with project.json `gates.board.hash`. Bookkeeping other commands write (a shot's `clip`
   and `lines`, a plate's `used_by`) is left out of the hash, so only creative changes make an approval stale.

## A worked sequence

Draft, write, audit, print; below it, one shot of `shots.json` (lyric line 0 is the first line of the song).

```sh
sf board draft --project <film>                        # cuts on beats; creative fields TODO
sf board set   --project <film> --meta meta.json       # treatment, device, chapters
sf board set   --project <film> --plates plates.json   # plates before shots: a shot may name only a known plate
sf board set   --project <film> --from shots.json      # {shot_id: {field: value}}, or {"shots": [...]}
sf board audit --project <film>                        # repeat set and audit until "ok": true
sf board sheet --project <film>                        # board/board.pdf
sf board hash  --project <film>                        # what the approval is recorded against
```

```json
{"s001": {"set": "an all-night laundromat, one flickering tube light", "lead_on_screen": true, "framing": "CU",
  "action": "The singer watches a dryer spin; on the first kick they look into the lens and hold it.",
  "camera": "locked, a 2% push landing on the first kick", "motion_tier": "plate3d", "treatment": "dolly-parallax",
  "plate": "laundromat-cu", "type": [{"line": 0, "mode": "subtitle"}],
  "devices": [{"kind": "counter", "line": 0, "key": "W", "params": {"what": "the dryer timer rolls to 00:00"}}]}}
```

Deeper: https://claudia.gallery/wiki/storyboard/ · https://claudia.gallery/wiki/motion/
