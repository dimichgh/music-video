# Muse Video 2: what works

Learned on "Frozen Love" (2026-12-17/18): a story film with a shy couple, a frozen snow-globe world and a chorus
flash mob led by a singer. Every rule here came from a take the director judged, and each was checked with the
critic before they saw it. The project's own notes: `<project>/film/notes/muse.md` and `direction.md`.

## Access

- **Meta direct** (`muse-video-2.0`, `dev.meta.ai`) needs billing set up on the Meta team; without it every paid call
  is `402 billing_not_configured`. Muse Image 2 is only there ($0.01 an image).
- **OpenRouter** `meta/muse-video-2` works through the SSH relay (`references/providers.md`). Body:
  `{model, prompt, duration (4–30 s), resolution: "720p", aspect_ratio, input_references: [...]}` with
  `{"type":"image_url","image_url":{"url":data}}`, `{"type":"audio_url","audio_url":{"url":"data:audio/wav;base64,..."}}`
  and `{"type":"video_url",...}`. The `@Image1/@Audio1/@Video1` tags pass straight through, counted per type in list
  order. There are no `frame_images`: pass the first frame as a reference image and write "the clip opens directly on
  @Image3". It renders in 3–5 min. **Cost: $0.08 per generated second plus $0.08 per second of input video.** Images
  and audio are free inputs.
- **Stills:** gpt-image-2 by the OpenAI API. Prices: a 2048x1152 high sheet costs $0.17, and a 1536x864 high frame
  with 1–2 sheets as references costs $0.14–0.16. gpt-image-2 kept clothes more consistent across sheet views than
  gpt-image-2.6-flare.
- **Tools** (copy into `<project>/tools/`): `scripts/muse/muse.py` (client: upload, images, video
  submit/poll through OpenRouter, budget gate, ledger), `critic.py` (contact sheet, face close-ups, lens check, lips,
  beat) and `faces.swift` (Apple Vision face angles and gaze; build with `swiftc -O faces.swift -o bin/faces`).

## The audio copy: exact sound, lip sync, timing

End every sung or dance prompt with `Copy the audio from @Audio1 exactly without any changes.` The clip then carries
the song window sample-exact (envelope r 0.98, 0 ms offset), and mouths and steps follow it. Put the lyrics before
that line, with times from `analysis/words.json` (`0.16-2.02 s: "City lights"`). Audio copy fails when
`previous_video` is used: every sung shot is a fresh clip.

## Lip sync that the director called perfect

- **A chest-up close-up**, the face about a quarter of the frame's height (about 300 px tall at 720p). In a wide shot
  the singer's face is about 50 px and the lips read as nothing.
- **The isolated vocal stem alone as `@Audio1`**, copied exactly; remux the master in the edit. Mix plus stems gave
  smaller mouth shapes.
- Write "sings ... word for word, with clear, full mouth shapes on every word" and give the lyric times. She can dance
  from the shoulders (shoulder hits, a head snap on the beat) without hurting the sync.
- Keep the expression words warm. "Fierce" and "jaw dropping wide" made a teeth-bared snarl on one word.
- **Judge lip sync by eye, word by word.** Comparing mouth opening with loudness can't see consonant shapes ("sh",
  "w", spread "ee"): the take the director called perfect scored r −0.13 on it.
- Watch for words the transcription left without times (`t0: null`). They are still sung, usually in the gap before
  the next timed word.

```text
5-second continuous shot, no cuts.
References: Lumi from @Image1 is the singer; the clip opens directly on @Image2. @Audio1 is Lumi's voice.
A medium close-up, chest up: Lumi sings the lyrics of @Audio1 straight into the camera, word for word, with clear, full mouth shapes on every word, jaw dropping wide on the open vowels. She dances from the shoulders as she sings: sharp shoulder hits and a quick head snap on the beat, her ponytail and the fur of her hat swinging, a fierce, confident look in her eyes. Behind her, out of focus, dancers in bright short jackets hit their moves.
Lyrics in @Audio1:
0.16-2.02 s: "City lights"
2.42-4.40 s: "shiver on the window."
At 3.6 s she holds the long last word with her mouth open and her eyes on the camera.
Camera: handheld, close and steady, framing her face and shoulders; no push-in.
Copy the audio from @Audio1 exactly without any changes.
```

## A flash-mob dance with energy

What took the chorus from "too soft" to "super perfect":

1. **A performer who looks fast:** the lead aged 22 (was 28), with a short shaggy fur jacket that ends at the waist,
   chunky platform snow boots with fur cuffs, a huge fluffy fur hat and a long high ponytail that whips on every move.
   A long coat hides the body and makes the same moves read slow.
2. **More moves, not bigger ones.** Write the routine in 2-second blocks, one named move per beat, with a quick
   small hit between beats, and say "nobody holds a position for longer than half a second; every move snaps into
   place and stops dead before the next one". "The singer and the dancers do the same routine together." Beat lock
   went from 0.06 to 0.19.
3. **Never write softness in:** "small steps", "shoulder rolls", "each dancer adds their own style" and a 10 s slow
   push-in each make it soft.
4. **A mixed crowd that reads as a real flash mob.** Make an ensemble sheet in which every dancer has their own
   outfit, listed by position so neighbours contrast. Add a ring of onlookers with tasks: phones up, a child on
   shoulders, cups of mulled wine, clapping. The first frame is caught mid-move, with everyone in a different moment
   of the same move.
5. Muse moves land about 0.5 s early. Text alone does not make a crowd move faster than about one move a beat; for
   more pace, cut faster between angles.

```text
10-second continuous shot, no cuts.
References: Lumi from @Image1 is the singer, a 22-year-old performer; the ten flash-mob dancers from @Image2 dance with her, each in their own clothes from the sheet. The whole scene takes place in the Christmas-market square of @Image3, and the clip opens directly on it. @Audio1 is the song Lumi sings.
Night in a snowy old-town square a week before Christmas, a tall lit Christmas tree and glowing market stalls behind. Lumi dances full-out at the front and centre in her short white shaggy fur jacket, huge fluffy fur hat and chunky white platform boots, her ponytail whipping, and sings the lyrics of @Audio1 to the camera with clear mouth movement. The ten dancers are scattered around and behind her at three different depths, each in a different coat colour and hat. A crowd of onlookers fills the edges of the square in a loose ring: people holding up phones to film, a man with a child on his shoulders, friends holding paper cups of mulled wine, clapping and cheering.
Lumi and the dancers do the same routine together, fast and sharp: a new move on every beat and a quick small hit between the beats, so nobody holds a position for longer than half a second. Every move snaps into place and stops dead before the next one.
0–2 s: a knee drive, a kick forward, a jump with both arms flung overhead, a landing in a wide stance with a shoulder pop.
2–4 s: an arm punch down to the right, an arm punch down to the left, a quick spin on the heel, a fast body roll up.
4–6 s: two jumps that land on the beat, a double shoulder hit, both arms slicing across the body.
6–7.7 s: quick kicks left and right, arms flung overhead and snapped down to the sides, coats, scarves and hats swinging, snow kicked up from the cobbles.
7.7–9.3 s: Lumi plants in a wide stance, one hand on her chest, singing the long last word with her mouth open on the held note, while the dancers around her keep hitting fast moves on every beat.
9.3–10 s: Lumi swings half a turn toward the dancers and raises one arm; the dancers jump and land together; the crowd throws their hands up and cheers.
Throughout: the onlookers bounce, clap and film, their reactions staggered; the dancers' eyes are on Lumi, each other and the crowd; snow falls through the lights.
Camera: a slow arc of about 30 degrees to the left around Lumi at chest height, medium-wide throughout, ending with Lumi, the dancers and the cheering crowd in frame in front of the tree.
Photorealistic live-action film, rich night colour, slightly underexposed 35 mm look. Lumi and the ten dancers keep the faces and clothes of their sheets.
Lyrics in @Audio1:
1.1–4.3 s: "Cold to the touch but we burn in the glow,"
4.3–8.6 s: "City lights shiver on the window."
Copy the audio from @Audio1 exactly without any changes.
```

## Story scenes that read as real

- **Eyelines.** Story characters never look into the lens: name what they look at ("eyes toward the road"). The first
  frame sets the gaze, so check it before spending: a still with a face turned to the lens makes a take that keeps it.
  Only the singer may sing to the lens.
- **The reaction follows its cause.** She smiles *after* she has seen him slip. The director chose a take for this
  alone: the other take smiled first.
- **Shy glances.** Muse turns "his eyes flick to her for a moment" into a full head turn held for 3 s, twice in two
  takes. In a shared wide, keep him in profile "from start to end" and give the stolen glance its own short close-up.
- **Physical comedy** written as physics works on the first take: "his front foot skids, arms fly wide, he grabs the
  shelter post and stays upright".
- **Breath:** never write breath, steam or vapour, and say "the night air is clear around every face". Muse still
  adds street steam behind heads on its own; the director accepted it as street steam, but never from a mouth.
- **Extras with tasks** (an elderly woman looking into her gift bag, a passenger on a phone): never two people alone
  in an empty street.
- **Slow intimate moves:** give durations ("over 2 s"), not speed words.
- **Frozen figures** (people as resin figurines) hold still through a slow dolly while a blink at 3 s and parted lips
  at 8 s land as scripted. The director wants some of these as real clips, with camera moves, blinks, snow, fog and
  blinking lights, not only stills moved in code.

```text
10-second continuous shot, no cuts.
References: Mila from @Image1, Nik from @Image2 and an elderly woman from @Image3, each wearing exactly the clothes of their sheet. The whole scene takes place at the snowy bus stop of @Image4, and the clip opens directly on it.
Night on a quiet city street a week before Christmas; snow falls softly and the pavement is glazed with patches of ice. Mila (168 cm) stands in the foreground on the left at the near end of a lit glass bus shelter, side-on to the camera, gloved hands in her coat pockets, her eyes on the road to the right, watching for the bus. The elderly woman sits on the shelter bench behind her, a paper gift bag on her knees. Nik (182 cm) walks along the pavement from the far end of the frame toward the shelter's far corner post, in the middle distance, full figure, eyes down on the phone in his hand; a dark glassy patch of ice lies at the foot of that post, a step ahead of him.
0–3 s: Mila waits, shifting her weight from one boot to the other, eyes on the road. Nik walks on at an easy pace, reading his phone.
3–5.5 s: Nik's front boot slides forward on the ice; his arms swing wide, the phone held high, his body tips back; he grabs the shelter's corner post with his free hand, catches his balance and stays upright.
5.5–7.5 s: Nik tugs his coat straight and slides the phone into his pocket. Mila's eyes slide toward him without turning her head; she presses her lips together and a small closed-lip smile escapes; she lowers her chin into her red scarf. On the bench, the elderly woman looks up at Nik over her glasses, then back down to her bag.
7.5–10 s: Mila turns her head slowly back to the road and watches for the bus, the smile fading. Nik stands very straight and looks up the road for the bus.
Throughout: the night air is clear and crisp around every face; snowflakes drift through the lamplight, a car passes slowly on the far side of the road with its headlights on, string lights glow in the shop windows across the street.
Camera: a slow, steady push of about one metre toward Mila at eye level, from wide to medium-wide, ending with Mila's face in profile in the foreground and Nik full figure behind her.
Photorealistic live-action film, slightly underexposed 35 mm look, warm shelter light against the blue night. All three keep the faces and clothes of their sheets.
No speech, no music; soft wind, boots crunching on snow, the scrape of a boot sliding on ice.
```

## Faces

- Image models default to one averaged "pretty" face, and viewers read it as AI. Stacking flaws (gap teeth, moles,
  sticking-out ears, a unibrow, acne marks) makes faces ugly: rejected outright.
- What the director liked: mixed heritage, East Asian with European (Korean-Swedish, Japanese-Norwegian,
  Filipino-Danish, Tatar-Belarusian, Kazakh-Russian), one or two attractive memorable features (a beauty mark,
  freckles, dimples), flattering editorial light, real skin texture, softly retouched and never airbrushed.
- **Cast from a four-up casting sheet:** one 2048x1152 image with four candidates labelled A–D ($0.17). Build the
  five-view character sheet from the chosen panel.
- In fast dance shots the face matters less: the director kept a plainer singer face, because "in this dynamic the
  features are not that visible".

## The critic, before anyone sees a take

Run `critic.py --clip ID` (or `--image` for a still) and look at its `sheet.jpg` (frames every 0.25 s) and
`faces.jpg` (the two largest faces every 0.5 s, with yaw, pitch and gaze).
- **Lens:** |yaw| < 12° and |pitch| < 15° with centred pupils is "LENS". The gaze check is horizontal only, so a
  face looking down at a phone can flag falsely.
- **Beat:** motion onsets in the feet band against the beat grid. Read it as a comparison between takes, never as a
  pass mark.
- **Lips:** inconclusive by design (see above). Judge by eye.
- The checklist (still gate S1–S8, take gate T1–T14) is in the project's `direction.md`. Fix in this order: the still,
  then the prompt, then a re-roll.

## What failed

| Failure | Rule |
|---|---|
| Both leads stared into the lens in a "frozen" intro | Name every eyeline; check the first frame's faces before spending |
| Breath on the bus window, then breath plumes | No breath words; the window is already fogged |
| A 3 s stare in place of a stolen glance (2 takes) | The glance goes into its own close-up |
| Dancers grouped by colour, an empty square | An ensemble sheet with individual outfits; a crowd ring with tasks |
| A "soft" dance | The prompt said "small steps"; use one move a beat with hits between, a short jacket and a performer of 22 |
| The singer's lip sync was "almost not there" | It was a wide shot: use a chest-up close-up with the vocal stem alone |
| Casting round 1 was "so ugly" | No stacked flaws; mixed heritage, one feature, flattering light |
