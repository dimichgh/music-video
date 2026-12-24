# Moving shots

Method adapted from the Claudia wiki (claudia.gallery) by anabology.

How a still becomes a moving shot: the kinds of clip, prompts written like a script, lip sync from a clean vocal
window, and the commands. Providers and prices: `providers.md`. What happens to takes afterwards (the sync check,
covers, the edit): `roadmap.md`.

## Kinds of clip

| Kind | Id | Inputs | Provider | Used for |
|---|---|---|---|---|
| Motion | `c-<shot>` | the picked plate as the first frame | Veo (direct) or any OpenRouter model | people move, react; places breathe |
| Sung | `w-<shot>` | the plate as an image reference + the clean vocal window as an audio reference | Seedance 2.x on OpenRouter | lip sync, 4–8 s, one phrase |
| Cover | `<id>-c1` | the frame at the cut of a drifted take; a window starting in the gap before the cut | as its parent | the rest of a line after a take drifts |

A board shot's `motion_tier` decides: `still` and `plate3d` (2.5D) need no clip; `motion` and `sung` do; `design` is
drawn in code. Budget the clips in the board (`board.max_clips`, `budget.motion_s`).

## Write prompts like a script

Action (running, fighting, shooting, falling, cars): read `action-and-camera.md` first. On Seedance 2.x a motion
clip is a shot list (`Shot 1:`, `Shot 2: Cut to …`; whole-second ranges on 2.5), one camera move per shot, with weight
and contact in the action and a handheld camera for chases; `clips new` writes that template for Seedance models.

Lifeless takes come from prompts that describe poses ("she whispers"). In the Claudia films a first round written that
way burned about 830 credits before anyone read it; the rewrite gave every prompt:

- **the story beat** in one sentence;
- **blocking at 0 s:** where each person and the camera are;
- **a timeline in whole seconds** (0–2 s, 2–4 s …), each segment one main action, tied to what the music does there;
- **someone always doing something;**
- **one camera move** with a start, a direction and an end;
- **mouth rules:** singing, or closed;
- **requirements:** the same people throughout, natural anatomy, no on-screen text.

Write the whole prompt book in one context, read it, then run a one-clip pilot before anything else spends.
Output settings (duration, resolution, aspect) go in the request, never in the prompt.

**Veo** reads plain labelled sections (the template `clips new` writes). It cannot hear the song: tie actions to
seconds, not to beats you hope it finds. It generates its own audio, which the edit throws away; in a shot over sung
words keep mouths closed or out of frame, because Veo cannot lip sync.

**Seedance** follows labelled sections in a fixed order best: audio policy, generation goal, reference roles
(`Use @Image1 as the first frame.`), subject, timeline, camera, core requirements, acceptance criteria, and the audio
policy again. On OpenRouter a motion clip sends the plate as `frame_images`, so no audio reference reaches it.

## Sung clips: lip sync

This section is Seedance. Muse Video 2 wants a different prompt and is judged differently: `muse.md`.

Seedance copies the reference audio into its own soundtrack, and the mouth follows that soundtrack. So the input is
not the song but a **clean vocal window**, and success is measured by comparing the take's soundtrack with it.

**The window** (`sf clips window`): from the vocal stem, mono, 44.1 kHz, 4–8 whole seconds starting in the word gap
0.3–0.7 s before the first word. Only the words of the shot's own sung phrase are kept (phrases split at gaps over
0.6 s, or 0.35 s across a line break); everything else is muted. Words merge into one gate across gaps ≤ 0.35 s, open
50 ms before the first word, release up to 0.4 s after the last until the level falls 24 dB, with 15 ms raised-cosine
ramps; the kept audio is normalised to −16 dBFS RMS with peaks at most −1 dBFS. Written as WAV (sent) and 192 kbps
MP3 (to listen).

**The prompt:** short. Long timestamped screenplays made the model perform the text and re-sing the line; a prompt of
about 90 words with the words quoted, one line of framing and light and at most two timed beats copied it (mean
in-sync share per take 26% → 58%, Claudia films). The words go in plain quotes as what the audio contains
(`In @Audio1 the singer sings "…"`); a brace form makes Seedance re-sing them in its own voice. `clips lock` refuses
a sung prompt that doesn't quote the window's words or runs past 110 words.

**The plate:** mouth clear and visible. A microphone at the lips held one window at 26% whatever the prompt.

**One phrase per window.** After a long muted gap the model tends to re-sing the next phrase, and a word cut by the
window's end comes back mangled. Two phrases are two windows, so two shots.

**Measured, not eyeballed:** about 86% of sung seconds held sync in one Claudia film and 62% in another; the edit
cuts away where a take drifts, and a cover picks the line up (`roadmap.md`). The bar is "most lips", like a pop video.
Dedicated lip-sync models (Wav2Lip, LatentSync, Sync) were tried and dropped: forced, glitchy mouths.

## Inputs

- **Colour in, look in post.** Pre-graded monochrome references came back grey in 32 of 59 clips.
- **Downscale the still** to the output resolution, PNG (`clips lock` writes `clips/<id>/start.png`). Full-size stills
  cause fingerprint-like textures in grass and fabric.
- **Distinct first frames.** Two clips never start from the same frame (`clips lock` refuses): a sibling candidate,
  or the previous clip's last frame. A clip whose only takes were declined frees its frame for the same shot on
  another service (a new clip, `--clip c-s012v`). An A/B test of two models on one shot shares the frame on purpose:
  `clips new --clip c-s012b --alt-of c-s012 …`; the edit keeps one of them.

## Camera from a Blender previs

When a shot's camera move or blocking matters more than a prompt can say (a dolly through depth, an aerial descent, a
walk toward a backing camera), block it in Blender first: `sf previs --project F --shot S` renders a grey-box version
from `previs/<shot>.json` (set, actors on paths, camera keys, a swinging bulb; the format is in
`scripts/blender/previs.py`). It is free and local, and it gives two things:

- **A layout guide for the plate:** `previs/<shot>.first.png` is frame 1. Write the plate prompt to match it (the same
  framing, the figure in the same place), or use it as the input of an image edit so the plate inherits the layout.
- **A camera and blocking reference for the clip:** the MP4, sent with the plate to a model that takes a reference
  video. Keep the previs neutral (grey shapes, a dark world, no text) and as long as the generated clip, so the model
  takes only motion from it and the look from the plate.

**Camera, not body motion.** The grey mannequin's motion transfers: in c-s127c its stiff walk cycle and a camera
locked to the runner came through as a stiff treadmill run. Use a previs for camera paths, geography and timing; for a
run or a fight use first-frame mode and a shot-list prompt instead (`action-and-camera.md`). A previs clip runs in
reference mode, so the opening may not match the plate exactly.

Keep the camera inside the set: the archive's shelves and the corridor's walls run from y = 0 to the set's `length`,
so a camera at y < 0 sees their ends.

The commands: `sf previs --shot S` (render), give the shot's plate `"refs": [{"file": "previs/S.first.png", "role":
"layout"}]` so the still matches frame 1, pick the still, then `sf clips new --shot S --previs` (Seedance 2.x on
OpenRouter, reference mode, prompt template filled in) and `clips lock`, which uploads the previs with `sf host put`.
How a reference video is sent, what it costs and which models honour it are in `providers.md`; settle them with one
pilot before a batch.

## Filters

- **Face filters** decline some photoreal close-ups. A decline is free and final for that image on that service:
  never re-grade, blur, crop, grid or mask it to get through; send the unaltered image to another service, or re-plate.
  Seedance on OpenRouter (2026-10-10) declines any input image with a readable photoreal face, in first-frame and
  reference mode alike (`InputImageSensitiveContentDetected.PrivacyInformation`, "may contain real person",
  `content[N]` names the image): a lead running at the camera, 4 of 4 unaltered retries; a multi-view character sheet
  (`clips new --ref`), 3 of 3. Faceless images pass: backs, silhouettes, faces lost under hat brims. So plan Seedance
  shots on faceless stills (Sin City staging makes that natural) and keep readable faces in stills or on Veo.
- **Veo drifts faces in fast action.** A 4 s Veo 3.1 Fast take of the lead sprinting at the camera kept frame 1 and
  then turned him into a younger, clean-shaven stranger within about a second; pursuers gained and showed faces
  against the prompt. Check identity across the whole take, not just frame 1.
- **Silent input filters** fail jobs with no reason when they misread innocent words. Plain rewording fixed five of
  six at once.

## The commands

```bash
sf clips models                                    # OpenRouter's models: $/s, durations, inputs, lip-sync
sf clips new      --project F --shot s012          # motion; provider from project.json (motion.provider)
sf clips new      --project F --shot s031 --kind sung
sf clips window   --project F --clip w-s031        # the clean vocal window; listen to the MP3
# write the prompt in a file, replacing every TODO, then:
sf clips lock     --project F --clip c-s012 --prompt-file prompts/c-s012.txt
sf clips lock     --project F --clip w-s031 --prompt-file prompts/w-s031.txt --audio-url https://…/w-s031.wav
sf clips estimate --project F                      # seconds × price, and ×2 for the budget
# the director reads the prompts and the cost, says yes; record it verbatim:
sf spend approve  --project F --scope clips --only c-s012 --text "<their yes>"
sf clips submit   --project F --only c-s012 --dry-run
sf clips submit   --project F --only c-s012 --wait  # the pilot; look at it before approving the batch
sf clips poll     --project F --wait               # downloads finished takes to clips/<id>/take-N.mp4
```

Every request is locked by a hash of everything it sends (prompt, model, duration, resolution, start image, audio).
Change anything and the clip must be locked and approved again. A submitted take is written to the clip file before
anything else, so an interrupt never loses a job id, and a running take blocks a resubmit.

## The clip file (`clips/<id>.json`)

`id, shot, kind, provider, model, start, resolution, aspect, duration, song_t0, status (draft → locked → submitted →
delivered), prompt, est_usd, hash, request, takes[] {n, job, hash, status, file, est_usd, real_usd, error},
covers[], parent, notes[]`; sung clips add `needed` (the shot's span), `word_ids`, `words` and
`window {t0, t1, file, sha, words, url}`.

## Costs, measured (Claudia films)

| Film | Clips | Spend |
|---|---|---|
| ESCAPE VELOCITY | 47 clips + 30 continuations, 421 s at 720p | about $93 (OpenRouter) |
| CLODYSSEY | 101 clips, 189 takes | about $107 (OpenRouter) + Higgsfield credits |
| BLISS | 50 clips, 267 s | $182 at list price (Higgsfield) |

Deeper: https://claudia.gallery/wiki/seedance/
