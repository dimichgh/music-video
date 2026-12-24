# music-video

A [Claude Code](https://claude.com/claude-code) skill for making music videos and visual albums and releasing them on
YouTube. The agent is the production and you are the director, deciding at six checkpoints. `SKILL.md` is the
entry point; `references/` holds the method and `scripts/` the toolkit (`sf`, the songfilm CLI, plus the
visual-album, dance, Muse and YouTube tools).

- **A film for one song:** lyric, story or performance, with measured listening, a storyboard and audit,
  stills from gpt-image or Midjourney, motion from Veo, Seedance or Meta Muse Video 2 with lip sync, and a
  spend gate.
- **A visual album:** one world per track, stills moved in code to the measured beat, Shorts and a full-album video.
- **Story films from generated shots** (`references/film-production.md`): 3D drafts, first and last frames, a continuity
  list, crowds, free repairs, one edit list for several versions, vertical Shorts.
- **Muse Video 2 recipes** (`references/muse.md`): lip-synced close-ups, flash-mob dances with energy, realistic
  story acting, casting faces that don't read as AI.

## Install

```bash
git clone https://github.com/dimichgh/music-video ~/.claude/skills/music-video
bash ~/.claude/skills/music-video/setup.sh     # needs uv, ffmpeg and the Xcode command-line tools
```

Keys (OpenAI, OpenRouter, Gemini, Meta) are read from the environment, the macOS Keychain (service `songfilm`) or
`~/.config/songfilm/keys.env`, never from this folder. Machine-specific settings, such as an SSH relay to OpenRouter,
go in `settings.local.json`, which is not committed (`references/providers.md`).

## Credits

Method adapted from the Claudia wiki and skill (claudia.gallery) by anabology: the six checkpoints, the board audit,
script-like clip prompts, the clean vocal window and measured lip sync. The visual-album and YouTube tools come from
the album "Life" by dimasmusic (2026-11). The Muse Video 2
recipes and the story-film method come from the film ["Frozen Love"](https://youtu.be/iw5h-2lTfHY) (2026-12).
