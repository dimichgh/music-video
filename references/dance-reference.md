# A real dance in a film

When the person brings a recording of a dance that fits a stretch of the song, Seedance 2.0 in reference mode can
restage those exact steps in the film's world. Life 01 ("Without Warning"): a Georgian folk dance in 1:59.5–2:29.5,
two 15 s halves, the woman's crimson dress leading.

**Rights.** The steps are someone's choreography. Trace them into faceless grey figures first, so no performer's face,
costume detail or likeness reaches the model. Credit the source video in every description that shows the dance
(`youtube/credit.py`), and tell the person a copyright claim on the choreography is still possible.

## Steps

1. **Frames.** `ffmpeg -i <recording> -vf "crop=…,fps=24" <project>/dance/src/f%04d.png`. Crop to the dancers.
2. **Masks, on this Mac.** `$S/bin/person_masks <project>/dance/src <project>/dance/masks`. Apple Vision's person mask
   (accurate) plus foreground-instance masks; nothing is uploaded. Built by setup.sh.
3. **Grey box.** `$PY $S/scripts/dance/greybox.py <project>/dance` writes `previs/fNNNN.png` (1280x720, both dancers
   one light grey on a plain dark set) and `previs-check.jpg` (source beside reference every 1.5 s). Look at the check:
   - both dancers whole, with no background dancer and no on-screen overlay;
   - dropouts are held from the nearest good frame.
4. **Reference videos.** Seedance takes up to 15 s. Cut the grey box into halves on downbeats and encode each at 24 fps
   into `previs/<shot>.mp4`.
5. **Clips.** Use `sf clips new --previs previs/<shot>.mp4 --start <still>` and pick the start still carefully:
   - The first half starts from a still whose dancers match: Life used the last frame of an earlier dancer clip.
   - The second half starts from the first half's last frame (`clips/<first>/last.png`), so the two halves join.
   - The lock refuses two clips with the same start image, so pick a different frame.

   `sf clips lock` hosts the reference on the secret gist (`sf host`). Ask the person before hosting, and remove it
   afterwards with `sf host rm`; the gist's history keeps it until the gist is deleted.

   Cost: Seedance 2.0 at 1080p with a reference video is $0.2284 per second, and the input seconds are billed too, so
   one 15 s half came to $6.86. Spend needs the person's yes (`sf spend approve --text`).
6. **Splice.** `$PY $S/scripts/album/clip_prep.py <project>`, then
   `$PY $S/scripts/dance/splice.py <project> --cuts T_IN,T_MID,T_OUT --clips <a>,<b> --out flow-v3.json`. Put the cuts
   on downbeats (analysis/beats.json). Each clip is aligned to the frame grid (`clip_t0`), because at real speed an
   offset grid blends every frame and ghosts the footwork. The camera holds (`--move hold`): two moves restart the zoom
   at the join.
   `recipes/dance.sh` does the whole cut:
   1. clip_prep and the splice;
   2. the render, only over the changed span, with every other frame copied from the base cut;
   3. encode and flash check;
   4. the dance Short.
7. **Measure before anyone sees it.** `$PY $S/scripts/dance/beat_check.py <project> --edit flow-v3.json --shots
   d01,d02` reports where the steps land after the beat in each 5 s window, and the zoom jump at every join. If a half
   lands late, drop frames early in it (`--skip <clip>:<frames>:<seconds>`) and measure again.
   Life 01's first cut went public before this check. It had a 3.7% zoom snap at the join and a second half 170 ms
   late. The fixed cut (`--move hold --skip c-dance-b:4:2.0`) measured 0.2% and 14–25 ms, and replaced it.
8. **The dance Short.** `shorts.render(..., track=follow.track)` makes the vertical crop follow the lead dancer by her
   costume colour. Life's dancer wore crimson, matched by `red_x`; write a matcher for another colour. Give the Short
   its own title.
