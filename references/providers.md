# Providers: keys, prices, request shapes

What each service is for, where its key lives, what it costs, and the request shapes the toolkit sends. Prices and
models as of 2026-10-10; `sf clips models --refresh` reads OpenRouter's live list.

| Service | For | How |
|---|---|---|
| OpenAI images (gpt-image) | stills by API, plate edits | `sf plates gen/edit`, key `OPENAI_API_KEY` |
| Midjourney | stills, by hand | no API; the person runs the prompts, `sf plates ingest` files them |
| Google Veo (Gemini API) | motion clips (no lip sync) | `sf clips … --provider veo`, key `GEMINI_API_KEY` |
| OpenRouter | Seedance (lip sync), Kling, Wan, Veo … | `sf clips … --provider openrouter`, key `OPENROUTER_API_KEY` |
| DAW Pro (optional) | a listening room, song generation | its MCP tools, see below |

## Keys

The main names: `OPENAI_API_KEY`, `GEMINI_API_KEY` (a Google AI Studio key; Veo needs the paid tier; `GOOGLE_API_KEY`
also works) and `OPENROUTER_API_KEY`. The toolkit looks in this order and uses the first it finds:

1. **An environment variable** of that name.
2. **The macOS Keychain:** service `songfilm`, account = the name. Copy the key, then store it from the clipboard
   (shell history records `$(pbpaste)`, not the key) and clear the clipboard:
   ```bash
   security add-generic-password -U -s songfilm -a OPENAI_API_KEY -w "$(pbpaste)"
   ```
   ```bash
   pbcopy < /dev/null
   ```
   Don't type or paste a key at the `-w` prompt: macOS's password prompt keeps at most 128 characters, and OpenAI
   project keys are longer, so the stored key is silently cut and every call fails with "Incorrect API key"
   (`sf doctor` flags a key of exactly 128 characters).
3. **A file** `~/.config/songfilm/keys.env` with lines `NAME=value`, readable only by you
   (`umask 077` before creating it).

Rules: a key is read only to go into a request header; it is never printed, logged or written into the film folder.
`sf doctor` says where each key comes from, never its value. A key pasted into a chat is burned: revoke it and make
a new one. Give each key its own spend limit at the provider, above the film's cap.

The OpenRouter key must be a regular API key (OpenRouter Settings > Keys). A management (provisioning) key reads
`/key` and `/credits`, but every model request with it gets 401 "User not found."; through the relay, `sf doctor`
says which kind it is (`openrouter_key`, below). Without the relay there is no such check.

## OpenAI images

- `gpt-image-2.5-flare` generates; `gpt-image-2.5-sunburst` edits (also the edit endpoint's default).
- Sizes must divide by 16: 2048x1152 or 1536x864 for 16:9 (1920x1080 is refused). Quality `low|medium|high|max`.
- About $0.042 for one 2048x1152 image at `high` ($30 per million output tokens); the response's `usage` gives the
  exact tokens. No seed: a re-roll is a new image.
- Edits are JSON: `images: [{"image_url": "<data URL>"}]` plus the prompt; say what changes and what must stay.
- A refusal is HTTP 400 `moderation_blocked`: free, and final for that prompt. Reword the prompt; never doctor an image
  to pass a filter.

## Midjourney

No API, and its terms forbid automation: the person pastes the prompts from `plates/prompts.md`, downloads the
results into `plates/inbox/`, and `sf plates ingest` matches each file to its job by the prompt in the PNG metadata
or the filename (`<user>_<prompt>_<uuid>_<index>.png`). V8.2 by default; `--ar 16:9 --raw`, `--hd` for finals;
`--edit` replaces the older character/omni references. Strip metadata (it carries the job id) before publishing.

## Google Veo (Gemini API)

| Model | $/s (720p · 1080p · 4k) | Notes |
|---|---|---|
| `veo-3.1-generate-preview` | 0.40 · 0.40 · 0.60 | best motion |
| `veo-3.1-fast-generate-preview` | 0.10 · 0.12 · 0.30 | the default |
| `veo-3.1-lite-generate-preview` | 0.05 · 0.08 · – | drafts |

- `POST …/v1beta/models/<model>:predictLongRunning`, header `x-goog-api-key`; poll the returned operation name; the
  finished operation holds a video URI downloaded with the same header.
- Durations 4, 6 or 8 s; 1080p and 4k need 8 s; reference images need 8 s and a non-Lite model.
- `personGeneration: "allow_adult"` for image-to-video; a `negativePrompt` keeps text and logos out.
- Veo always generates its own audio and takes **no audio input**, so it cannot lip sync. The song replaces its
  soundtrack in the edit; keep mouths closed or out of frame in Veo shots over sung words.
- Google's own sources disagree on how the image is encoded (`bytesBase64Encoded` + `mimeType`, as the SDK sends, or
  `inlineData`, as the REST examples show). The toolkit sends the SDK form and retries the other on a 400, which is
  not billed.
- A filtered result comes back done with no samples (`raiMediaFilteredReasons`): free, recorded as `declined`.

## OpenRouter video

- `POST /api/v1/videos` with `{model, prompt, duration, resolution, aspect_ratio, frame_images?, input_references?,
  generate_audio?, seed?}` returns a job id; `GET /videos/<id>` gives `status` (pending, in_progress, completed,
  failed) and `usage.cost`; `GET /videos/<id>/content?index=0` is the MP4. `GET /videos/models` needs no key and lists
  every model's durations, resolutions, frame inputs and `pricing_skus` (`sf clips models`).
- Seedance is priced per token: width × height × 24 / 1024 tokens per second of output. Seedance 2.5 at 720p is
  about $0.23/s, 2.0 about $0.15/s, 2.0 Fast about $0.09/s. Veo 3.1 Fast here is $0.08/s without audio at 720p.
- **A first frame drops the audio reference.** With `frame_images`, Seedance ignores `input_references` audio and makes
  its own soundtrack. Sung clips go in reference mode: the plate as an image reference, the vocal window as an audio
  reference. Motion clips use a first frame.
- **Audio goes by HTTPS URL;** `data:` URIs are refused for audio (images may be data URLs).
- Only Seedance 2.x copies an audio reference into its soundtrack, which lip sync needs.
- **Video references** (a Blender previs for camera and blocking): `{"type": "video_url", "video_url": {"url":
  "https://..."}}` in `input_references`, Seedance 2.x only. HTTPS only (a `data:` video is refused with 400). With
  `frame_images` the video is dropped, so send the plate as an image reference too and name it in the prompt
  ("Opening frame is [Image 1]... Refer to the camera movement in [Video 1]..."); the first frame then follows the
  plate closely but not exactly. Limits (BytePlus): mp4/mov, 2-15 s each, at most 3 clips and 15 s in total, at
  least 407,696 px (use 1280x720), 24-60 fps, 200 MB. Jobs with a video input use a cheaper token rate, but BytePlus
  bills input plus output seconds; whether OpenRouter does is unconfirmed (about $0.56 vs $1.11 for a 6 s 720p clip
  on 2.0). No `seed` on 2.x. Say the previs supplies only camera, framing and blocking, and map each stand-in to a
  subject in the image, or its grey look can leak. Unconfirmed until a pilot: the face check in reference mode,
  input-second billing, first-frame fidelity. Sources: OpenRouter docs repo (`openapi/openapi.yaml`,
  video-generation guide), BytePlus ModelArk Seedance 2.0 docs and prompt guides.

## Muse through a reseller (BeatAPI)

`scripts/muse/muse.py video submit --via beat`: `api.beatapi.io/v1`, model `muse-video-2`, 720p, $0.01 a generated
second against $0.08 at Meta and OpenRouter; references uploaded first, up to 20, prompt up to 5,000 characters. On
"Frozen Love" (2026-12) the same prompts gave nearly the same shots, lip sync from the vocal stem worked, and reference
videos and audio were not billed in our tests. Know before you use it:

- As of 2026-12-22 the site did not explain the low price and we found no independent reviews. Keep the prepaid amount
  small and have a fallback (OpenRouter takes the same clip files).
- Pictures, voice and song go to one more company. **Ask the person first**, separately for each recognizable face;
  the tool refuses references without their words in `reseller_ok`. Files are sent under neutral names.
- It sometimes returns 30 fps clips, and an HTTP 520 on submit may still have been charged: note it, then send again.
- Key: `BEATAPI_API_KEY`, stored like the others.

## OpenRouter through another machine

When this machine's network blocks openrouter.ai (`sf doctor` shows `"openrouter": "blocked"`: a filter's HTML page
instead of the API's JSON), run the OpenRouter calls on another machine you own, over SSH. This does not route this
machine's traffic anywhere: the job runs there and only its result comes back.

`settings.local.json` at the skill root (machine-local, not shared):

```json
{"openrouter": {"via": "ssh", "host": "user@other-mac.local", "identity": "~/.ssh/id_other",
                "python": "/opt/homebrew/bin/python3.12"}}
```

- Each call sends `scripts/remote/or_runner.py` inside the SSH command line and runs it from memory
  (`python3 -c`): **nothing is written on the other machine.** The request, and the key when this machine holds it,
  travel on stdin; finished videos stream back on stdout into `clips/<id>/take-N.mp4`.
- Needs key-based SSH (`BatchMode`), and Python 3.9+ on the other machine (standard library only).
- The key can stay on this machine (Keychain; sent per call, never stored there) or live in the other machine's
  `~/.config/songfilm/keys.env`.
- Check: `sf doctor` shows `openrouter_relay: {"ok": true, "key": …}` and `openrouter_key`, read from `GET /key`
  through the relay: "ok" (with "$X left of its limit" when the key has a limit) or "management key: cannot run
  models", which also marks OpenRouter clips not ready. `sf clips models --refresh` lists the models. The relay's
  `credits` op reads `GET /credits`.

## Hosting a vocal window (HTTPS)

Lip sync needs the clean vocal window (`audio/windows/<clip>.wav`, 4–8 s of isolated voice) at an HTTPS URL. Options,
in order of least setup:

1. A storage bucket the person already has (S3, GCS, Cloudflare R2): upload, use a short-lived signed URL, delete
   after the take arrives.
2. Any HTTPS file host they control.
3. A tunnel (cloudflared, ngrok) on a machine that serves the file: new software, so ask first.

Uploading the person's voice to a third party is their call; ask once per film. With no hosting, there is no
on-camera lip sync: sung lines become cutaways, shadows, backs and type.

## DAW Pro (optional)

A local DAW with MCP tools (port 17600). Useful as a listening room (import the song, drop markers on the flagged
words, play each spot), for a tempo sanity check, and for making a song (see `song.md`). Its `clip_analyze_audio`
reports one tempo for the whole clip: an average. Use `sf listen beats` for the grid; a live band's tempo breathes.
Leave the person's session as you found it.

## Sources and open questions

Read on 2026-10-10: OpenAI's image API docs and model pages (gpt-image-2.5); Google's Gemini API Veo, pricing and
API-key pages (ai.google.dev/gemini-api/docs/veo, updated 2026-10-08) and the python-genai SDK's request mapper;
OpenRouter's docs repository (github.com/OpenRouterTeam/docs: the video-generation guide, `openapi/openapi.yaml`,
the video cookbooks) and its live `GET /api/v1/videos/models`; the Claudia films' measured notes for Seedance.

Not yet confirmed by a live run (the first pilot settles them; record what it shows here):

- Veo on the Gemini API: which image encoding the endpoint accepts, whether `durationSeconds` must be a number or a
  string, and whether `seed` and `negativePrompt` are honoured.
- Seedance on OpenRouter: accepted audio formats, length and count limits for audio references, and whether an image
  reference may be a `data:` URL for every provider behind the model (the docs say yes).
- Midjourney: whether downloaded PNGs carry the job id under a "Job ID:" line in their Description metadata.
