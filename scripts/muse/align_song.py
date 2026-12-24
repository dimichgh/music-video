#!/usr/bin/env python3
"""Letter-level times for every sung word: wav2vec2 CTC forced alignment on the vocal stem.

    align_song.py                 film/analysis/words.json + film/audio/stems/vocals.wav -> film/analysis/words-aligned.json
    align_song.py --worst 30      also print the 30 words that moved most

Transcription times (sf listen words) can be 0.4-1.5 s off on single words. Lip-sync prompts need these instead.
English only: the model knows A-Z, and words without such letters are skipped.
Check by ear: conf below about 0.3, ad-libs ("ooh"), long held words and the last word of a section.
"""
import argparse, json, re, subprocess
from pathlib import Path
import numpy as np, torch, torchaudio
from torchaudio.functional import forced_align, merge_tokens

FILM = Path(__file__).resolve().parents[1] / "film"
SR, WIN, CTX, HZ = 16000, 20, 2, 50   # 20 s windows with 2 s of context each side; the model gives 50 steps a second

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--vocals", default=str(FILM / "audio/stems/vocals.wav"))
ap.add_argument("--words", default=str(FILM / "analysis/words.json"))
ap.add_argument("--out", default=str(FILM / "analysis/words-aligned.json"))
ap.add_argument("--worst", type=int, default=12)
a = ap.parse_args()

torch.set_num_threads(4)
bundle = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
model, idx = bundle.get_model().eval(), {c: i for i, c in enumerate(bundle.get_labels())}
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", a.vocals, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                     capture_output=True, check=True).stdout
x = np.frombuffer(raw, np.float32).copy()
n, em = len(x) / SR, []
with torch.inference_mode():
    for s in np.arange(0, n, WIN):
        lo, hi = max(0, s - CTX), min(n, s + WIN + CTX)
        seg = x[int(lo * SR):int(hi * SR)]
        if len(seg) < 800:
            break
        e = torch.log_softmax(model(torch.tensor(seg / (np.abs(seg).max() + 1e-6))[None])[0], -1)[0]
        i0 = round((s - lo) * HZ)
        em.append(e[i0:i0 + round((min(n, s + WIN) - s) * HZ)])
em = torch.cat(em)

src = json.loads(Path(a.words).read_text())["words"]
clean = lambda w: re.sub(r"[^A-Z']", "", w.upper().replace("\u2019", "'"))
words = [(w, clean(w["w"])) for w in sorted(src, key=lambda w: (w["line"], w["i"])) if clean(w["w"])]
text = "|".join(p for _, p in words)
al, sc = forced_align(em[None], torch.tensor([[idx[c] for c in text]]), blank=0)
spans, i, out = merge_tokens(al[0], sc[0].exp()), 0, []
for w, p in words:
    g = spans[i:i + len(p)]
    i += len(p) + 1
    out.append({"i": w["i"], "w": w["w"], "line": w["line"], "t0": round(g[0].start / HZ, 2), "t1": round(g[-1].end / HZ, 2),
                "conf": round(float(np.mean([q.score for q in g])), 2), "old_t0": w.get("t0")})
Path(a.out).write_text(json.dumps({"aligner": "wav2vec2 ctc, whole song", "words": out}, indent=1, ensure_ascii=False))
moved = sorted((o for o in out if o["old_t0"] is not None and abs(o["t0"] - o["old_t0"]) > .35), key=lambda o: -abs(o["t0"] - o["old_t0"]))
print(json.dumps({"ok": True, "out": a.out, "words": len(out), "moved_over_0.35s": len(moved), "low_conf": sum(o["conf"] < .3 for o in out),
                  "worst": [[o["w"], o["old_t0"], o["t0"], o["conf"]] for o in moved[:a.worst]]}, ensure_ascii=False))
