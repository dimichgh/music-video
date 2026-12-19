# Start here

Method adapted from the Claudia wiki (claudia.gallery) by anabology.

How a film runs: the two roles, the scale, the order of work, the six checkpoints, the rules for spending, and the
first conversation. Written for any song (an existing master, a Suno song, a DAW Pro song) and any lead (a singer on
camera, a narrator in shadow, or nobody).

## What you are making

A music video cut to one specific recording, with a layer of type and graphics drawn in code over the pictures.
What carries the quality, in order:

1. **Every sung word is on screen when it is sung** (when the film types its lyrics), at its measured time; a check
   counts them and must print N of N.
2. **Every lyric line gets a picture or graphic that explains it**, not just the words animated: the object, the
   label, the counter, the diagram the line implies.
3. **One through-line device carried by every shot** (a countdown, a case file, a desktop, a ledger): it makes a
   hundred shots read as one object.
4. **Measured, not eyeballed:** word times by alignment checked by ear, cuts on a beat grid, lip sync by comparing
   audio, spend from the provider's bill.
5. **A person's attention is spent at six checkpoints;** everything between them runs without asking.

Rules 1 and 2 are a lyric film's (the default). A story film (project.json `film.kind: "story"`) uses the song as its
score: the shots follow story beats cut to its sections and hits, and no lyrics go on screen unless the person asks.
Rules 3 to 5 hold for both (`storyboard.md`, "Story films").

## Two roles

The **director** is the person: taste, money, the checkpoints. The **production** is the agent: research, board,
prompts, scripts, the edit, every frame of motion design.

- At a checkpoint: show one artefact, ask one question with a default, record the answer verbatim
  (`sf decide --text "<their words>" --gate <gate>`). A later decision is a new entry that supersedes the old one.
- Between checkpoints: speak up only when a paid service fails, a step needs a person (a sign-in, a download, a
  Midjourney run), or a decision is theirs (taste, money, a real person's likeness).
- Send pictures and sound, not descriptions: contact sheets, numbered stills, the ear-check clips, a 5-second proof.

## Pick a scale

| | Quick | Studio | Full |
|---|---|---|---|
| Stills | gpt-image by API | Midjourney by hand (or gpt-image) | Midjourney |
| Motion | 2.5D plates, a few Veo clips | Veo motion + Seedance sung clips with measured lip sync | chains of sung clips, scripted motion, covers |
| Board | ~14 shots a minute | ~20 a minute | ~27 a minute |
| Graphics | the default renderer driven by data | + one graphic per line | bespoke code per chapter |
| Video spend (estimate) | $3–20 | $50–110 | $90–250 (the Claudia films, measured) |

Start Quick when unsure; every file carries over. On-camera lip sync needs Studio (Seedance through OpenRouter and an
HTTPS-hosted vocal window, see `motion-clips.md`).

## The order of work

| # | Stage | Command | Checkpoint |
|---|---|---|---|
| 1 | Brief and taste: the ask verbatim, look, accent, density, taboos | `sf init`, `sf decide` | |
| 2 | Concept: three pitches | | **1 · Concept** |
| 3 | Song: existing master (skip to 4), or Suno / DAW Pro takes | see `song.md` | **2 · The song, by ear** |
| 4 | Listening: stems, word times, beat grid, hits, sections, ear check | `sf listen all` | (part of 2) |
| 5 | Lead or world: canon text, four test plates | `sf plates book/gen/ingest/sheet` | **3 · The lead** |
| 6 | Storyboard: every shot with its graphic; the audit | `sf board draft/set/audit/sheet` | **4 · The board** |
| 7 | Plates: batches, contact sheets, picks | `sf plates …` | |
| 8 | Clip prompts and their cost | `sf clips new/window/lock/estimate` | **5 · Prompts before spend** |
| 9 | Clips: a one-clip pilot, then the batch; sync measured; covers | `sf clips submit/poll` | |
| 10 | Edit, motion design, checks, render | `roadmap.md` (specified, not built) | **6 · v1** |

1. **Lock the recording before the board.** Every cut is a beat or a word of that exact file.
2. **Check word times by ear before the board** (`analysis/earcheck/*.mp4`). One misaligned word moves a cut and a
   typed line. In the Claudia films a word sat 2.6 s early, on a delay throw.
3. **Test the lead before any plate batch.** It can run alongside the listening.
4. **Spend nothing until the director has read the prompts and said yes.**
5. **Keep the film rendering end to end** once a renderer exists: plates stand in for missing clips.

## The six checkpoints

| Checkpoint | Show | Ask (with a default) | Passes when |
|---|---|---|---|
| 1 · Concept | three pitches ≤120 words: premise, device, lead, arc, one risk | "Which one? (Default: A.) Anything to change?" | they name one |
| 2 · The song | new song: the takes. Existing song: the ear-check clips and the take-vs-sheet differences | "Which take?" / "Each spot: ok, early or late?" | a take is named; every flagged spot is answered |
| 3 · The lead | four numbered test plates (or four world plates when there is no lead) | "Is this them? Flag any wrong face." | no flags |
| 4 · The board | `board/board.pdf`, one card per shot | "Notes by shot id?" | approved, or every note applied, or their waiting window ran out |
| 5 · Prompts before spend | the prompt book and its cost | "These N prompts cost about $X. Go?" | an explicit yes |
| 6 · v1 | a 20–40 s excerpt first, then the review copy | "Accept v1, or what's wrong?" | "accept" |

- **Silence never approves spending.** A waiting window counts only for the board, and only if the director set it.
- **Show an excerpt early.** A whole film rejected as "too gray" would have been caught 13 hours sooner by a 30 s cut.
- **Fix the source, never the frame:** a flagged picture gets a new prompt, a re-roll or an edit, and everything built
  on it is re-made.
- **Log every note verbatim against its shot id** and apply every note; the later of two conflicting notes wins.
- **A change after approval needs approval again;** say in one line what changed.

## Human checks between checkpoints

Looks, not approvals: faces at full size before a plate feeds a clip; every flagged word by ear; contact sheets of
rendered frames for every chapter; one 5-second sync proof before committing to a lip-sync method; a safety scan of
every generated take before release; takes judged by eye, one line each.

## Spending

1. **Estimate before every batch:** clip seconds × price × 2 (generated seconds ran 1.9–2.0× the seconds in the cut).
   `sf clips estimate` prints it.
2. **Pilot first:** one clip (or three) submitted, delivered and looked at before a batch is approved. A dry run proves
   the request; only a pilot proves the take.
3. **Quote real spend only from the provider.** OpenRouter reports a cost per job (`sf spend status`); OpenAI and
   Google have billing consoles. The ledger's estimate is never quoted as spend.
4. **One approval pays for one run.** A retake is a new yes for that item: `sf spend approve --scope clips --only <id>
   --text "<their yes>"`. Without `--only`, an approval covers every locked clip once.
5. **A quality complaint stops all spending at once:** `sf spend freeze`, then check every provider for queued jobs.
6. **Declines are free and final on that service.** Never alter an image to get it past a filter.
7. **Ask for a target and a cap** per film; the cap is enforced (`budget.usd_cap` in project.json).

## The first conversation

Ask all of these in one message, each with its default. Record the answers verbatim.

1. **The song:** an existing recording (path), a Suno song made together, or a DAW Pro song? (Default: the file given.)
2. **The idea:** a story, a topic, or "pitch me three"? (Default: three pitches.)
3. **Lyric or story:** a lyric film, where the words and their pictures carry it, or a story film, where the song is
   the score? (Default: lyric. Settle it before any board is built; a story film shows no lyrics on screen unless
   they ask.)
4. **The lead:** a singer on camera, a narrator mostly in shadow, or no person on screen? (Default: depends on the
   pitch; on-camera singing needs lip sync, which needs Studio.)
5. **The look:** the generator's native colour, one grade toward a hero plate, or a print texture (halftone, grain)?
   (Default: native colour; grade in post.)
6. **Accent colour,** if any. (Default: none until the hero plate suggests one.)
7. **Density:** dense (every line a graphic), budgeted (one hero device per shot) or sparse? (Default: budgeted.)
8. **Taboos:** words, subjects, names never to use.
9. **Budget:** a target and a cap. (No default: until they answer, nothing spends.)
10. **Stills:** Midjourney by hand (they run the prompts) or gpt-image by API? (Default: gpt-image for tests,
    Midjourney for the film if they have it.)
11. **Motion:** Veo for motion clips; Seedance on OpenRouter for lip sync (needs the vocal window on HTTPS)?
12. **Board approval:** explicit yes, or go ahead after N minutes of silence? (Default: explicit yes.)
13. **Credit:** the name to credit in public, and whether to publish a making-of.

## Publishing

Switch on each platform's AI-content label and name the tools. Credit the method ("method adapted from the Claudia
wiki by anabology") if you publish a making-of. Scrub what you publish: no private host names, no provider job ids,
no file metadata (Midjourney images carry a job id in XMP). Keep generated likenesses of real people out.

Deeper: https://claudia.gallery/wiki/start/
