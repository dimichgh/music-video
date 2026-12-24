# Making a whole film out of generated shots

What "Frozen Love" (2026-12, 5.5 minutes, two leads, a singer, a flash mob, two versions) added to the method. It used
Muse Video 2, Muse Image 2, gpt-image-2 and free 3D drafts; paid calls came to about $53, retakes and rejected ideas
included. Every rule comes from a take the director accepted or rejected. The rules about drafts, continuity, repairs
and the edit should carry over to other models; the wording was only tested on Muse. Prompts and prices: `muse.md`.

## The loop for one scene

1. **A free draft** (three.js or Blender) of the whole scene, cut to the song, with sound. The director corrects the
   story here, where a change costs nothing. Several scenes took two or three drafts and then filmed at the first take.
2. **An independent critic** on the draft: a fresh agent with the story and the rules, not your preference.
3. **Stills** for the first frame of each shot, and the last frame when it matters. Lay them side by side and run the
   continuity list below. A still costs cents; a mistake in it is in every take.
4. **One approval with an amount** for the scene ("up to 0.40").
5. **Film**, look at every frame, repair what is free to repair, cut, show the scene joined to the scene before it.
6. **Log the verdict in the director's words**, with the frame ranges used and why the other takes were rejected.

A quality complaint stops spending on that scene until a new plan with an amount is approved. Keep the best take and
fix only what was named: refilming an approved look to fix a scarf lost the look.

## What a 3D draft may and may not do

| Send the draft as | Good for | Bad for |
|---|---|---|
| Nothing (you use it to write the prompt and build stills) | acting, hands, dance; most shots | exact camera timing |
| A layout for a still ("keep exactly its camera, framing and layout") | positions, geography | places: houses and shelves keep the draft's plastic look even after an edit. Build the place from an approved photo and give the layout in words |
| A reference video | camera move, blocking, timing, hand-offs between people | dance and hands (puppet poses, floating), looks (toy streets and cars) |

- **A guide video beats words and pictures.** Never send a take or a draft that shows the fault you want gone.
- Name the stand-ins that are not props, or the image model paints them in literally.
- Measure frame-to-frame motion of a draft before showing it: held poses read as "it got stuck".
- A draft's figures put arms through rails and hands into boxes. Say the contact in words ("forearms on top of the
  handrail, nothing passes between the bars") and enlarge the hands in the still.

## First and last frame

Muse has no frame inputs, but a reference image named as the frame works: "The first frame is exactly the photograph
@Image1. The last frame is exactly the photograph @Image2."

- **Camera flights** (out of a crowd over a town, out through a glass ball, through a window) work very well this way:
  say what stays in the middle and that new things enter only at the edges.
- **One still of a later moment** makes the model dissolve into it. Give the first frame too.
- **Two stills of one small move** can hide a jump. Ask for a cut, or give one still.
- To carry a tiny detail across a cut, start the next clip from a real frame of the last one, not from its still.
- For a two-shot give only the finished still, no face sheets, and state the left-to-right order of people and objects.
- A person who is not in the reference images must not be named in the prompt: a stranger in the wrong coat appears.

## Editing stills

- "Keep exactly the same ... Change only ...", **one change per edit**. Clothes named for one person leak to another.
- Make the empty place first, then add the hand or the object by an edit.
- A material change (a person turned to resin, plastic or ice) is a second edit pass that changes only the material and
  names each part's own color. In one prompt with the scene it does not hold.
- "Four years later" needs a new haircut, a beard, new clothes and more color, not only a new coat.

## Continuity list, before filming and on every take

- **Fixed objects:** list the lamps, posts, stairs, trees and doors with their place relative to each person; compare
  all stills of the scene side by side. A lamp that changes sides between cuts was seen at once.
- **Left or right hand**, written down for every shot. Mirroring a clip to fix a hand flips the coat and the lamp too.
- **Count** people, hands, skates, boxes, rings. Three skates and a ring that gave the ending away both got through once.
- **Cause before effect:** nothing moves before it is touched; a hand that moves a thing visibly holds it.
- **A hand is shown attached to its person.** Close-ups of a lone hand and an object were rejected each time.
- **The first second of every take, frame by frame:** figures change size or slide there, and averages hide it. Judge
  walking by the feet against the ground.
- **The secret stays secret:** when the story hides something, write who may see it and check every frame for it.
- Whoever will react stands still before reacting; the reaction starts after the cause.

## Crowds and dance

- Dance from a still, the character sheets, the song and a list of moves, one per beat or per second. No draft video.
- **Close to the crowd it is wild; the farther the camera flies, the calmer it gets.** Film the wild part near, then cut
  on a beat to the flight.
- A crowd given the song, or one list of moves, jumps in step. No audio and "everybody in an own tempo" helped only
  partly, and five other recipes failed. Change the shot, not the wording.
- Tiny people from above look like toys. Start inside the huddle looking up, or stay near.
- Hands of a moving singer merge with frozen figures behind her. To show "everybody jumps, then freezes", start from
  the top of the jump and let them stop dead in the shot; don't cut to people who are already still.

## Backgrounds that live

With a locked camera the model freezes the street behind close people, and the director sees it. Either move the
camera a little, or film the same empty view as its own clip with passers-by and put it behind the people with person
masks (`bin/person_masks`). Lamps should shimmer and snow should fall in every shot, titles included.

## Repairs

| Repair | Verdict |
|---|---|
| Another frame range, another cut point, an insert of another person for 0.7 s | always the first choice |
| A closer crop to hide crossing legs, a background change, an extra person | works, up to about 1.5x |
| Two takes from the same still and a locked camera, combined person by person | works |
| New real background behind approved acting, when the edited still lines up within 2 px | works |
| Slowing with real in-between frames (`slowmo.swift`, Apple's on-device frame interpolation) | works |
| Speeding up a shot with bodies in it to catch up with the song | never: arms fly. Cut to another shot instead |
| Super resolution on a singing face | never: it paints the lips smooth. Original pixels, light sharpening |
| Painting on anything that moves (snow, hands, a line in the snow) | never: it was seen every time |
| A mirrored patch behind a light that changes | never: take the place from clean frames of the same clip |

Look at every retouch enlarged, frame by frame, over the moment the light changes.

## The edit

- **One list is the film:** `cut.py` (in `scripts/muse/`) reads `film/edit/timeline.json` (what plays, from which frame)
  and `film/board/shots.json` (when), and renders frame-exact at 24 fps. `status` shows what is approved, drafted and
  missing in seconds. Keep a copy of the list per version you show.
- **A second version is an entry, not a copy:** `_versions.<name>` replaces only the scenes that differ, and
  `--version <name>` renders it. A fix in a shared scene then lands in both.
- Providers sometimes return 30 fps clips. Convert with `fps=24` before counting frames.
- Show a scene with the one before it: most continuity faults live on the join.
- **Before the final render goes out:** frame count, no frozen stretches, sound length, and the flash check
  (`flash.py`: fails when 25 % of the picture flashes more than three times a second). Blinking lights and sparkles
  come close to the limit.
- Titles drawn in code in the film's own material (frost that draws the name, a star that trails it) cost nothing.
  Give them their own sound, and match it: hissing sparks, not bells.

## Vertical Shorts from a 16:9 film

- Crop the approved film shots first: a tracked crop from the original pixels, never stretched.
- Film real vertical shots only for the singing close-ups. Use a **vertical crop** as the reference picture; a 16:9
  reference gives people stretched by about 20 %. State the head's height ("one quarter of the picture's height").
- Start on movement, keep the story insert short, end on the title, and link the film in the description.
