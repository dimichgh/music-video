# The song (optional)

Method adapted from the Claudia wiki (claudia.gallery) by anabology.

Skip this page when the song exists: `sf init --song <file>` and go straight to listening. Read it when the film needs
a new song, made in Suno by the person or in DAW Pro by the agent.

## Three ways in

| Route | Who presses the button | Good for |
|---|---|---|
| **An existing recording** | nobody | most films: the master is locked from the start |
| **Suno** | the person (no API; its terms forbid bots) | full-length songs with a strong vocal |
| **DAW Pro** | the agent, through DAW Pro's MCP tools (local generation; check `ai_provider_status`) | sketches, short songs, instrumentals, stems to arrange |

With Suno, the agent writes the pack (style, exclude, lyrics) and the person creates, listens and downloads the WAV
they pick. Downloading on a paid plan is the licensing step; read the current terms before monetising. Keep the pasted
pack: `sf init --suno pack.md` splits it into `lyrics/style.txt` and `lyrics/lyrics.txt`.

## Lyrics that land

- The topic is obvious in the first two lines.
- Every reference lands in one listen; trivia goes into the graphics, not the lyric.
- Subtracting beats adding. Never touch a line the director locked.
- A sequel never reuses the last song's device.
- Spell names, numbers and acronyms as sung in the song field ("A G I"); the screen keeps the real spelling
  (`lyrics/display.txt`).

## Lines that flow (Suno)

Suno gives a spoken line a two-bar slot. Write natural sentences of 10–13 syllables with the important words where
speech stresses them, rhyme couplets on the last word, and keep 5–8-syllable fragments for deliberate punches only.
Plan two bars per spoken line: one Claudia song came out at 5:06 against a 2:19 plan. Keep the lyrics field around
1,800–2,400 characters for about 2:20; past roughly 3,000 Suno rushes or truncates silently. Perfect stress placement
is not the goal: "let there be a creative groove" (the Claudia director).

## Style fields

Genre and tempo first, then the instruments, then the voice (delivery, closeness, intelligibility), then the arc
(builds, key change, the last chorus), then the mix. Exclude what the genre tempts Suno into. Put a hook that lands in
a stop off the beat, and write the syncopation into the sheet. If the film has a sound palette, put the song in its key.

## The take

Takes differ in structure, not only in timing: pick by ear (checkpoint 2), lock the WAV, then listen. Never edit the
master to fix a lyric time; fix the times (`analysis/words.json`) or the sheet.

Deeper: https://claudia.gallery/wiki/song/
