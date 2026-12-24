# Releasing on YouTube

Everything here runs with the skill's Python (`$S/.venv/bin/python`), which has the Google client. The channel is
the one whose OAuth token `kit.yt_token()` finds: `YT_TOKEN`, else album.json `youtube.token`, else
settings.local.json `youtube.token`. The first login for a new channel is interactive: `scripts/youtube/publish.py`
with `--client-secret <Google OAuth client JSON> --token <where to save>` opens the browser once.

**Rules.** Uploads go up private. Privacy changes, schedules and deletions happen only when the person asks; a
deletion can't be undone. Never print a token or a resumable session URI. Never turn off TLS certificate checks,
and never trust an intercepting certificate.

## The sidecar (publish.json)

`publish_prep.py` (films), `shorts.py` (Shorts) and `album.py publish` (the album) write it from album.json `text`:
title, description, tags, `categoryId` 10 (music), `privacyStatus` private, `containsSyntheticMedia` true (YouTube's
AI-content label: always on for generated pictures), `madeForKids` false (keeps comments on), `publishAt`, `thumbnail`,
`playlist`. A Short's description holds `{FULL_URL}` until its film is up; the upload step fills it with the film's
newest cut.

A second version of the same film gets its own title ("... (Plastic Version)"), says in one line what differs and
links the main version.

## Upload

```bash
MV_ALBUM=<album> zsh $S/scripts/recipes/upload.sh [slug ...]        # films, then each film's Short
$PY $S/scripts/youtube/yt_upload.py --token T validate --film F --meta M     # offline checks only
$PY $S/scripts/youtube/yt_upload.py --token T upload --film F --meta M       # upload + verify (title, privacy, duration)
```

- **Dropped or intercepted connections.** The network here has intercepted TLS for more than an hour at a time.
  `yt_upload.py` (publish.py with `yt_upload_patch.py`) retries chunks on the same resumable session, saves the session
  next to the film (`<film>.yt-session.json`, mode 600), and after 4 certificate failures in a row exits 75: the
  interception can stick to one process while a fresh one gets the real certificate. The recipe's loop starts a new
  process, which continues the saved session — no second video. A session older than 6 days, or a changed file, is
  refused loudly. `test_resume.py` checks all of this offline.
- **Never re-upload.** The URL is recorded the moment publish.py prints "uploaded:" (out/youtube/uploaded.txt; a
  Short's in out/shorts/uploaded.txt), verified or not.
- **Stubs.** A failed upload can leave a half-made video on the channel. List the channel after any failure and ask
  the person before deleting one.

## Release and schedule

```bash
$PY $S/scripts/youtube/release.py public <id ...>
$PY $S/scripts/youtube/release.py schedule <id>=2026-12-01T17:00:00Z ...     # private until then
$PY $S/scripts/youtube/release.py private <id ...>                           # retire a replaced cut (kept)
$PY $S/scripts/youtube/release.py show <id ...>
MV_ALBUM=<album> $PY $S/scripts/youtube/record_release.py      # read everything back: STATUS.md, RUNS.md, album/RELEASE.md
```

`videos.update` replaces the whole part it is given: a status update copies the current values back and re-sends
`containsSyntheticMedia`, which `videos.list` never returns, so it would otherwise be cleared. Reads right after a
write can lag by seconds: every tool reads back with retries.

`check_public.py <id or link ...>` asks YouTube without a login whether a stranger can open each video. Run it after
every release and compare with what the person meant to publish: privacy set by hand in Studio is easy to miss on one. The AI label can't be
read back through the API; after a change made in Studio, the person checks "Altered content" there.

Life's schedule: the album video and the nine films public on release day; one Short every 2 days at 9:00 AM Pacific
(17:00 UTC in winter; recompute across daylight saving).

## Replacing a cut

YouTube can't swap a video's file. A fixed or new cut is a new video:

1. Upload it: `NEW_CUT=1 CUT=v3 zsh upload.sh <slug>` records `uploaded-v3.txt`; the first upload's record stays.
2. Make it public when the person says so.
3. Repoint every description: `relink.py <video id> <old url> <new url>` for the album video and every Short of that
   film, then `find_links.py <old id>` must print nothing but "scanned N".
4. Ask what happens to the old one (Life: private, kept). "Related video" on a Short can only be set in Studio.

`kit.uploads(<project>)` lists a film's uploads newest first; the newest is the one everything links to.

## Descriptions after upload

- `album_link.py [--dry-run] <album url> <id ...>`: the album link in every film (after the opening paragraph, above
  "Show more") and every Short (under "Full video:"), in album.json's wording. Idempotent.
- `credit.py <anchor sentence> <paragraph> <id ...>`: a credit right after an anchor (Life: the dance's source video).
- `relink.py`: one URL for another.

Each copies every writable snippet field back (title, tags, category, languages), because an omitted field is
cleared, and checks privacy and schedule are unchanged.

## Comments

On by default when a video isn't made for kids. The upload token can't read them (that needs the `youtube.force-ssl`
scope): check a public video's watch page, and send the person to Studio → Settings → Community for moderation.
