# Action, camera and cutting: making clips read like a movie

Read this before writing the prompt for any moving shot with action in it (running, fighting, shooting, falling,
a car), and before planning an action chapter on the board. It comes from research done on 2026-10-11: ByteDance's
own Seedance 2.0 and 2.5 prompt guides and API reference, the Seedance 2.0 paper, Higgsfield's guides and Prompt Bank,
practitioner write-ups, and film-studies sources on shot length and coverage. Sources are listed at the end. Items
marked *(untested)* are the sources' advice, not yet proven in a songfilm take.

## Why AI action looks fake

Higgsfield's realism guide names three tells, and the first songfilm sprint (c-s127) had all of them:

1. **Light with no source.** Name the practical: the bulb overhead, the headlights behind, the muzzle flash.
2. **Motion with no weight.** Feet that glide, no push-off, no landing, arms that don't pump, a coat that doesn't
   react. Seedance also adds slow-motion highlights to action by default (the paper presents it as a strength).
3. **A camera that is too smooth.** A gimbal-perfect dolly that keeps the runner the same size reads as a
   treadmill.

And a fourth, from the cut: **one long take per beat**. Action films after 2000 average under 4 s a shot, the later
Bourne films about 2 s, *Quantum of Solace* 1.7 s. A beat built from one 5–10 s generation runs 3–5 times longer than
an action shot, so the film plays like a slideshow of AI shots.

## Cover an action beat as a shot list

- **Plan coverage, not a shot.** Each action beat (a chase leg, an exchange of blows, a gunfight) becomes 3–6 short
  shots from different angles: a wide for geography, a tracking or handheld medium, a POV or over-the-shoulder of the
  pursuer, a 1-beat insert (feet, hand, gun, the yellow file), a reaction close-up.
- **The smallest readable unit is three shots:** intent (he sees the opening), action, reaction.
- **Shot lengths on the beat grid.** At 120 BPM a beat is 0.5 s and a bar 2 s. One beat for inserts and hits, two
  for reactions and POVs, three or four for moving action, eight or more for an establishing frame or a held comic
  panel. Action peaks average about 2 s; story stretches 3–4 s. Noir rhythm is irregular, so don't cut on every beat:
  impacts and the main cuts land on downbeats and accents, the rest wherever the action is.
- **Readable fast cutting.** Keep the subject near the centre of frame from shot to shot. Keep screen direction:
  restate it in every prompt ("he runs left to right"), and change it only through a neutral shot (a POV, an
  extreme close-up insert, a whip pan, a shot straight down the line). Cut on action: each shot starts on the last
  move of the one before. Hold a wide when the stunt itself is the point.
- **Hits.** Two hits for one: the same blow from two angles, the second on the downbeat. Trim a frame or two at the
  impact. Use a long lens for the hit itself (compression sells contact). Give the camera a reaction on every impact
  (a jolt, a shudder).
- **Build the arc.** Intensity rises through a sequence; a model left alone makes beat one and beat eight the same.
- **Sin City grammar.** The comic panel is the frame: hard light from steep angles, deep shadow, silhouettes in
  negative space, a restrained camera with the odd snap zoom onto a face or a gun, spot colour planned on set. Hold
  the panel frames; let the chase and fight inserts carry the speed.

Templates for a 10 s beat (20 beats):

| Chase (archive) | Beats | Size, camera | Content |
|---|---|---|---|
| 1 | 4 | Wide, high angle, locked | He sprints left to right; the hunters' silhouettes at the far end |
| 2 | 3 | Medium, side tracking, handheld | He runs, glances back |
| 3 | 2 | Over the lead hunter's shoulder, handheld | The gap closing |
| 4 | 1 | Insert, close-up | His hand topples a shelf of boxes, cut mid-motion |
| 5 | 2 | Close-up, low angle, handheld | The hunter flinches from the falling boxes |
| 6 | 8 | Wide follow, ending in a whip pan | He bursts through the door into the rain |

| Fistfight | Beats | Size, camera | Content |
|---|---|---|---|
| 1 | 4 | Full shot, locked | The room and who stands where; a missed swing |
| 2 | 2 | Over the thug's shoulder | He sees the opening |
| 3 | 2 | Long lens, tracking the fist | The punch, cut at contact |
| 4 | 1 | Reverse close-up | The same hit again, on the downbeat |
| 5 | 7 | Wide, handheld, one short slow-motion beat | The thug crashes through the table |
| 6 | 4 | Low-angle close-up, silhouette | He breathes; hold it like a panel |

| Gunfight | Beats | Size, camera | Content |
|---|---|---|---|
| 1 | 4 | Wide, low angle, locked | Shooter, gunmen, hostage in one frame |
| 2 | 2 | Medium close-up, push-in | The draw |
| 3 | 1 | Close-up insert | The muzzle flash |
| 4 | 1 | Medium reverse | Gunman 1 hit, on the far side of frame (the bullet's direction carries across the cut) |
| 5 | 2 | Medium, handheld | Gunman 2 hit, on the downbeat |
| 6 | 6 | Wide, steady follow | He crosses to the hostage |
| 7 | 4 | Close-up, rack focus | The hostage, then him |

## Several shots in one generation

Seedance generates real cuts inside one clip, and ByteDance recommends it: "the ideal prompt form for a complex video
is a timeline-based storyboard." For chases and fights their guide recommends separate clips edited together
("segmented stitching"). Use both: one generation per beat holding 2–4 shots, and the edit cuts between beats.

- **Seedance 2.0 / 2.0 Fast / 2.0 Mini:** label the shots `Shot 1:`, `Shot 2:`, `Shot 3:` and start each later shot
  with the cut ("Cut to a close-up of his shoes…", "The camera cuts to…"). 2.0 does **not** follow timestamps
  ("Seedance 2.0 does not respond to timestamps and only responds to shot numbers"), so give the order and let it
  pace them. The official examples hold about 3 shots in a 4–15 s clip.
- **Seedance 2.5:** integer-second ranges with no gaps (`Shot 1 | 0-2s`, `Shot 2 | 2-4s`, or `[0s-2s]`); the official
  FAQ shows 8 shots in 13 s, so 1–2 s shots work. Per-shot budgets land the cuts near the plan; without them the model
  front-loads time. "No cuts." gives one continuous take. Higgsfield ends each shot with `Hard cut.` *(untested)*
- **First frame vs references.** In first-frame mode the plate opens shot 1 only; later shots are new angles the
  model invents in the same world, so restate the look, wardrobe and light once at the top ("the same inked
  semi-comic style, the same man, coat and yellow folder in every shot").
- **One camera move per shot.** "Try to specify only 1 type of camera movement in a single shot." Two moves are two
  shots.
- **Prompt shape** (official order): who and what, where and what atmosphere, how it is shot, then style, quality and
  constraints. Inside each shot: the camera or the cut first, then the action, then position changes. Seedance 2.5
  likes labelled sections (style and constraints, characters, location, first frame and blocking, the shots).

## Camera language that works in plain text

Official terms Seedance reads directly: shot sizes (extreme wide, wide, medium, medium close-up, close-up), moves
(push in, pull out, pan, track, follow, orbit, tilt, handheld shake), angles (low angle, overhead, first-person),
and on 2.5 one-shot/long take, dolly zoom, FPV, bullet time, handheld shot, speed ramp. For anything niche, write the
term plus a plain description of what the lens does. Describe the camera as a physical rig: lens or field of view,
distance, speed, the end framing, and the move it must not become.

| Move | Plain-text phrasing |
|---|---|
| Handheld (chase) | "Handheld shoulder-rig camera, the operator running backward; the frame jolts with each of his strides and reframes late, never gimbal-smooth." Official 2.0 chase: "A handheld camera rapidly tracks forward, with slight realistic camera shake." |
| Handheld (fight) | "Handheld, close to the fight, the camera flinches on each impact and recovers." |
| Locked panel | "Locked-off camera, fixed position, the frame holds like a comic panel." |
| Whip pan | "Hold on A; a whip pan of under half a second smears into motion blur and lands on B with a slight overshoot and settle." |
| Crash / snap zoom | "Camera fixed; an abrupt optical zoom in under half a second from a medium shot to a tight close-up on his eyes, with a hard stop; not a dolly." |
| Snorricam | "A rig fixed to his chest: his face stays locked at the centre while the world bobs and sways behind him." |
| Low tracking | "Camera just above the ground beside his feet, tracking sideways at his speed, never rising." |
| Rack focus | "Rack focus: the foreground goes soft while the man in the background sharpens." |
| Dolly zoom | "Dolly zoom: the camera moves back while zooming in, so his head stays the same size and the aisle stretches behind him." |
| Bullet time | "Time nearly freezes, the rain hangs in the air, while the camera arcs around him at normal speed." Only when slow motion is wanted. |

Lens: a wide lens (24–28mm) exaggerates speed toward or past the camera; a long lens compresses a punch but makes a
runner look stuck in place. Motion blur comes from the shutter: "24fps, 180-degree shutter, natural motion blur on
hands and feet" *(untested)*. Seedance outputs 24 fps natively, so retiming to 24 fps changes nothing.

## Motion with weight

- **Name the body parts, the range, the speed and the force** (official 2.0 rule): "push hard off the ground",
  "arms pumping", "quickly turn the head".
- **Contact and consequence.** "His shoes slap the wet concrete", "loose papers kicked up at every footfall", "each
  step lands heel-first and rolls forward", "the coat snaps behind him". Say what carries the weight.
- **Countable beats with an end.** "Four strides, then he glances back over his shoulder." An open-ended action loops
  or morphs.
- **Speed cues around him.** Foreground objects passing close to the lens ("steel shelf uprights whip past inches
  from the lens"), puddles splashing, light sweeping across him. Let him gain on the camera or pass it; never lock a
  runner to a camera moving at his exact speed.
- **Real time.** Seedance adds slow motion to action on its own. Ask for "real-time speed" and leave out every slow
  motion word; if a fight needs one slow beat, give it one, 0.5–1 s, and snap back. *(untested wording)*
- **Sprinting is a known weak spot.** ByteDance's guide: "try to avoid high-burst, large-dynamic actions such as
  sprinting, big jumps, and violent rolls." Their own running example lets the camera ("the camera shakes quickly")
  and the cut carry the energy. If a run still floats, tone down the verb ("runs hard") and shorten the shot.
- **Fights: one strike per shot.** Wind-up, contact and reaction can be three shots. One fighter striking toward an
  off-screen opponent is more reliable than two bodies in contact. "Moment of contact, his head snaps sideways."
- **Close with the anti-distortion line** (official form): "Keep facial and body proportions stable, limb anatomy
  natural, motion continuous, with no stiffness, clipping, stuttering or distorted limbs; all movement follows
  real-world physics." Negatives are fine for camera, format, text and audio; avoid them for a character's state.

## The Blender previs: camera, not body motion

- On OpenRouter a first frame and a reference video can't be combined: "If both fields are provided, `frame_images`
  takes precedence". A previs clip therefore runs in reference mode (the plate as an image reference, named as the
  first frame), and the opening may not match the plate exactly.
- **A grey mannequin's motion transfers.** In c-s127c the stiff walk-cycle legs and the camera locked to the runner
  came through as a stiff, treadmill run. Use a previs for camera paths, geography and timing; don't use one for a
  run or a fight unless its motion is good (a filmed reference or real motion capture). Seedance 2.5 officially takes
  a coarse "3D clay-model" video as a motion reference ("Simple, coarse-grained 3D clay-model video generally works
  better").
- For runs and fights, first-frame mode with a shot-list prompt is the default; the previs is for slow, planned
  camera moves (a push down an aisle, a crane down a fire escape).

Tested on Muse ("Frozen Love"): a draft video carries camera, blocking and hand-offs very well and ruins dance, hands
and looks. The table is in `film-production.md`.

## In the edit (free)

- Use the best 1–3 s of each take; vendors who cut Seedance action keep about a third of each clip.
- A 1.1–1.15× speed-up on a run cures slow-motion drift cheaply (detach the audio first). Not on dancers or gestures:
  their arms read as unnaturally fast.
- Synthetic handheld shake, grain, a touch of blur and a vignette sell a too-clean take. Tested on c-s127v
  (ffmpeg 8.1; looked at frame by frame, not yet watched in motion):

```bash
ffmpeg -ss 0.5 -t 3.2 -i in.mp4 -an -vf "setpts=PTS/1.15,fps=24,rotate=a='0.004*sin(2*PI*t*0.7)+0.002*sin(2*PI*t*2.3)',scale=iw*1.1:ih*1.1,crop=iw/1.1:ih/1.1:x='(in_w-out_w)/2+14*sin(2*PI*t*0.9)+6*sin(2*PI*t*2.7+1)+3*sin(2*PI*t*5.3)':y='(in_h-out_h)/2+10*sin(2*PI*t*1.1+2)+5*sin(2*PI*t*3.1)+2*sin(2*PI*t*6.1)',scale=1280:720,gblur=sigma=0.5,noise=alls=7:allf=t+u,vignette=PI/5" -c:v libx264 -crf 18 -tune grain -pix_fmt yuv420p out.mp4
```

- Cut on the music: impacts on downbeats; let some cuts fall off the beat. One music-video editor cuts the story
  without the music first, then fits it to the track.

## Sources

- ByteDance (BytePlus ModelArk): Seedance 2.0 prompt guide https://docs.byteplus.com/en/docs/modelark/seedance-2-0-prompt-guide ;
  2.5 prompt guide https://docs.byteplus.com/en/docs/modelark/seedance-2-5-prompt-guide ; API reference
  https://docs.byteplus.com/en/docs/modelark/create-video-generation-task-api ; portrait assets
  https://docs.byteplus.com/en/docs/modelark/seedance-portrait-asset-guide
- Seedance 2.0 paper https://arxiv.org/abs/2604.14148
- OpenRouter docs repository (video generation guide, openapi.yaml) https://github.com/OpenRouterTeam/docs
- Higgsfield: AI video realism https://higgsfield.ai/blog/ai-video-look-real-2026 ; Academy Prompt Bank
  https://higgsfield.ai/academy/apps/prompt-bank
- Segmind's measured multi-shot tests https://blog.segmind.com/advanced-seedance-2-5-prompts-5-expert-patterns-tested-2026/
- Shot length: Cutting et al. 2011 https://pmc.ncbi.nlm.nih.gov/articles/PMC3485803/ ; Bordwell
  https://www.davidbordwell.net/blog/2007/08/17/unsteadicam-chronicles/ ; Fury Road https://vashivisuals.com/?p=5288
- Coverage and cutting: https://www.studiobinder.com/blog/best-car-chase-scenes-shots/ ;
  https://www.premiumbeat.com/blog/how-to-edit-fight-scene ; https://nofilmschool.com/2014/12/jackie-chans-9-principles-action-comedy ;
  https://hackernoon.com/how-to-cover-a-fight-scene-in-ai-generated-video-so-the-audience-can-follow-it
- Sin City production: https://www.livedesignonline.com/comic-art-sin-city
