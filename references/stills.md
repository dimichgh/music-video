# Stills: the lead and the plates

Method adapted from the Claudia wiki (claudia.gallery) by anabology.

A plate is the still a shot is built on: moved in code, given depth, or handed to a video model as a clip's first frame
or image reference. This page covers the lead's identity text, plate prompts, getting the images (Midjourney by hand,
gpt-image by API), and picking and fixing them. Plate prompts live on the board (storyboard.md). Below, `sf` is
`<skill>/.venv/bin/python <skill>/scripts/sf.py`; every command names its film with `--project <film>`.

## The lead's identity is text

The Claudia films (487 Midjourney prompts, 1,595 images, about 330 plates) kept one face with no character reference,
no trained model and no face swap: one paragraph of identity text in every prompt, and a habit of checking what came
back. Two other ways were tried and dropped. Redrawing each plate's face with an image model drifted from the look and
refused some poses; face sheets used as image prompts over-conditioned (a whole sheet imported its multi-head layout,
and a single face put a close-up-sized head on a distant figure).

1. **Verbatim, every time.** Paste the identity text into every prompt that shows the lead. Never paraphrase it.
2. **Two forms.** A full form for close and medium shots; a short far form for full length and wider, because the full
   text makes Midjourney crop in to the face whatever the framing says.
3. **Pin the age and the ethnicity.** Without the ethnicity, Midjourney changed it from shot to shot (twelve ESCAPE
   VELOCITY plates were re-rolled for it). State an exact age plus adult bone structure. Never write "young": it drifts
   an adult toward a teenage face. In the Claudia films "young", then "mid-twenties", both came back reading teenage;
   the wording now states an exact age (28) and an angular adult face, and a plate reading under about 25 is discarded.
4. **The head never changes; the clothes can.** Hair, face, skin and any signature mark or accessory stay fixed. The
   wardrobe changes per world, described as garments (cut, fabric, colour), never as a designer, brand or celebrity.
5. **No face images as references**, unless the person supplies them and has the right to (their own face, or someone
   who agreed). Even then keep the weight modest and lower it as the shot widens: the films' one image-referenced
   subject, a porcelain sculpture of the lead's face, used `--iw 0.75` close and `--iw 0.4` wide. songfilm's API path
   takes no reference images; in Midjourney the person adds them by hand.
6. **Never** anything that reads under-age, and never sexualised posing.

The canon lives in project.json: `lead` is `{"name", "canon": <full form>, "far": <far form>, "never": [...]}`, and
other recurring people go in `cast` as `{key: identity text}`. No command writes these: edit project.json and record the
person's yes with `sf decide`. `plates book` flags any plate on a lead shot whose prompt lacks `canon` or `far`
verbatim, and any "young" while a lead is set. It does not check `cast` or `never`: check those by eye.

### Writing a canon

Fill this in once, test it on four plates (below), and never change the head text without testing again.

```text
Constants  hair: colour, cut, length, texture · face: shape, skin, eyes, marks · exact age · build ·
           one signature that reads at thumbnail size · fixed accessories · the one colour that is theirs
Full       a <age>-year-old <ethnicity or heritage> <woman/man/person> with <adult bone structure>, <skin>,
           <hair>, <signature>, <fixed accessory>
Far        a <ethnicity or heritage> <woman/man/person> in their <decade>, <skin>, <hair silhouette>, <signature>
Looks      <world>: <garments, by cut, fabric and colour>   (one line per look; the head text never changes)
Manner     resting face, how they move, how they sing (for clip prompts)
Never      a second signature, logos or text on clothes, anything that reads under-age, "young",
           designer or celebrity names, generated lettering        (this list goes in `lead.never`)
```

Choose the signature by its silhouette at thumbnail size, and keep its colour a small accent. The Claudia films found
theirs with a casting batch: three hair directions, each as a turnaround, a walking shot and a face sheet.

## The prompt, in order

framing → identity text (full or far) → wardrobe → the action and the place, with where the lead sits in the
frame → empty space for type when the shot carries words ("the left third empty sky") → the film's style family
(light, palette, grain, finish: the same closing words on every prompt, or one set per chapter's light; keep them in
project.json `look.style_family`) → "no text, no letters, no logos", always last. Generated lettering is garbled.

| Board framing | Prompt opens with | Identity |
|---|---|---|
| ECU, CU, MCU, MS | extreme close-up, close-up, medium close-up, medium shot | full |
| MWS, FS | medium wide, full-length | far |
| WS, EWS, AERIAL | wide, extreme wide, aerial | far |
| OTS | over-the-shoulder | the canon of whoever owns the shoulder |
| INSERT, POV | insert, macro, pov | none, unless part of a person shows |

`sf plates book --project <film> [--provider midjourney|openai|openrouter]` writes `plates/prompts.md` (a copy block per
plate, with its shots and, in a lyric film, its lyric), `plates/jobs.json` (each job and its hash) and the estimate,
and lists each plate's problems: framing not first, the closing phrase missing, the lead's text missing, a banned word,
"young", or over 800 characters for Midjourney (past that, Midjourney rewrites the prompt in its own words). Fix them
all before running.

Lessons from the Claudia films: a feature asked for as an adjective goes missing, so make it the subject of the
sentence; name an object's exact form (an unnamed robotaxi came back as an old sedan); describe every extra by age,
build and hair, or a crew comes back as copies of one man; crowds tangle limbs and double faces, so make the set with
the lead alone and add people with `plates edit`; a sheer, bare-shouldered look read as nude, so choose a structured
look rather than fight a filter.

## Midjourney, by hand

Midjourney has no API and its terms forbid automating it, so the person runs the book.

- Paste each block into midjourney.com, where V8.2 is the default model. Use `--ar 16:9 --raw`, and `--hd` for finals
  (the Claudia films ran every plate with `--raw --hd`). The book appends project.json `plates.mj_params`, whose
  default `--ar 16:9 --raw` follows neither the film's aspect nor a plate's own `aspect`: set it per film (`--ar 9:16`
  for a vertical film, `--hd` added for the final batches).
- `plates.mj_profile` appends `--p <code>`. A personal profile carries taste; never publish its code.
- V8.2 has no `--cref` or `--oref` (ESCAPE VELOCITY's `--oref` test batch was refused outright); `--edit` replaces them.
- A job returns four images in about a minute (45–50 minutes for 50 jobs). Download into `plates/inbox/`, then run
  `sf plates ingest --project <film>` (or `--inbox <dir>`). Ingest matches each file to its job by the prompt and job id
  in the file's own metadata (PNG text or XMP), then by filename, never by position; it files it as
  `plates/cands/<plate>/<n>` and, from the default inbox, moves the download to `plates/inbox/_ingested/`. An unmatched
  file is usually a long prompt that Midjourney rewrote: copy it into its plate's `cands` folder by hand, and say so.
- Downloads carry their job id in XMP: strip the metadata from anything you publish.

## gpt-image, by API

`--provider openai` generates with `gpt-image-2.5-flare` and edits with `gpt-image-2.5-sunburst`. Sizes must be
divisible by 16: the tool asks for 2048x1152 at 16:9 and 1152x2048 at 9:16. High quality at 2048x1152 costs about
$0.042 an image (`--quality`, default high; `--n` candidates per plate, each one paid). There is no seed, so a re-run
is a new roll. A moderation block comes back as a 400 `moderation_blocked` and is logged as refused, at $0. Never
disguise a prompt to get it past a filter; rewrite the shot.

Nothing spends without a locked prompt and a recorded yes:

1. `plates book` locks each prompt as a job hash and prints the estimate (`est_usd`).
2. Show the prompt book and the cost, and ask: "These <N> plates cost about $<X>. Go?" Silence never approves spending.
3. Record the yes verbatim: `sf spend approve --project <film> --scope plates --only <ids> --text "<their yes>"`.
4. Run `sf plates gen --project <film> --only <ids>`. One approval pays for one run: a re-run (`--force`) needs a new
   yes, and a changed prompt makes the approval stale. `--dry-run` spends nothing and reports each plate as
   approved or blocked (and why).
5. Edits draw on an allowance: `sf spend approve --project <film> --scope edits --usd <N> --text "<their yes>"`; each
   edit is estimated at 1.3x a generation. `sf spend freeze` stops all spending. Quote real spend only from the bill.

## The lead checkpoint: four test plates

Before any batch, run four plates of one look at four distances in a plain set: close-up and medium (full form), full
length and wide (far form). They show how much face survives at each scale and whether the style family holds. Put them
on the board as plates (`board set --plates`, keys such as `lead-cu`, `lead-ms`, `lead-fs`, `lead-ws`; this needs a
drafted board), book them, run them (by hand, or `plates gen` after a yes), then
`sf plates sheet --project <film> --only lead-cu,lead-ms,lead-fs,lead-ws`.
Show the four, numbered, and ask: "Is this the lead? Flag any wrong face by number. (Default: yes, go on.)" Record the
answer with `sf decide --project <film> --gate lead --text "<their words>"`. A flag changes the canon text, and the
four run again.

## Reference images: one face, one layout

Text alone lets the face drift between images (the lead checkpoint shows it). Once the lead is picked, give every plate
where the face shows that picture as a reference: `"refs": [{"file": "plates/cands/lead-cu/2.png", "role": "face"}]`
on the board's plate. Roles: `face` (keep the identity, nothing else), `face-older` (the same man aged as the prompt
says), `layout` (a Blender previs frame: keep camera, framing and positions, none of its grey). `plates book` puts
the roles in front of the prompt and locks each reference file's hash into the job, so an approval covers the exact
references; `plates gen` sends them to the edits endpoint (about 1.3x a plain generation). Face references only for
shots where the face shows; a figure from behind needs none.

## Graphic noir: black and white with spot colour

A look in the manner of the 2005 graphic-novel noir films, done the way they were made: shot (here, generated) in
colour, lit for a high-contrast black and white, graded in post with chosen hues kept (`sf look`). Measured on 65
curated stills of the first film, and from interviews with its makers (sources below).

- **Colour is rare and small.** About 70% of frames have no colour at all; a lone red dress can fill 0.2% of a wide
  frame. One hue per frame; a second only as a small accent. Never red, yellow and blue together. The board audit
  enforces `look.max_spots` per shot and warns per chapter; aim for no more than a third of shots in colour.
- **Tone:** about half of each night frame near black, a thin band of grey kept (5-20% midtones), skin keeps its
  shading, near-white under 3% except in backlit shots. These are `look.targets`; `sf look` measures every graded
  image against them.
- **Light for the grade:** one hard key from a steep angle plus a rim, most of the frame in shadow, neutral wardrobe and
  set, and the one coloured object in a hue nothing else in the frame shares. In a yellow scene ask for pale,
  cool-lit skin: yellow keys catch skin (the makers painted a yellow character blue on set for this reason). Each hue
  has a minimum saturation in the grade (`min_sat`) so skin and practical lights stay grey.
- **The kept colour:** saturated and shaded, never clipped (`V_MAX`). In the films reds and blues are deep and only
  yellow is bright; bright red and glowing blue are a choice beyond them (`look.spot_fx`). Brightening red by adding
  white turns it pink; raise saturation with brightness.
- **Glowing white** is the films' other accent: blood, bandages, a talisman. Key the object's real colour and turn it
  white (`"white": ["red"]` in the plate's grade).
- **Techniques worth borrowing,** each used once or twice: a lone colour in a wide black-and-white frame to introduce a
  motif; white silhouettes on black at an emotional peak (`negative`); a slash of light across the eyes only; a
  contrast slam on a hit, until the background burns white (a `slam` treatment); a cast shadow in a hard wedge of light
  for off-screen menace.
- **A negative needs a high-key plate:** solid black silhouettes against a blown-out white background, so the
  inversion gives white figures on black. An ordinary dark night plate inverts to a mostly white frame (81% white in
  one test), and `sf look` flags no tone in `negative` mode: look at the graded copy. A prompt phrase for such plates:
  "colour film still, hard backlight, the background blown out to pure glowing white, the figures solid black
  silhouettes with crisp edges, almost no midtones".
- **Memory scenes** in faded real colour (`faded`) are our own device: neither film has them.

Sources (read 2026-10-10): Post Magazine 2005 cover story (postmagazine.com, April 2005) and 2014 VFX story; Computer
Graphics World, April 2005 ("The Devil's in the Details", cgw.com); Live Design, "Comic Art: Sin City"
(livedesignonline.com); AWN, "Bringing a Graphic Novel to Screen, Literally" (awn.com); fxguide on the sequel; stills
from film-grab.com (both films), measured with the thresholds above.

## Candidates, sheets, picks

- `sf plates sheet --project <film>` writes `plates/sheets/<plate>.jpg` (numbered) and `<plate>.faces.jpg` (the faces
  large, when OpenCV is installed). Look at the faces large before anything is built on a plate.
- The check: every constant of the canon present, once; an adult face of the stated age and ethnicity; natural anatomy
  at 100% (fingers, arms, no doubled face); no text, letters or logos; the look of this world; not a near-duplicate of
  a plate already used.
- Reject only unmistakable failures and keep bold poses; the person judges those. A broken body fed to a video model
  moves, and gets worse.
- `sf plates pick --project <film> --pick <plate>=<n>` (repeat `--pick`); `sf plates list --project <film>` shows
  candidates, picks and shots per plate. Add a doubtful plate's key to `plates/flags.json` to badge it FACE? on the
  board sheet.

## Fix the source, not the frame

- Re-roll, or rewrite the prompt (`board set --plates`, then `plates book`). A new prompt is a new job hash: it needs a
  new yes, and it changes the board hash.
- Or edit the plate: `sf plates edit --project <film> --plate <key> --prompt "change <x>; keep <face, hair, wardrobe,
  light> exactly" [--cand <n>]` writes `<n>e<k>.png` beside its source. Edit models invent details (one turned an
  eight-pointed star into a six-pointed one): re-check the canon on every edit and name exact forms. CLODYSSEY fixed 15
  plates with 16 edits for about $2.22.
- Pick the fix (`--pick <key>=<n>e<k>`) and re-make everything built on the old plate. A clip keeps the start file it
  was made with, so make a new one (`clips new --shot <id> --clip <new id>` starts from the new pick) and point the
  shot at it (`board set --shot <id> --field clip=<new id>`).
- Never paint pixels, and never patch rendered or video frames: a fix in the plate carries into everything made from it.

## Into motion

- **Siblings.** Two clips never start from the same frame (the board audit fails it). Start a second clip from a
  sibling candidate (`clips new --start plates/cands/<plate>/<n>.<ext>`) or from the last frame of the clip before. A
  Midjourney job's three unpicked images are a free sibling pool; with gpt-image each sibling is paid (`--n`).
- **Colour in, look in post.** Generate in the model's own colour and grade in the edit. In ESCAPE VELOCITY, references
  pre-graded to monochrome sent 32 of 59 clips back grey.
- **Downscale before motion.** `clips lock` does it: the pick is scaled (Lanczos) to the clip's output resolution,
  centre-cropped to its aspect and saved as PNG, because full-size stills cause fingerprint-like texture in grass and
  fabric. Keep plates at full size, never upscale them, and compose so the centre crop holds.
- **The first frame carries the lead.** The clip prompt says what must stay exactly: face, hair, wardrobe, set, light.

## No lead

Some films have no on-camera performer: a narrator in shadow, objects, places, or the words themselves. The method
holds; the canon becomes a world canon, written once and pasted verbatim the same way.

| Element | Its canon |
|---|---|
| places | each set as one fixed sentence (architecture, materials, scale, one landmark), plus its light per chapter |
| props | each hero object by form, material, colour and wear, in the same words every time |
| palette | the style family and the accent (`look.style_family`, `look.accent`): what keeps every plate in one world |
| a figure in shadow | a far form only (silhouette, coat, posture), the face never shown; `lead_on_screen` stays false |
| the words | in a type-driven film the type and the graphics perform: more `design` shots, more `surface` type |

Leave `lead` null and the share gate, the two-bar warning and the identity check all switch off; keep the world canon in
`cast` as `{key: text}` and check it in the book by eye. If one object or place is the protagonist, register it as the
`lead` (its full and far texts) so the share gate and the verbatim check work for it; the "young" check then fires on
any prompt that uses the word. The four test plates become a world test (the hero place close and wide, the hero prop,
the figure or the type's surface), recorded with `--gate lead` all the same.

Deeper: https://claudia.gallery/wiki/consistency/ · https://claudia.gallery/wiki/midjourney/
