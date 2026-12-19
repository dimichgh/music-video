"""listen: stems, timed words + ear-check flags, the beat map, sections, hits, the report.

    sf.py listen all     --project P [--force]
    sf.py listen stems   --project P            htdemucs 4 stems -> audio/stems/
    sf.py listen words   --project P            Whisper (MLX) on the vocal stem, aligned to YOUR sheet
    sf.py listen beats   --project P            variable beat map + downbeats -> analysis/beats.json
    sf.py listen hits    --project P            sections, hits, envelopes -> analysis/{beats,hits}.json
    sf.py listen report  --project P            analysis/report.md + ear-check previews

Constants come from references/toolkit.md (measured on three films). The rule of the stage:
if the take sings something else, fix the sheet; if it sings the sheet, fix the times. Never
edit the audio.
"""
from __future__ import annotations

import difflib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from common import Project, Timer, emit, fail, log, norm_token, read_json, write_json
from lyrics import load_sheet

STEMS = ("vocals", "drums", "bass", "other")
WHISPER = "mlx-community/whisper-large-v3-turbo-asr-fp16"
NUM = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven",
       "8": "eight", "9": "nine", "10": "ten", "11": "eleven", "12": "twelve", "20": "twenty", "100": "hundred"}


# ============================================================================ stems

def stems(p: Project, force: bool) -> dict:
    out = p.path("audio", "stems")
    if all((out / f"{s}.wav").exists() for s in STEMS) and not force:
        return {"stems": "cached"}
    t = Timer()
    with tempfile.TemporaryDirectory(dir=p.path("audio")) as tmp:
        dev = "mps" if sys.platform == "darwin" else ("cuda" if shutil.which("nvidia-smi") else "cpu")
        env = dict(os.environ, PYTORCH_ENABLE_MPS_FALLBACK="1")
        worker = Path(__file__).with_name("separate_worker.py")
        log("stems: htdemucs on", dev)
        r = subprocess.run([sys.executable, str(worker), str(p.song), tmp, dev], capture_output=True, text=True, env=env)
        if r.returncode != 0:
            fail("demucs failed", stderr_tail=r.stderr[-1500:])
        for s in STEMS:
            shutil.move(str(Path(tmp, f"{s}.wav")), out / f"{s}.wav")
    return {"stems": [f"audio/stems/{s}.wav" for s in STEMS], "seconds": t(), "device": dev}


# ============================================================================ transcription

def transcribe(p: Project, force: bool, bias: bool = False) -> dict:
    dst = p.path("analysis", "transcript.json")
    if dst.exists() and not force:
        return {"transcript": "cached"}
    t = Timer()
    os.environ.setdefault("HF_HUB_OFFLINE", "1" if _hf_cached(WHISPER) else "0")
    from mlx_audio.stt.utils import load_model
    model = load_model(WHISPER)
    prompt = None
    if bias and p.path("lyrics", "lyrics.txt").exists():
        sheet = load_sheet(p.path("lyrics", "lyrics.txt"))
        prompt = " ".join(l["text"] for l in sheet["lines"][:12])[:600]
    lang = p.get("audio.language") or "en"   # Whisper language code from project.json (uk, ru, ...)
    res = model.generate(str(p.path("audio", "stems", "vocals.wav")), language=lang, word_timestamps=True,
                         condition_on_previous_text=False, initial_prompt=prompt, temperature=(0.0, 0.2, 0.4),
                         no_speech_threshold=0.6, hallucination_silence_threshold=2.0, verbose=False)
    words = []
    for seg in res.segments or []:
        seg = dict(seg)
        for w in seg.get("words") or []:
            w = dict(w)
            text = str(w.get("word", "")).strip()
            if text:
                words.append({"w": text, "t0": round(float(w["start"]), 3), "t1": round(float(w["end"]), 3),
                              "p": round(float(w.get("probability", 0.0)), 3)})
    write_json(dst, {"model": WHISPER, "source": "audio/stems/vocals.wav", "biased": bias, "words": words})
    return {"transcript": "analysis/transcript.json", "heard_words": len(words), "seconds": t()}


def _hf_cached(repo: str) -> bool:
    return (Path("~/.cache/huggingface/hub").expanduser() / f"models--{repo.replace('/', '--')}").exists()


# ============================================================================ alignment

def _expand(tok: str) -> list[str]:
    n = norm_token(tok)
    if n in NUM:
        return [NUM[n]]
    return [n] if n else []


def _sim(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def align_words(sheet_norms: list[str], heard: list[dict], name_map: dict) -> list[tuple]:
    """Global alignment of the sheet's words to the heard words (Needleman-Wunsch).
    Moves: 1:1, one sheet word = 2 heard words joined, 2-4 sheet words = 1 heard word ("AGI" =
    "a g i"). Returns [(sheet_idx_list, heard_idx_list, sim)] for matched groups."""
    S, H = sheet_norms, [h["n"] for h in heard]
    for heard_form, sheet_words in (name_map or {}).items():   # project table: heard -> sheet words
        H = [" ".join(norm_token(x) for x in sheet_words) if h == norm_token(heard_form) else h for h in H]
    n, m = len(S), len(H)
    GAP_S, GAP_H = -1.0, -0.7
    NEG = -1e9
    score = np.full((n + 1, m + 1), NEG)
    back = np.zeros((n + 1, m + 1, 3), dtype=np.int32)    # di, dj, kind
    score[0, :] = np.arange(m + 1) * GAP_H
    score[:, 0] = np.arange(n + 1) * GAP_S
    cache: dict = {}

    def gain(a: str, b: str) -> float:
        k = (a, b)
        if k not in cache:
            s = _sim(a, b.replace(" ", ""))
            cache[k] = (3.0 * s if s >= 0.85 else (1.5 * s - 0.4 if s >= 0.6 else NEG), s)
        return cache[k][0]

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            best, arg = score[i - 1, j] + GAP_S, (1, 0, 0)
            v = score[i, j - 1] + GAP_H
            if v > best:
                best, arg = v, (0, 1, 0)
            v = score[i - 1, j - 1] + gain(S[i - 1], H[j - 1])
            if v > best:
                best, arg = v, (1, 1, 1)
            if j >= 2:
                v = score[i - 1, j - 2] + gain(S[i - 1], H[j - 2] + H[j - 1]) + 0.2
                if v > best:
                    best, arg = v, (1, 2, 1)
            for k in (2, 3, 4):
                if i >= k:
                    v = score[i - k, j - 1] + gain("".join(S[i - k:i]), H[j - 1]) + 0.2 * (k - 1)
                    if v > best:
                        best, arg = v, (k, 1, 1)
            score[i, j] = best
            back[i, j] = arg
    out, i, j = [], n, m
    while i > 0 or j > 0:
        if i == 0:
            j -= 1
            continue
        if j == 0:
            i -= 1
            continue
        di, dj, kind = back[i, j]
        if kind:
            si, hj = list(range(i - di, i)), list(range(j - dj, j))
            joined_s, joined_h = "".join(S[x] for x in si), "".join(H[x].replace(" ", "") for x in hj)
            out.append((si, hj, round(_sim(joined_s, joined_h), 3)))
        i, j = i - di, j - dj
    return out[::-1]


def vocal_energy(path: Path, hop_s: float = 0.01) -> tuple[np.ndarray, float]:
    import soundfile as sf
    y, sr = sf.read(str(path), always_2d=True)
    y = y.mean(axis=1)
    hop = int(sr * hop_s)
    n = len(y) // hop
    frames = y[: n * hop].reshape(n, hop)
    return np.sqrt((frames ** 2).mean(axis=1) + 1e-12), hop_s


def words(p: Project, force: bool) -> dict:
    dst = p.path("analysis", "words.json")
    manual = {}
    old = read_json(dst)
    if old:   # manual fixes carry a note and survive re-runs
        manual = {w["i"]: w for w in old["words"] if w.get("src") == "manual"}
    if dst.exists() and not force and not manual:
        return {"words": "cached"}
    if not p.path("lyrics", "lyrics.txt").exists():
        fail("no lyric sheet (lyrics/lyrics.txt)", hint="the transcript is in analysis/transcript.json: draft the sheet "
             "from it as sung, one line per sung line with [Section] tags, then run `listen words --force`")
    sheet = load_sheet(p.path("lyrics", "lyrics.txt"))
    tr = p.load("analysis/transcript.json")
    heard = []
    for k, w in enumerate(tr["words"]):
        for piece in _expand(w["w"]) or []:
            heard.append({"n": piece, "w": w["w"], "t0": w["t0"], "t1": w["t1"], "p": w["p"], "k": k})
    flat = []   # every sheet word
    for l in sheet["lines"]:
        for wi, (disp, nrm) in enumerate(zip(l["words"], l["norms"])):
            flat.append({"i": len(flat), "w": disp, "n": NUM.get(nrm, nrm), "line": l["line"], "wi": wi})
    groups = align_words([f["n"] for f in flat], heard, p.get("audio.name_map", {}))
    energy, hop_s = vocal_energy(p.path("audio", "stems", "vocals.wav"))

    placed: dict[int, dict] = {}
    used_heard = set()
    changed = []
    for si, hj, sim in groups:
        t0, t1 = heard[hj[0]]["t0"], heard[hj[-1]]["t1"]
        prob = float(np.mean([heard[h]["p"] for h in hj]))
        used_heard.update(heard[h]["k"] for h in hj)
        if sim < 0.85:
            changed.append({"sheet": " ".join(flat[s]["w"] for s in si),
                            "heard": " ".join(dict.fromkeys(heard[h]["w"] for h in hj)), "t": t0, "sim": sim})
        span = (t1 - t0) / len(si)
        for k, s in enumerate(si):
            placed[s] = {"t0": t0 + k * span, "t1": t0 + (k + 1) * span, "conf": round(prob * min(1.0, sim + 0.1), 3),
                         "src": "whisper"}
    # Whisper starts words early: for words over 0.45 s, move the start to the first 10 ms frame
    # where vocal energy passes 0.3 x the word's peak.
    for s, w in placed.items():
        if w["t1"] - w["t0"] > 0.45:
            a, b = int(w["t0"] / hop_s), int(w["t1"] / hop_s)
            seg = energy[a:b]
            if len(seg):
                k = int(np.argmax(seg >= 0.3 * seg.max()))
                w["t0"] = min(w["t0"] + k * hop_s, w["t1"] - 0.08)

    # lines: sung or not
    lines_out = []
    by_line: dict[int, list[int]] = {}
    for f in flat:
        by_line.setdefault(f["line"], []).append(f["i"])
    for l in sheet["lines"]:
        ids = by_line.get(l["line"], [])
        got = [i for i in ids if i in placed]
        sung = bool(ids) and (len(got) >= 2 or len(got) == len(ids)) and len(got) / len(ids) >= 0.3
        if not sung:
            for i in got:
                placed.pop(i, None)
        else:   # interpolate words between two placed words of the line
            for k, i in enumerate(ids):
                if i in placed:
                    continue
                prev = next((ids[x] for x in range(k - 1, -1, -1) if ids[x] in placed), None)
                nxt_k = next((x for x in range(k + 1, len(ids)) if ids[x] in placed), None)
                if prev is None or nxt_k is None:
                    continue
                gap_ids = [x for x in ids[ids.index(prev) + 1: nxt_k]]
                a, b = placed[prev]["t1"], placed[ids[nxt_k]]["t0"]
                step = max(0.0, b - a) / len(gap_ids)
                for q, gi in enumerate(gap_ids):
                    placed[gi] = {"t0": a + q * step, "t1": a + (q + 1) * step, "conf": 0.0, "src": "interp"}
        lines_out.append({"line": l["line"], "text": l["text"], "section": l["section"], "delivery": l["delivery"],
                          "sung": sung, "n_words": len(ids), "placed": sum(1 for i in ids if i in placed)})
    for i, w in manual.items():
        placed[i] = {k: w[k] for k in ("t0", "t1", "conf", "src", "note") if k in w}

    out_words = []
    for f in flat:
        w = placed.get(f["i"])
        out_words.append({"i": f["i"], "w": f["w"], "line": f["line"], "wi": f["wi"],
                          "t0": round(w["t0"], 3) if w else None, "t1": round(w["t1"], 3) if w else None,
                          "conf": w["conf"] if w else None, "src": w["src"] if w else None,
                          **({"note": w["note"]} if w and w.get("note") else {})})
    for lo in lines_out:
        ws = [w for w in out_words if w["line"] == lo["line"] and w["t0"] is not None]
        lo["t0"] = ws[0]["t0"] if ws else None
        lo["t1"] = ws[-1]["t1"] if ws else None
    timed = sorted((w for w in out_words if w["t0"] is not None), key=lambda w: w["t0"])
    gaps = [{"t0": a["t1"], "t1": b["t0"], "after_word": a["i"]} for a, b in zip(timed, timed[1:])
            if b["t0"] - a["t1"] >= 2.0]
    extra = []
    run: list = []
    for k, w in enumerate(tr["words"]):
        if k not in used_heard:
            run.append(w)
        elif run:
            extra.append(run)
            run = []
    if run:
        extra.append(run)
    extra = [{"t0": r[0]["t0"], "t1": r[-1]["t1"], "heard": " ".join(x["w"] for x in r)} for r in extra
             if len(r) >= 2 or r[0]["p"] > 0.5]
    flags = ear_flags(out_words, lines_out)
    write_json(dst, {"aligner": "whisper+sheet", "words": out_words, "lines": lines_out, "gaps": gaps,
                     "flags": flags, "take_vs_sheet": {"changed": changed, "extra_heard": extra,
                                                       "unsung_lines": [l["line"] for l in lines_out if not l["sung"]]}})
    sung_words = [w for w in out_words if lines_out[w["line"]]["sung"]]
    return {"words": len(out_words), "placed": sum(1 for w in out_words if w["t0"] is not None),
            "sung_lines": sum(l["sung"] for l in lines_out), "lines": len(lines_out),
            "unsung_lines": [l["line"] for l in lines_out if not l["sung"]],
            "coverage": round(sum(1 for w in sung_words if w["src"] == "whisper") / max(1, len(sung_words)), 3),
            "flags": {k: sum(1 for f in flags if f["flag"] == k) for k in sorted({f["flag"] for f in flags})}}


def ear_flags(ws: list[dict], lines: list[dict]) -> list[dict]:
    """Most urgent first: letters, missing, order, gap, verylow, length, lowconf (toolkit #5)."""
    flags = []
    for l in lines:
        if l["n_words"] == 0:
            flags.append({"flag": "letters", "line": l["line"], "why": "a sheet line with no letters"})
        elif not l["sung"]:
            flags.append({"flag": "unsung", "line": l["line"], "why": "the take may not sing this line"})
    prev = None
    for w in ws:
        if not lines[w["line"]]["sung"]:
            continue
        if w["t0"] is None:
            flags.append({"flag": "missing", "line": w["line"], "i": w["i"], "w": w["w"]})
            continue
        if prev and w["t0"] < prev["t0"] - 0.05:
            flags.append({"flag": "order", "line": w["line"], "i": w["i"], "w": w["w"], "t": w["t0"]})
        if prev and prev["line"] == w["line"] and w["t0"] - prev["t1"] > 1.0:
            flags.append({"flag": "gap", "line": w["line"], "i": w["i"], "w": w["w"], "t": w["t0"],
                          "why": f"{w['t0'] - prev['t1']:.2f}s after '{prev['w']}' (a delay throw, an echo, or the wrong repeat?)"})
        if w["conf"] is not None and w["src"] == "whisper" and w["conf"] < 0.1:
            flags.append({"flag": "verylow", "line": w["line"], "i": w["i"], "w": w["w"], "t": w["t0"]})
        if w["t1"] - w["t0"] > 1.2:
            flags.append({"flag": "length", "line": w["line"], "i": w["i"], "w": w["w"], "t": w["t0"],
                          "why": f"{w['t1'] - w['t0']:.2f}s"})
        if w["src"] == "interp" or (w["conf"] is not None and w["conf"] < 0.5):
            flags.append({"flag": "lowconf", "line": w["line"], "i": w["i"], "w": w["w"], "t": w["t0"],
                          "why": w["src"]})
        prev = w
    order = ["letters", "missing", "unsung", "order", "gap", "verylow", "length", "lowconf"]
    return sorted(flags, key=lambda f: (order.index(f["flag"]), f.get("t") or 0))


# ============================================================================ beat map

def _load(path: Path, sr: int = 22050) -> np.ndarray:
    import librosa
    y, _ = librosa.load(str(path), sr=sr, mono=True)
    return y


def _band_env(y: np.ndarray, sr: int, hop: int, lo: float, hi: float) -> np.ndarray:
    import librosa
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    f = librosa.fft_frequencies(sr=sr, n_fft=2048)
    band = S[(f >= lo) & (f < hi)]
    logS = np.log1p(100 * band)
    flux = np.maximum(0, np.diff(logS, axis=1, prepend=logS[:, :1])).sum(axis=0)
    return flux / (np.percentile(flux, 99) + 1e-9)


def beats(p: Project, force: bool) -> dict:
    """The beat map. Never one BPM: takes breathe with the arrangement (on a brush-drum Suno song
    the choruses ran ~1.5% fast and the bridge ~2% slow). Local tempo from 16 s windows every 2 s,
    a smoothed tempo curve, then dynamic-programming beat tracking on that curve (tight, so beats
    stay regular). Stepping beat by beat from local tempos and snapping to drum onsets wandered
    150 ms on that song: brushes give too few onsets to snap to."""
    dst = p.path("analysis", "beats.json")
    if dst.exists() and not force:
        return {"beats": "cached"}
    import librosa
    from scipy.ndimage import gaussian_filter1d, median_filter
    t = Timer()
    sr, hop = 22050, 88                      # ~4 ms frames
    fr = sr / hop
    drums = _load(p.path("audio", "stems", "drums.wav"), sr)
    mix_y = _load(p.song, sr)
    dur = len(mix_y) / sr

    def onset_env(y):
        e = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
        return e / (np.percentile(e, 99) + 1e-9)

    env_mix, env_drums = onset_env(mix_y), onset_env(drums)
    env_low = _band_env(drums, sr, hop, 30, 150)
    n = min(len(env_mix), len(env_drums), len(env_low))
    fit_env = gaussian_filter1d(env_mix[:n] + 0.5 * env_drums[:n], 1.0)   # what is heard, plus the kit

    hint = p.data.get("bpm_hint")
    rng = p.get("audio.tempo_range")
    g = float(librosa.feature.tempo(onset_envelope=fit_env, sr=sr, hop_length=hop, start_bpm=hint or 120)[0])
    if hint:   # fold half/double-time readings toward the prompt's hint
        for mult in (2.0, 0.5, 1.5, 2 / 3):
            if abs(g * mult - hint) / hint < abs(g - hint) / hint and abs(g * mult - hint) / hint < 0.12:
                g *= mult
    lo, hi = (rng if rng else (g * 0.92, g * 1.08))
    bpms = np.arange(lo, hi + 1e-9, 0.05)
    W, step = int(16 * fr), int(2 * fr)
    wins = []
    for s0 in range(0, max(1, n - W // 2), step):
        seg = fit_env[s0: s0 + W]
        if len(seg) < W // 2 or seg.mean() < 1e-4:
            continue
        best = (-1.0, 0.0, 0)
        for bpm in bpms:
            P = 60.0 / bpm * fr
            K = int((len(seg) - 1 - P) // P) + 1
            if K < 4:
                continue
            idx = (np.arange(int(P))[:, None] + np.arange(K)[None, :] * P).astype(int)
            sc = seg[idx].mean(axis=1)
            j = int(np.argmax(sc))
            if sc[j] > best[0]:
                best = (float(sc[j]), float(bpm), j)
        wins.append({"t": (s0 + len(seg) / 2) / fr, "score": best[0] / (seg.mean() + 1e-9), "bpm": best[1],
                     "edge": best[1] in (bpms[0], bpms[-1])})
    if not wins:
        fail("no rhythmic onsets to track", hint="set audio.tempo_range, or check the song has a pulse")
    tc = np.array([w["t"] for w in wins])
    tb = median_filter(np.array([w["bpm"] for w in wins]), size=5, mode="nearest")
    curve = np.interp(np.arange(n) / fr, tc, tb)
    _, bf = librosa.beat.beat_track(onset_envelope=fit_env, sr=sr, hop_length=hop, bpm=curve, tightness=1600,
                                    trim=False, units="frames")
    grid = list(bf / fr)
    if not grid:
        fail("beat tracking found no beats")
    while grid[0] - 60.0 / np.interp(grid[0], tc, tb) > 0:          # extend to the very start and end
        grid.insert(0, grid[0] - 60.0 / np.interp(grid[0], tc, tb))
    while grid[-1] + 60.0 / np.interp(grid[-1], tc, tb) < dur:
        grid.append(grid[-1] + 60.0 / np.interp(grid[-1], tc, tb))
    grid = np.array(grid)
    gi = np.clip((grid * fr).astype(int), 0, n - 1)
    shift = 0.0
    fit = {"method": "dp-on-tempo-curve", "tightness": 1600,
           "score_mix": round(float(env_mix[gi].mean()), 4),
           "score_steady_best": round(float(max(env_mix[np.clip(((np.arange(o, dur, 60 / g)) * fr).astype(int), 0, n - 1)].mean()
                                                for o in np.arange(0, 60 / g, 0.004))), 4)}
    tb_raw = np.array([w["bpm"] for w in wins])

    # downbeat phase: kick vote vs chord vote per 32-beat block (toolkit #6)
    kick_at = np.array([env_low[max(0, int((b - 0.03) * fr)): int((b + 0.03) * fr) + 1].max(initial=0) for b in grid])
    harm = _load(p.path("audio", "stems", "other.wav"), sr) + _load(p.path("audio", "stems", "bass.wav"), sr)
    chroma = librosa.feature.chroma_cqt(y=harm, sr=sr, hop_length=512)
    cf = np.clip(librosa.time_to_frames(grid, sr=sr, hop_length=512), 0, chroma.shape[1] - 1)
    # column j = the beat interval [beat j, beat j+1): explicit boundaries, no implicit padding
    sync = librosa.util.sync(chroma, np.concatenate([cf, [chroma.shape[1]]]), aggregate=np.median, pad=False)
    sync = sync / (np.linalg.norm(sync, axis=0, keepdims=True) + 1e-9)
    change = np.zeros(len(grid))
    for b in range(1, min(len(grid), sync.shape[1])):
        change[b] = 1 - float(sync[:, b] @ sync[:, b - 1])      # harmony change entering beat b
    blocks = []
    for b0 in range(0, len(grid) - 16, 32):
        sl = slice(b0, b0 + 32)
        ks = [kick_at[sl][(np.arange(len(kick_at[sl])) + b0) % 4 == ph].sum() for ph in range(4)]
        cs = [change[sl][(np.arange(len(change[sl])) + b0) % 4 == ph].sum() for ph in range(4)]
        blocks.append((int(np.argmax(ks)), int(np.argmax(cs)), cs))
    if not blocks:
        phase, method = 0, "default"
    else:
        cvotes = np.bincount([c for _, c, _ in blocks], minlength=4)
        kvotes = np.bincount([k for k, _, _ in blocks], minlength=4)
        cph = int(np.argmax(cvotes))
        tot = np.sum([cs for _, _, cs in blocks], axis=0)
        others = np.mean([tot[i] for i in range(4) if i != cph]) + 1e-9
        if cvotes[cph] >= 0.5 * len(blocks) and tot[cph] >= 1.5 * others:
            phase, method = cph, "harmony"
        else:
            phase, method = int(np.argmax(kvotes)), "kick"
        votes = {"kick": kvotes.tolist(), "chord": cvotes.tolist(), "chord_ratio": round(float(tot[cph] / others), 2)}
    if p.get("audio.downbeat_phase") is not None:
        phase, method = int(p.get("audio.downbeat_phase")), "manual"
    down = grid[phase::4]
    periods = np.diff(grid)
    data = {"duration": round(dur, 3), "beats": [round(float(b), 4) for b in grid],
            "downbeats": [round(float(d), 4) for d in down],
            "tempo": [{"t": round(float(a), 2), "bpm": round(float(b), 2)} for a, b in zip(tc, tb)],
            "tempo_summary": {"median": round(float(60 / np.median(periods)), 2),
                              "first_min": round(float(60 / np.median(periods[:32])), 2),
                              "last_min": round(float(60 / np.median(periods[-32:])), 2),
                              "range": [round(float(tb.min()), 2), round(float(tb.max()), 2)],
                              "hint": hint, "search": [round(lo, 2), round(hi, 2)],
                              "edge_windows": round(sum(w["edge"] for w in wins) / len(wins), 2),
                              "mix_phase_shift_ms": round(shift * 1000, 1)},
            "fit": fit, "downbeat_phase": phase, "downbeat_method": method,
            "downbeat_votes": votes if blocks else None, "sections": []}
    write_json(dst, data)
    return {"beats": len(grid), "downbeats": len(down), "tempo": data["tempo_summary"], "downbeat_method": method,
            "seconds": t()}


# ============================================================================ sections + hits

def hits(p: Project, force: bool) -> dict:
    dst = p.path("analysis", "hits.json")
    bm = p.load("analysis/beats.json")
    if dst.exists() and bm.get("sections") and not force:
        return {"hits": "cached"}
    import librosa
    from scipy.ndimage import uniform_filter1d
    t = Timer()
    sr, hop = 22050, 220   # 10 ms
    fr = sr / hop
    y = {s: _load(p.path("audio", "stems", f"{s}.wav"), sr) for s in STEMS}
    mix = sum(y.values())
    beats_, downs = np.array(bm["beats"]), np.array(bm["downbeats"])

    def onsets(sig, lo, hi):
        e = _band_env(sig, sr, hop, lo, hi)
        pk = librosa.util.peak_pick(e, pre_max=3, post_max=3, pre_avg=8, post_avg=8, delta=0.08, wait=6)
        return pk / fr

    kick = onsets(y["drums"], 30, 150)
    # how consistent is the kick? share of kicks on the busiest eighth-note slot of the bar
    slots = np.zeros(8)
    for x in kick:
        k = np.searchsorted(downs, x) - 1
        if 0 <= k < len(downs) - 1:
            pos = (x - downs[k]) / (downs[k + 1] - downs[k]) * 8
            if abs(pos - round(pos)) < 0.15:
                slots[int(round(pos)) % 8] += 1
    kick_focus = float(slots.max() / max(1, slots.sum()))
    near_kick = lambda arr: arr[[np.min(np.abs(kick - x)) > 0.045 if len(kick) else True for x in arr]]
    snare = near_kick(onsets(y["drums"], 150, 5000))
    hat = near_kick(onsets(y["drums"], 6000, 16000))

    def envelope(sig):
        r = librosa.feature.rms(y=sig, frame_length=1024, hop_length=hop)[0]
        return r / (np.percentile(r, 99) + 1e-9)

    env = {k: envelope(v) for k, v in (("mix", mix), ("drums", y["drums"]), ("bass", y["bass"]),
                                       ("vocals", y["vocals"]), ("other", y["other"]))}
    n = min(len(e) for e in env.values())

    def jump(e, i):
        a, b = e[max(0, i - int(1.5 * fr)): i], e[i: i + int(0.6 * fr)]
        return max(0.0, float(b.mean() - a.mean())) if len(a) and len(b) else 0.0

    cand = []
    for b in beats_:
        i = int(b * fr)
        if i >= n:
            break
        sc = max(jump(env["mix"], i), 0.9 * jump(env["drums"], i), 0.7 * jump(env["bass"], i))
        if sc >= 0.22:
            k = int(np.argmin(np.abs(downs - b)))
            tt = float(downs[k]) if abs(downs[k] - b) <= 0.65 else float(b)
            cand.append((tt, sc))
    impacts = []
    for tt, sc in sorted(cand, key=lambda c: -c[1]):
        if all(abs(tt - x["t"]) > 2.0 for x in impacts):
            impacts.append({"t": round(tt, 3), "score": round(sc, 3)})
    for tt, sc in p.get("audio.hits.add", []):
        impacts.append({"t": float(tt), "score": float(sc), "manual": True})
    drop = set(round(float(x), 2) for x in p.get("audio.hits.drop", []))
    impacts = sorted((h for h in impacts if round(h["t"], 2) not in drop), key=lambda h: h["t"])

    rise_sig = uniform_filter1d(env["other"][:n] + env["bass"][:n], int(0.4 * fr))
    slope = np.gradient(rise_sig)
    risers, i = [], 0
    while i < n:
        if slope[i] > 0:
            j = i
            while j < n and slope[j] > -1e-4:
                j += 1
            if (j - i) / fr >= 1.0 and rise_sig[j - 1] - rise_sig[i] > 0.15:
                land = next((h["t"] for h in impacts if abs(h["t"] - j / fr) <= 0.4), None)
                if land is not None:
                    risers.append({"t0": round(i / fr, 3), "t1": round(j / fr, 3), "land": land})
            i = j + 1
        else:
            i += 1
    fills = []
    for h in impacts:
        k = np.searchsorted(beats_, h["t"])
        if k >= 1:
            fills.append({"t0": round(float(beats_[k - 1]), 3), "t1": round(h["t"], 3)})

    wj = p.load("analysis/words.json", required=False)
    vocal_entries = []
    if wj:
        timed = sorted((w for w in wj["words"] if w["t0"] is not None), key=lambda w: w["t0"])
        vocal_entries = [timed[0]["t0"]] if timed else []
        vocal_entries += [g["t1"] for g in wj["gaps"]]

    def at24(e):
        x = np.arange(0, n / fr, 1 / 24)
        return [round(float(v), 3) for v in np.interp(x, np.arange(n) / fr, np.clip(e[:n], 0, 1))]

    data = {"kick_focus": round(kick_focus, 3),
            "kick_reliable": kick_focus >= 0.25,   # flat across the bar = bass bleed or brushes, not a kick
            "kick": [round(float(x), 3) for x in kick], "snare": [round(float(x), 3) for x in snare],
            "hat": [round(float(x), 3) for x in hat], "hits": impacts, "risers": risers, "fills": fills,
            "vocal_entries": [round(float(x), 3) for x in vocal_entries],
            "env24": {"drums": at24(env["drums"]), "vocals": at24(env["vocals"]), "bass": at24(env["bass"])}}
    write_json(dst, data)

    # bar energies 0-9 per stem
    edges = list(downs) + [bm["duration"]]
    bar_e = {}
    for k in ("mix", "drums", "bass", "vocals", "other"):
        vals = []
        for a, b in zip(edges, edges[1:]):
            seg = env[k][int(a * fr): max(int(a * fr) + 1, int(b * fr))]
            vals.append(float(seg.mean()) if len(seg) else 0.0)
        top = np.percentile(vals, 98) + 1e-9 if vals else 1
        bar_e[k] = [int(min(9, round(9 * v / top))) for v in vals]
    sections = make_sections(p, bm, wj, bar_e)
    bm["sections"], bm["bar_energy"] = sections, bar_e
    write_json(p.path("analysis", "beats.json"), bm)
    return {"kicks": len(kick), "snares": len(snare), "hats": len(hat), "impacts": len(impacts),
            "risers": len(risers), "sections": [(s["name"], s["t0"], s["t1"]) for s in sections], "seconds": t()}


def make_sections(p: Project, bm: dict, wj: dict | None, bar_e: dict) -> list[dict]:
    """Sections from the sheet's tags and the aligned words, snapped to downbeats; instrumental
    stretches of 4+ bars become their own sections. Pickup rule: a line starting less than 0.8 s
    before a downbeat belongs to the section that starts on that downbeat."""
    downs = bm["downbeats"]
    dur = bm["duration"]
    out = []
    if wj and p.path("lyrics", "lyrics.txt").exists():
        sheet = load_sheet(p.path("lyrics", "lyrics.txt"))
        lines = {l["line"]: l for l in wj["lines"]}
        for s in sheet["sections"]:
            ts = [lines[i]["t0"] for i in s["lines"] if lines[i]["t0"] is not None]
            te = [lines[i]["t1"] for i in s["lines"] if lines[i]["t1"] is not None]
            if not ts:
                continue
            first = min(ts)
            cands = [d for d in downs if d <= first + 0.8]
            start = cands[-1] if cands else 0.0
            if out and start <= out[-1]["t0"]:
                start = first
            out.append({"name": s["name"], "kind": s["kind"], "t0": start, "last_word": max(te),
                        "lines": s["lines"], "source": "lyrics-tag"})
    out.sort(key=lambda s: s["t0"])
    bar = np.median(np.diff(downs)) if len(downs) > 1 else 2.0
    tiled = []
    if not out:
        tiled = [{"name": "Song", "kind": "verse", "t0": 0.0, "lines": [], "source": "heuristic"}]
    else:
        if out[0]["t0"] > 0.5 * bar:
            tiled.append({"name": "Intro (instrumental)", "kind": "instrumental", "t0": 0.0, "lines": [], "source": "heuristic"})
        else:
            out[0]["t0"] = 0.0
        for k, s in enumerate(out):
            tiled.append(s)
            nxt = out[k + 1]["t0"] if k + 1 < len(out) else dur
            tail = [d for d in downs if s["last_word"] + 0.5 <= d < nxt]
            if tail and nxt - tail[0] >= 4 * bar:
                label = "Outro (instrumental)" if k + 1 == len(out) else "Break (instrumental)"
                tiled.append({"name": label, "kind": "instrumental", "t0": tail[0], "lines": [], "source": "heuristic"})
    for k, s in enumerate(tiled):
        s["t1"] = tiled[k + 1]["t0"] if k + 1 < len(tiled) else dur
        s["t0"], s["t1"] = round(float(s["t0"]), 3), round(float(s["t1"]), 3)
        s["bar0"] = int(np.searchsorted(downs, s["t0"] - 0.05))
        s["bar1"] = int(np.searchsorted(downs, s["t1"] - 0.05))
        e = bar_e["mix"][s["bar0"]: max(s["bar0"] + 1, s["bar1"])]
        s["energy"] = round(float(np.mean(e)) / 9, 2) if e else 0.0
        s.pop("last_word", None)
        s["i"] = k
    return tiled


# ============================================================================ report + ear check

def report(p: Project, force: bool, previews: bool = True) -> dict:
    bm, hj, wj = p.load("analysis/beats.json"), p.load("analysis/hits.json"), p.load("analysis/words.json", required=False)
    ts = bm["tempo_summary"]
    L = [f"# Listening report: {p.data.get('title')}", "",
         f"- Duration {bm['duration']:.2f} s · {len(bm['beats'])} beats · {len(bm['downbeats'])} bars",
         f"- Tempo (measured): median {ts['median']} BPM; first 32 beats {ts['first_min']}, last 32 {ts['last_min']}; "
         f"window range {ts['range'][0]}–{ts['range'][1]}. Prompt hint: {ts['hint']}.",
         f"- Downbeats: phase {bm['downbeat_phase']} by **{bm['downbeat_method']}** "
         f"(votes {json.dumps(bm.get('downbeat_votes'))}). Check: section starts and impacts should mostly land on beat 1.",
         f"- Hits: {len(hj['kick'])} kicks"
         + ("" if hj.get("kick_reliable", True) else f" (UNRELIABLE: no consistent kick slot, focus {hj.get('kick_focus')}; "
            "key punches to downbeats and impacts instead)")
         + f", {len(hj['snare'])} snares, {len(hj['hat'])} hats, {len(hj['hits'])} impacts, {len(hj['risers'])} risers.",
         f"- Beat grid: {bm.get('fit', {}).get('method')}; onset score on the mix {bm.get('fit', {}).get('score_mix')} "
         f"vs {bm.get('fit', {}).get('score_steady_best')} for the best steady grid.", ""]
    if wj:
        sung = [l for l in wj["lines"] if l["sung"]]
        L += [f"- Lyrics: {len(sung)}/{len(wj['lines'])} lines sung; "
              f"{sum(1 for w in wj['words'] if w['src'] == 'whisper')} words heard, "
              f"{sum(1 for w in wj['words'] if w['src'] == 'interp')} interpolated, "
              f"{sum(1 for w in wj['words'] if w['t0'] is None)} unplaced.", ""]
    L += ["## Sections", "", "| # | Section | Start | End | Bars | Energy | Mix energy per bar (0-9) |", "|---|---|---|---|---|---|---|"]
    be = bm.get("bar_energy", {})
    for s in bm["sections"]:
        bars = "".join(str(x) for x in be.get("mix", [])[s["bar0"]:s["bar1"]])
        L.append(f"| {s['i']} | {s['name']} | {s['t0']:.2f} | {s['t1']:.2f} | {s['bar1'] - s['bar0']} | "
                 f"{s['energy']:.2f} | `{bars}` |")
    L += ["", "Per stem, bar by bar (drums / bass / vocals / other):", "", "```"]
    for s in bm["sections"]:
        L.append(f"{s['name'][:22]:<22} " + " | ".join(
            "".join(str(x) for x in be.get(k, [])[s["bar0"]:s["bar1"]]) for k in ("drums", "bass", "vocals", "other")))
    L += ["```", "", "What the track does, section by section (write one line each after listening):", ""]
    L += [f"- {s['name']}: " for s in bm["sections"]]
    L += ["", "## Impacts", "", ", ".join(f"{h['t']:.2f} ({h['score']:.2f})" for h in hj["hits"]) or "none", ""]
    if wj:
        gaps = [g for g in wj["gaps"]]
        L += ["## Vocal gaps of 2 s or more (instrumental shots and cards go here)", "",
              ", ".join(f"{g['t0']:.1f}–{g['t1']:.1f}" for g in gaps) or "none", ""]
        tv = wj["take_vs_sheet"]
        L += ["## What the take sings vs the sheet", "",
              "Never apply a change the person hasn't heard: transcription errors look like this too.", ""]
        for c in tv["changed"]:
            L.append(f"- {c['t']:.2f}s sheet \"{c['sheet']}\" · heard \"{c['heard']}\" (sim {c['sim']})")
        for x in tv["extra_heard"]:
            L.append(f"- {x['t0']:.2f}s heard but not on the sheet: \"{x['heard']}\"")
        for i in tv["unsung_lines"]:
            L.append(f"- line {i} not found in the take: \"{wj['lines'][i]['text']}\"")
        L += ["", "## Ear check", ""]
        spots = pick_spots(wj)
        L.append("At most five spots go to the person (\"say ok, early or late for each\"):")
        L.append("")
        for k, s in enumerate(spots, 1):
            L.append(f"{k}. line {s['line']} at {s['t0']:.2f}s, {s['flag']}: \"{s['text']}\" "
                     f"→ `analysis/earcheck/spot-{k}.mp4`")
        L += ["", "All flags (most urgent first):", "", "| flag | line | word | t | why |", "|---|---|---|---|---|"]
        for f in wj["flags"]:
            L.append(f"| {f['flag']} | {f.get('line', '')} | {f.get('w', '')} | {f.get('t', '') if f.get('t') is None else round(f['t'], 2)} | {f.get('why', '')} |")
        if previews:
            make_previews(p, wj, spots)
    p.path("analysis", "report.md").write_text("\n".join(L) + "\n")
    return {"report": "analysis/report.md"}


def pick_spots(wj: dict, k: int = 5) -> list[dict]:
    weight = {"letters": 9, "missing": 8, "unsung": 7, "order": 6, "gap": 5, "verylow": 5, "length": 2, "lowconf": 1}
    score: dict[int, tuple] = {}
    for f in wj["flags"]:
        ln = f.get("line")
        if ln is None:
            continue
        s, names = score.get(ln, (0, []))
        score[ln] = (s + weight.get(f["flag"], 1), names + [f["flag"]])
    best = sorted(score.items(), key=lambda kv: -kv[1][0])[:k]
    out = []
    for ln, (s, names) in sorted(best, key=lambda kv: kv[0]):
        line = wj["lines"][ln]
        t0 = line["t0"] if line["t0"] is not None else _neighbour_time(wj, ln)
        t1 = line["t1"] if line["t1"] is not None else t0 + 4
        out.append({"line": ln, "t0": t0, "t1": t1, "text": line["text"],
                    "flag": ", ".join(sorted(set(names), key=names.index))})
    return out


def _neighbour_time(wj: dict, ln: int) -> float:
    for d in range(1, len(wj["lines"])):
        for j in (ln - d, ln + d):
            if 0 <= j < len(wj["lines"]) and wj["lines"][j]["t1"] is not None:
                return wj["lines"][j]["t1"] if j < ln else max(0.0, wj["lines"][j]["t0"] - 4)
    return 0.0


def make_previews(p: Project, wj: dict, spots: list[dict]) -> None:
    """10-20 s previews with the words on screen, the sung word lit at its aligned time."""
    from PIL import Image, ImageDraw, ImageFont
    out = p.path("analysis", "earcheck")
    out.mkdir(exist_ok=True)
    W, H, fps = 960, 540, 24
    font = _font(30)
    small = _font(20)
    for k, s in enumerate(spots, 1):
        a = max(0.0, s["t0"] - 4.0)
        b = min(p.data["duration"], max(s["t1"] + 4.0, a + 10.0))
        near = {w["line"] for w in wj["words"] if w["t0"] is not None and a - 1 <= w["t0"] <= b} | {s["line"]}
        lines: dict[int, list] = {}
        for w in wj["words"]:              # every word of those lines, unplaced ones included
            if w["line"] in near:
                lines.setdefault(w["line"], []).append(w)
        for ln, lw in lines.items():       # unplaced words borrow their neighbour's time for display
            last = next((w["t0"] for w in lw if w["t0"] is not None), s["t0"])
            for w in lw:
                if w["t0"] is None:
                    w.update(t0=last, t1=last, src="unplaced")
                last = w["t1"]
        dst = out / f"spot-{k}.mp4"
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
               "-i", "-", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(p.song), "-map", "0:v", "-map", "1:a",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-c:a", "aac", "-b:a", "160k", "-shortest", str(dst)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for f in range(int((b - a) * fps)):
            tt = a + f / fps
            im = Image.new("RGB", (W, H), (12, 12, 14))
            d = ImageDraw.Draw(im)
            d.text((24, 18), f"spot {k} · line {s['line']} · {s['flag']}", font=small, fill=(200, 120, 90))
            d.text((W - 150, 18), f"{tt:7.2f}s", font=small, fill=(160, 160, 160))
            cur = [ln for ln, lw in lines.items() if lw[0]["t0"] - 0.6 <= tt <= lw[-1]["t1"] + 0.8]
            y = 200
            for ln in cur[:3]:
                x = 40
                for w in lines[ln]:
                    lit = w["t0"] <= tt <= w["t1"]
                    done = tt > w["t1"]
                    col = (255, 220, 120) if lit else ((235, 235, 235) if done else (110, 110, 110))
                    if w["src"] == "unplaced":
                        col = (200, 70, 70)
                    elif w["src"] != "whisper":
                        col = (255, 120, 120) if lit else (150, 80, 80)
                    word = w["w"] + " "
                    wlen = d.textlength(word, font=font)
                    if x + wlen > W - 40:
                        x, y = 40, y + 44
                    d.text((x, y), word, font=font, fill=col)
                    x += wlen
                y += 64
            d.text((24, H - 40), "white = sung · yellow = now · red = interpolated or unplaced (not heard)", font=small,
                   fill=(120, 120, 120))
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
        proc.wait()


def _font(size: int):
    from PIL import ImageFont
    for f in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


# ============================================================================ command

def cmd_listen(a) -> None:
    p = Project(a.project)
    t = Timer()
    res: dict = {}
    steps = {"stems": ["stems"], "words": ["transcribe", "words"], "beats": ["beats"], "hits": ["hits"],
             "report": ["report"], "all": ["stems", "transcribe", "words", "beats", "hits", "report"]}[a.what]
    if p.data.get("instrumental"):
        steps = [s for s in steps if s not in ("transcribe", "words")]
    for s in steps:
        log(f"listen: {s}")
        if s == "stems":
            res["stems"] = stems(p, a.force)
        elif s == "transcribe":
            res["transcribe"] = transcribe(p, a.force, a.bias)
        elif s == "words":
            res["words"] = words(p, a.force or a.what in ("words", "all"))
        elif s == "beats":
            res["beats"] = beats(p, a.force)
        elif s == "hits":
            res["hits"] = hits(p, a.force or a.what == "all")
        elif s == "report":
            res["report"] = report(p, a.force, previews=not a.no_previews)
    emit({"ok": True, "project": str(p.root), **res, "seconds": t(),
          "next": "read analysis/report.md; send the ear-check spots to the person"})
