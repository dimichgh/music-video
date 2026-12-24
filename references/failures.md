# What went wrong

Method adapted from the Claudia wiki (claudia.gallery) by anabology.

Failures that cost time or money, as what you see, why, and the rule each left. The first table is this toolkit's own
(found making songfilm); the rest are condensed from the Claudia films. Read the row before repeating the mistake.

## This toolkit's own

| What you see | Why | The rule now |
|---|---|---|
| A lyric-literal board and 69 stills, then "avoid depicting the lyrics": the song was meant as a background for action | lyric or story was assumed, not asked | Ask it in the first conversation, before any board. A story film sets `film.kind: "story"`; a rebuilt board keeps the plates it can use (`--replace-plates`) under fresh shot ids. |
| Cuts drift up to ±150 ms by the bridge on a live-band take | its tempo breathes (120.0 intro, ~121.5 choruses, ~119.5 verse 2, ~117.8 bridge); any single BPM is wrong somewhere | `listen beats` measures a local tempo curve (16 s windows, 2 s step, median-filtered) and tracks beats on it by dynamic programming. Report the range, not one number. |
| A DAW reports "121.6 BPM, steady" | its analysis returns one tempo per clip: an average | Use the DAW as a listening room and a sanity check, never as the grid. |
| A first estimate said 123 BPM | a guess from one section | Measure; the beat grid's fit score says which grid holds (0.57 vs 0.17 for the best steady grid). |
| Beat-to-beat stepping wanders | brush drums give few clean onsets to snap to | Track on the onset envelope with a tempo prior, not from onset to onset. |
| The kick list has hits everywhere in the bar | a brushed kit fires the kick band constantly | `hits.json` says `kick_reliable: false`; key punches to downbeats and impacts instead. |
| Downbeat votes disagree by one beat | `librosa.util.sync` pads implicitly | Give it explicit boundaries (`pad=False`); the chord and kick votes then agree. |
| The ear check looked fine but words were missing | unplaced words weren't drawn | Draw unplaced words in red in the ear-check clips. |
| The transcriber "hears" other words ("cardals" for "car idles") | Whisper slips on sung vowels | List take-vs-sheet differences at checkpoint 2; the sheet's spelling stays on screen unless the take truly sings something else. |
| Stem separation crashes on save | newer torchaudio needs torchcodec to write files | Separate through demucs' Python API and write with soundfile. |
| Install times out or pulls a different torch | the resolver picked newer wheels than the cached ones | Pin versions (`requirements.txt`). |
| Every OpenRouter call returns an HTML 403 | a corporate web filter blocks openrouter.ai | `doctor` reports "blocked". Run OpenRouter jobs on another machine over SSH (`providers.md`); never route this machine's traffic around the filter. |
| Every OpenRouter submit returns 401 "User not found." while GETs work | a management (provisioning) key: it reads `/key` and `/credits` but cannot run models | Use a regular API key (OpenRouter Settings > Keys). Through the relay, `doctor` reports `openrouter_key`: "management key: cannot run models". |
| A negative shot came out 81% white | an ordinary dark night plate, inverted | A negative needs a high-key plate: solid black silhouettes against a blown-out white background, which invert to white figures on black (`stills.md`). |
| A sung window held the next phrase's first words | the window was cut by sheet line, and one line held two sung phrases | Windows follow sung phrases (split at gaps), not sheet lines. |
| One yes paid for several takes | approvals matched by hash, with no count | One approval pays for one run; a retake needs its own yes. |
| The cap counted a clip twice | a submit entry and a delivery entry, both with costs | A job counts once: the provider's cost when known, else the estimate. |

## Brief and taste

| What you see | Why | The rule now |
|---|---|---|
| v1 rejected for its look ("way too gray") | the look was assumed, not asked | Ask up front: native colour, one grade, or a print texture. Never desaturate footage. |
| Plates feel like stock photos | generic subjects (crowds, portraits, hands with props) | Change the idea, not the seed; or make the shot pure graphics. |
| The lead reads younger than intended | age words, school-coded wardrobe | Write an explicit adult age; never "young". |
| A taboo word appears in a label or file name | taboos lived only in the brief | Taboos go in `project.json` (`banned`); the board audit checks them; grep before release. |
| "Off pace with the song" | the busiest picture on the quietest music | Match picture motion to the section's energy (`hits.json` bar energies). |

## The song (when you make one)

| What you see | Why | The rule now |
|---|---|---|
| The song came out twice as long | Suno gives each spoken line a two-bar slot | Plan two bars per spoken line; 10–13 syllables, stresses on the beat. |
| Names, numbers, acronyms sung wrong | spelled for the eye | Spell them as sung in the song field ("A G I"); show the real spelling on screen. |
| A new take changed the song's shape | takes differ in structure, not just timing | Lock the take before the board; re-time from word anchors if it changes. |

## Listening

| What you see | Why | The rule now |
|---|---|---|
| A typed word 2.6 s early | a delay throw aligned as the word | Ear-check gaps over 1 s and low-confidence words before the board. |
| The loudest moment gets no impact | the detector missed a hit growing out of a loud chorus | Keep manual add/drop lists (`audio.hits.add/drop` in project.json). |
| Snare and hat lists full of kick clicks | a broadband kick fires every band | Drop onsets within 45 ms of a kick. |

## Stills

| What you see | Why | The rule now |
|---|---|---|
| The lead's ethnicity or age drifts | the prompt didn't pin it | The canon text pins age, ethnicity and skin in every prompt; four test plates before any batch. |
| Distant figures with close-up heads | face reference images over-condition | Identity is prompt text only. |
| Full-length prompts come back as close-ups | the long face canon pulls the frame in | Camera first, then the short far form of the identity. |
| A feature asked for as an adjective goes missing | it wasn't the sentence's subject | Make the feature the subject. |
| Extras are copies of the lead | one description for the whole cast | Describe each extra; add an explicit negative. |
| The same image on six shots | stand-ins left in the board | One image per shot; unpicked candidates are a variety pool. The audit checks it. |
| Images matched to the wrong prompts | jobs identified by position | Identify each job by its own prompt text (`plates ingest` does). |
| A fix painted over a frame | fixing the frame, not the source | Re-prompt or use the edit model; never paint pixels. |
| The edit model invented a detail | edit models invent | Re-check the canon after every edit; name exact forms. |

## Clips and lip sync

| What you see | Why | The rule now |
|---|---|---|
| Lifeless takes, ~830 credits burned | poses, not drama, and nobody read the prompts | Script-like prompts; the director reads the book before any spend; pilot first. |
| Sung takes re-sing the line | long screenplays on sung windows | The short sung form (~90 words, words quoted). |
| A window barely syncs | a microphone in front of the mouth | Sung plates show the whole mouth. |
| A take diverges inside a word | the prompt quoted fewer words than the window held, or the window cut a word | Quote exactly the window's words; start and end windows in word gaps. |
| Sync degrades over long clips | lip sync drifts with length | Sung windows 4–8 s, never longer. |
| A sung clip ignores its audio | a first frame sent with the audio reference | Reference mode for sung clips on OpenRouter, never `frame_images`. |
| Two clips start on the same frame ("jarring") | the same plate as both start images | A sibling candidate, or the previous clip's last frame. |
| Head counts change, actions reverse, text appears | under-specified prompts | "exactly four …", name the end state, one camera move, "no text, letters or logos". |
| Upscaled footage looks waxy | learned upscalers | Lanczos; generate hero shots at 1080p instead. |
| Clips come back grey | references pre-graded to monochrome | Colour in; the look goes on in post. |

## A story film with drafts and repairs ("Frozen Love")

| What you see | Why | The rule now |
|---|---|---|
| The mouth is early on many lines | the prompt's word times came from the transcription | `align_song.py` before any lip-sync prompt. |
| "Lips out of sync" on a take whose score was good | every lip score rated rejected takes like approved ones | Never claim sync from a number; numbered takes, the director picks. |
| Lips look painted | super resolution on the face | Original pixels, light sharpening. |
| Everyone throws an arm unnaturally fast | a catch-up speed-up of a shot with bodies | Cut to another shot; never speed up people. |
| People in the vertical Short are stretched | a vertical still made from a 16:9 reference | Vertical crop as the reference, or crop the film. |
| "Your painting is visible" | code painted snow and hands that move | No pixel repairs on anything that moves. |
| A lamp jumps sides between cuts | stills made one by one | List the fixed objects; compare all stills of a scene. |
| The hand changes, or the box leads the hand | nobody wrote which hand holds it | LEFT or RIGHT per shot; the hand visibly holds the thing. |
| Three skates, an extra person, a ring | looked at the action, not the count | Count on every take. |
| The street behind the family stands still | locked camera | A separate background clip behind person masks. |
| A figure changes size in the first second | seen only frame by frame | Check the first second of every take frame by frame. |
| The approved look got lost in a retake | refilmed the whole shot to fix one detail | Repair the best take; fix only what was named. |

## Filters, providers, spend

| What you see | Why | The rule now |
|---|---|---|
| Close-ups declined | a face filter | Free, final for that image there. Never alter the image to pass; try another service or keep the 2.5D plate. |
| Jobs fail with no reason | a silent input filter misreading words | Reword plainly; it fixed five of six at once. |
| 403 on every submit with credit left | the key's own spend limit | Set the key's limit above the film's cap. |
| "Remaining budget" is wrong | the ledger isn't the bill | Quote spend only from the provider. |
| Credits spent in minutes on unread prompts | a credit-reset deadline drove spending | Never let a deadline drive spend. |
| Spending continued after a quality complaint | not every spender was stopped | `spend freeze`, then check every provider for queued jobs. |

## Running the work

| What you see | Why | The rule now |
|---|---|---|
| Commands hit the wrong film | an `export` inside a backgrounded shell chain | Name the project on every command (`--project`). |
| Lost picks or state | parallel runs on one state file | Locked read-modify-write (`common.update_json`). |
| Duplicate jobs after a restart | the re-run resubmitted | Job ids are written beside their inputs before anything else; a running take blocks a resubmit. |
| Disk full after a render | ~10 GB of frames per cut | Delete frames once ffprobe verifies the output. |

Deeper: https://claudia.gallery/wiki/failures/
