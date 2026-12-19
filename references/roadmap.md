# Specified, not built

Method adapted from the Claudia wiki (claudia.gallery) by anabology.

The stages after the clips come back. Each is specified tightly enough to build: inputs and outputs as songfilm
paths, the method with its constants, and the check that says it is done. Built (2026-10-11, first used on a story
film): `sf edit build`, `sf render` with `--encode`, and `sf check sheets|flash|history`; every other `sf` command on
this page is **proposed**. Build in this order, because each step makes the film render end to end sooner:

1. the edit list and a minimal renderer (plates and type only), so a full-length draft renders on day one;
2. the lyric gate;
3. the sync check and covers (only when the film has sung clips);
4. the checks (history, flash, pace, contact sheets, the scan);
5. delivery.

## 1. The sync check (proposed `sf sync check --project F --clip w-s031 [--take N]`)

**Why.** Seedance copies the reference audio into its own soundtrack while it copies, and the mouth follows that
soundtrack. Compare the take's soundtrack with the window that was sent; where they part, the lips part too.

**In:** `clips/<id>/take-N.mp4` and the exact window `audio/windows/<id>.wav`.
**Out:** `clips/<id>/sync-N.json` `{lag, ncc, copy, spans: [[song_t0, song_t1]], divergence, synced_until, cut,
words_at_divergence}`, a diagnostic image `sync-N.png` and a review video `sync-N.mp4`.

1. Decode both to 16 kHz mono; 10 ms frames (hop 160), 64 ms FFT windows (1024), 80 mel bands from 50 to 7,600 Hz.
2. **Lag:** FFT cross-correlation within ±1.0 s. The normalised peak is the take's NCC; the take copied if NCC > 0.2,
   otherwise the model re-sang it.
3. Put the reference on the take's timeline at that lag. Per frame:
   - **wave:** normalised cross-correlation of the waveforms over 100 ms (a verbatim copy scores 0.6–1.0);
   - **mel:** cosine similarity of mean-removed log-mel frames (70 dB floor), smoothed over 11 frames (it holds on
     fricatives, whose noise never correlates sample by sample);
   - **active:** either track's RMS above 10% of its 95th percentile.
4. **A threshold per take, against a null:** the same mel similarity with the reference shifted ±37, ±61, ±89 and
   ±131 frames (offsets that avoid eighth-note multiples). `null90` = the null's 90th percentile; `matched_med` = the
   median mel where wave > 0.6 (or the 75th percentile of active mel when 10 or fewer such frames);
   `thr = null90 + 0.4 × (matched_med − null90)`.
5. A frame **matches** when it is active and wave ≥ 0.4 or mel ≥ thr.
6. **Divergence:** the first 300 ms stretch (≥ 60% active, < 30% matched, starting on an unmatched frame) that never
   recovers with a 400 ms matched run; with none, voice at least 80 ms after the last match.
   `synced_until` = the last matched frame − 42 ms (one frame at 24 fps).
7. **In-sync spans:** matched voice, bridged across silences and up to 0.25 s of unmatched voice; drop spans < 0.5 s.
8. Song time = `song_t0 + clip time − lag`.

The NCC is a diagnostic, not the verdict: over a whole take it is usually 0.1–0.3 because the copy stops somewhere
(one take scored 0.157 and held 99% of its sung seconds). Measure the lag per take: it ran from −0.40 to +0.83 s in
the Claudia films. Motion clips aren't copies (NCC ≈ 0.05–0.08): play them at lag 0.

**Done when** each take has spans and a cut, and the review video (our audio over the take, marked IN SYNC up to the
cut and DIVERGED after it) agrees by eye.

## 2. Covers and coverage (proposed `sf sync cover`, `sf sync coverage`)

**The cut** goes on the last eighth note at or before `synced_until` (eighths = the beat grid's beats and their
midpoints). A cut on an eighth reads as music; a cut at the divergence frame reads as a glitch.

**A cover** is a new clip `<id>-c1`, made with the normal clip flow (lock, approve, submit):

- window: starts in the word gap before the cut; `clamp(ceil(end − start + 0.3), 4, 8)` whole seconds;
- start image: the parent take's frame at the cut (clip time = cut − `song_t0` + lag), unaltered, sent as the image
  reference (never a first frame);
- words: exactly those starting in its window, with their clean vocal; the prompt is the parent's, re-quoted;
- records: the parent lists its covers, the cover its parent and why;
- at most two covers per root; after two non-copies in the short form, the other provider; then cut away (the shot's
  motion clip, stills in rhythm, depth moves, crops to eyes or hands, inserts, a wider or profile framing).

**Coverage** per chain (a root and its covers): sung stretches = each word ± 30 ms, merged when closer than 0.12 s;
in-sync spans = every element's spans, each start extended by 60 ms; gaps = sung time no span covers, ≥ 0.6 s, merged
when closer than 0.3 s. Target ≥ 80% of sung seconds, never an out-of-sync mouth held on screen; budget covers at
about 60% of the sung seconds. Measured: about 86% with covers in one Claudia film, 62% in another.

## 3. The edit list (`sf edit build`, built; sung chains not yet)

**Out:** `edit/edl.json`: per shot, a list of `{t0, t1, source: "take"|"motion"|"plate", file, clip_t0, lag, speed,
hold}` in song time, covering every frame.

- A sung shot resolves moment by moment: at song time T use the chain element whose in-sync span holds T, at clip
  time `T − song_t0 + lag`. A take and its covers interleave, each switch on the eighth before a divergence.
- Holes fill from the shot's motion clip, then from its plate (2.5D).
- Motion clips play from their start, holding the last frame when the shot runs longer (or slowed, at most to 0.8×).
- Recompute whenever a take, a cover or a word time changes; it is derived data, never edited by hand.

**Done when** the whole film renders, with plates standing in for every clip that doesn't exist yet.

## 4. The renderer (`sf render [--from T --to T] [--draft]`, built for takes, plates, stills and title cards)

**As built.** Takes play from their in-point (project.json `edit.shots.<id>.clip_t0`), slowed at most to 0.8x, then
hold; per-shot `gain`/`lift` fix a take's exposure without touching the board's hash (`sound_db`/`sound_cents` do the
same for its own sound, in `sf mix`; `reverse` plays a take backwards). Plates move by their treatment
(push-in, pull-out, drift-left/right, rise, sink, slam on the shot's hit, rack-focus, light-sweep, rain-layer; one
function each in `render.py`), with depth parallax when `sf plates prep` has written `plates/prep/<plate>/depth.png`
(one smooth per-pixel warp: near things grow and travel with the camera, far things lag, the subject's depth held as
the focus plane; a rack focus blends what lies off the plane toward a blurred copy) and flat otherwise; a push aims at
the nearest depth region, else at the plate's detail (OpenCV 5 has no Haar face cascade). A `still` steps its crop tighter on each eighth after its hit,
with a one-frame exposure kick on the hit. Title cards come from the film's title (credit line: `edit.credit`).
The grade is `look.grade` per frame, the film's own look: black and white with spot colour is the point of a noir
film, so the "never desaturate" rule below is for colour films. A 1080p frame takes about 0.15 s on one core (the
bloom blurs at reduced size); 7,378 frames rendered in 76 s on 14 workers.

**The comic book (project.json `edit.style: "comic"`, `comic.py`).** The same shots as comic panels: each chapter is
a page (a chapter over 7 shots takes two) on a 12 x 12 grid of 16:9 cells with even gutters, from page templates that
tile the grid (checked on every build); a story panel is a square block of cells, within 2-6 % of 16:9, so landing
fills the frame with it. Bigger panels go to takes and long shots; among panels of one size the order makes the camera
travel furthest, so a move can cross the page. Filler panels are other candidates of the film's own plates
(`edit.comic.filler_plates`, an allowlist of atmosphere: a filler must not show how the story ends), three crops each
for variety, never visited. The camera lands on each panel on the shot's start (the cut stays on the beat) and the
panel plays (a plate with its treatment and depth, a take from its in-point); it leaves from the shot's tail: a whip
across the page next to a short shot, a pull out to the whole page between two long shots (`PAGE_MIN_S`), a page turn
between chapters; it lands a little inside the panel and settles. The camera rests at least `MIN_GAP` (8 s, the
director's rule) between two moves: the cover opening, the page turns and the closing are fixed, the most other moves
that fit are chosen (after a take or a long shot when there is a choice), and between moves it cuts straight from
panel to panel, so several shots play as one stretch. A visited panel keeps the frame it reached, one not
yet visited shows its first. The book opens on the first hit (the cover: `edit.comic.series` on the masthead,
`edit.comic.cover_plate` as the art, the song's title as the issue) and closes on a back cover with `edit.credit`.
Chapter captions and lettering on chosen shots (`edit.comic.letters`: text, x, y, angle on the panel, popping on the
shot's hit) are on by default. Moves are motion-blurred with a 180-degree shutter from as many sub-frames as keep an
edge within 5 px. The pilot (38 s, 918 frames) rendered in 37 s on 14 workers.

**The sound under the song (`sf mix`, comic cuts).** The master is never altered and always leads: the bus (takes
made with `clips new --sound` playing their own sound while their panel plays, whooshes that follow the camera's
speed and direction, paper on page turns) is summed under it, each sound's peak set against the song's RMS around it,
and wherever the sum would pass -1 dBFS the bus gives way sample by sample. Per shot, project.json `edit.shots`
`sound_db` moves a take's sound after it is levelled and `sound_cents` retunes it by resampling, so a held tone (a
foghorn) sits in the song's key instead of beating against it. A song-only cut encodes with the master
(`sf render --encode`), a cut with sound effects with `--audio render/mix/<name>.wav`. The procedural whooshes and
page turns are placeholders for a recorded or generated library (audio/sfx/inbox).

**The contract.** One frame per 1/24 s, rendered in parallel and out of order:

- **Every frame is a pure function of song time t.** No state between frames, no unseeded randomness (hash the frame
  index), no wall clock.
- Two layers: the base (footage, 2.5D, anything graded with it) and the overlay (type, graphics, chrome) composited
  crisp on top.
- Memoise only data derived from static media, keyed by the media's name.
- Quantise to frames: a cut shows on the first frame at or after its time; picture may lead the sound by at most one
  frame, never trail it.
- At most 1.5 s a frame. Resumable: skip frames that exist, write to a temp name and rename, retry a failed frame once.
- The audio is always the original master (`audio/song.<ext>`), never a clip's soundtrack.
- If it runs in headless Chromium (as the Claudia films did): software-backed 2D canvases (`willReadFrequently`), a
  reset context per scene, and depth slices instead of a 64-step parallax shader (0.5–1.1 s a frame).

**The clock.** All musical time comes from `analysis/beats.json` and `hits.json`. Words appear at their aligned start,
never snapped to a beat ("the motion syncs to the beat, the word to the voice"); an entrance takes at most an eighth.
Every timed thing carries its key: W (a word), B (the beat grid), H (a track event), F (a fixed time), T (a keyframe
measured on a take's own frames). The board's `keys` field already uses these letters.

**Lyric modes** (the board's `type` field): subtitle (the sung word lit in the accent), coverline (spoken lines in the
plate's empty field), masthead (payoff words, numerals), stack (one word per row), mass (a declared wall of micro text,
with the sung line still drawn), title; the board also allows `surface` (type set on a surface inside the picture: a page, a sign, a screen) and `none`. One lyric block per frame; a line keeps its mode and position across cuts; at
least 40 px; never over a face; margins left 72, top 56, right 96, bottom 84 at 1920×1080; nothing covers the lyric.
Type at 16–40 characters a second and finish 6 frames before the cut.

**The camera plays the track:** punch on kicks (amp 0.01–0.03, gated by the drum envelope; on downbeats when
`kick_reliable` is false), shake with the drums (never on screens or UI), ride a riser into its hit, impact on real hits
(strength ≥ 0.6, zoom kick 0.06), whip on fills. Hold still where the song breathes; a move never cuts the face.

**Density** (`look.density`): dense = three or more layers; budgeted = footage, one lyric block, one hero device, at
most two detection marks, the chrome, the accent on at most two elements; sparse = about 70% of the film with no
graphic.

**2.5D prep** per plate (`plates/prep/<plate>/`): depth from Depth Anything V2 Small (Apache-2.0; the Large model is
non-commercial), face and person boxes from Grounding DINO (graphics anchor to them; pushes keep the face in frame),
mattes where type tucks behind a subject. Re-run after any plate edit.

**Grade:** one LUT per clip from 16 sampled frames (per-frame grading flickers); never desaturate the footage.

## 5. The checks (`sf check sheets|flash|history` built; lyrics, pace, the reviewer and the scan proposed)

- **Lyric gate:** for every sung token, render the frame at `t0 + clamp((t1 − t0)/2, 0.03, 0.12)` and confirm the token
  was drawn there. Prints N/N; anything less fails. Run it per chapter and for the whole film. Fix a wrong time in
  `analysis/words.json`, never in render code.
- **History check:** render frame B fresh, then again right after frame A in the same process; any pixel off by more
  than 40 levels fails. Three pairs per chapter, one across each seam, one after a heavy 2.5D frame. Must print
  HISTORY-INDEPENDENT.
- **Flash check** (WCAG 2.3.1 general flash): read at 96×54, 24 fps, linear relative luminance; a flash is a pair of
  opposing changes of ≥ 10% of the range, the darker state under 0.8, over ≥ a quarter of the frame; fail any one-second
  window with more than three flashes. Count pairs, not transitions.
- **Pace:** picture motion (mean absolute frame difference at 160×90 grey) per section against the section's stem
  energy and onsets per bar. Busy picture over quiet music reads "off pace"; one fix halved the cuts (0.92 → 0.47 a bar).
- **Contact sheets** are how an agent looks: per chapter every shot's first, middle and last frame, each line's first
  and last word, every hit, each graphic's entrance, each transition's middle; for the film, mid-shot frames 6×24 to a
  sheet plus the seams and 100% face crops. Open every sheet.
- **The reviewer** renders and looks, never edits; scores taste (counts double), craft, sync and story 0–10; returns at
  most 12 fixes marked blocking or polish. The verdict is computed in code: pass when no blocking fix is left, taste
  ≥ 7, the others ≥ 6, and the lyric gate reads N/N. An empty review is a failure, never a pass. At most two rounds.
- **Safety and canon scan:** sheets of frames per generated take; every problem logged as block, fix or note;
  intended props whitelisted by name; re-scan every re-make (one Claudia film found 12 blocks in 96 "final" takes).

## 6. Delivery (the encode and its ffprobe check built as `sf render --encode [--from T --to T] [--audio F]`; `sf deliver` proposed)

Frames are sRGB: convert through RGB with accurate rounding to BT.709 and tag the stream.

```bash
ffmpeg -framerate 24 -i render/frames/f%05d.jpg -i audio/song.wav -map 0:v -map 1:a -c:a aac -b:a 256k -shortest \
  -vf "format=rgb24,scale=flags=accurate_rnd+full_chroma_int+full_chroma_inp:out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=iec61966-2-1:colorspace=bt709:range=tv" \
  -colorspace bt709 -color_primaries bt709 -color_trc iec61966-2-1 -color_range tv \
  -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -movflags +faststart out/master.mp4
```

- Review copy: the same with `-crf 20 -maxrate 8M -bufsize 16M`. An untagged or BT.601 stream looks washed out.
- Verify with ffprobe: H.264, 24/1, frame count = duration × 24; bt709 / iec61966-2-1 / tv; AAC stereo; no container
  tags beyond the encoder's. Then run the flash check on the master.
- A 9:16 cut follows a subject box per plate and gets its own lyric gate.
- Encode as a tracked background job; delete frames only after ffprobe confirms the outputs (about 10 GB per 1080p
  cut); keep scratch on the big disk.
- Before publishing: strip metadata (Midjourney job ids live in XMP), set each platform's AI-content label.

## Known gaps in what is built

Found by reading the built commands against the method (2026-10-10). Work around them by hand until they are built.

| Gap | Until it's built |
|---|---|
| No command writes project settings (`lead`, `cast`, `banned`, `look.*`, `board.pace`, `board.lead_min`, `board.max_clips`, `budget.*`, `plates.mj_*`) | edit `project.json` directly while no other command runs |
| Checkpoint gates are recorded, not enforced: `plates` and `clips` don't check that the lead or board checkpoint passed | the spend gate's per-item approvals are the hard stop; check `gates` by eye before a batch |
| No delete for a shot or a plate; test plates stay on the board and in its hash | replace the shots with `board set --from` (a full list), rebuild `plates` the same way |
| `plates/flags.json` (the FACE? badge on board cards) has no writer | write a JSON list of flagged plate keys by hand |
| After a plate is fixed, existing clips keep the old start image | make a new clip id (`clips new --clip`) and point the shot at it (`board set --field clip=<id>`) |
| The plate book ignores a plate's `aspect` and takes Midjourney's `--ar` from `plates.mj_params` (default `--ar 16:9 --raw`, no `--hd`) | set `plates.mj_params` per film; add `--hd` for finals |
| The book checks only the lead's text, not `cast`, `lead.never` or the style family | read the book before approving it |
| Lead test plates must be board plates, so the lead checkpoint comes after `board draft` (Claudia ran the face test before the board) | for an existing song listening takes about 90 s: draft, declare four test plates, test |
| No reference-image input for `plates gen`; `plates edit` takes one source image | use Midjourney's `--edit` with up to four references by hand |
| The audit doesn't check: one graphic kind on three lines in a row, device kinds and anchors, one type mode and position per line across a cut, a clip no shot plays | look for them on the board sheet |
| The motion budget counts shot seconds, not generated seconds, and is off until `budget.motion_s` / `board.max_clips` are set | `clips estimate` gives the generated seconds and cost |

Deeper: https://claudia.gallery/wiki/toolkit/ · https://claudia.gallery/wiki/motion/
