"""House-music structure for one songfilm project: per-bar stem energy, sections, key, vocal lines.

    <songfilm venv python> house_analysis.py <project dir> [...]

Reads audio/stems/*.wav, analysis/beats.json, analysis/transcript.json. Writes analysis/house.json:
  bars[]      {i, t0, t1, drums, bass, vocals, other, total}  (dB relative to the stem's own 95th percentile, -60..0)
  sections[]  {name, kind, bar0, bar1, t0, t1, drums, bass, vocals, energy}  boundaries snapped to 4-bar phrases
  key, brightness, lines[] (transcript words grouped into sung lines), energy_curve (0..1 per bar)
Section kinds: intro, build, groove, vocal, breakdown, drop, outro. A breakdown is drums out (or nearly) after they
were in; a drop is the first full-drum phrase after a breakdown.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

KS_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KS_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def mono(path: Path) -> tuple[np.ndarray, int]:
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return x.mean(axis=1), sr


def bar_db(x: np.ndarray, sr: int, edges: list[float]) -> np.ndarray:
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        seg = x[int(a * sr):int(b * sr)]
        out.append(np.sqrt(np.mean(seg ** 2)) if len(seg) else 0.0)
    r = np.array(out)
    ref = np.percentile(r[r > 0], 95) if (r > 0).any() else 1.0
    return np.clip(20 * np.log10(np.maximum(r, 1e-9) / ref), -60, 3)


def key_of(x: np.ndarray, sr: int) -> str:
    import librosa
    y = librosa.resample(x[: sr * 240], orig_sr=sr, target_sr=22050)
    c = librosa.feature.chroma_cqt(y=y, sr=22050).mean(axis=1)
    best = (-9, "")
    for i in range(12):
        for prof, q in ((KS_MAJ, "major"), (KS_MIN, "minor")):
            r = np.corrcoef(np.roll(prof, i), c)[0, 1]
            if r > best[0]:
                best = (r, f"{NOTES[i]} {q}")
    return best[1]


def lines_from(transcript: dict, gap: float = 1.2) -> list[dict]:
    words = [w for w in transcript.get("words", []) if w.get("t0") is not None or w.get("start") is not None]
    lines, cur = [], []
    for w in words:
        t0 = w.get("t0", w.get("start"))
        t1 = w.get("t1", w.get("end", t0))
        txt = (w.get("w") or w.get("word") or "").strip()
        if cur and (t0 - cur[-1][1] > gap or cur[-1][2].endswith((".", "?", "!"))):
            lines.append(cur)
            cur = []
        cur.append((t0, t1, txt))
    if cur:
        lines.append(cur)
    return [{"t0": round(l[0][0], 2), "t1": round(l[-1][1], 2), "text": " ".join(x[2] for x in l)} for l in lines]


def analyse(proj: Path) -> dict:
    beats = json.loads((proj / "analysis/beats.json").read_text())
    down = list(beats["downbeats"])
    stems = {n: mono(proj / f"audio/stems/{n}.wav") for n in ("drums", "bass", "vocals", "other")}
    sr = stems["drums"][1]
    dur = len(stems["drums"][0]) / sr
    if down[0] > 0.5:
        bar = float(np.median(np.diff(down)))
        pre = []
        t = down[0] - bar
        while t > 0.05:
            pre.insert(0, t)
            t -= bar
        down = pre + down
    edges = [0.0] + [d for d in down if d > 0.05] + [dur]
    bar_len = float(np.median(np.diff(down)))
    if len(edges) > 2 and edges[1] - edges[0] < 0.6 * bar_len:      # a sliver before the first real downbeat
        del edges[1]
    db = {n: bar_db(stems[n][0], sr, edges) for n in stems}
    full = sum(stems[n][0] for n in stems)
    db["total"] = bar_db(full, sr, edges)
    nb = len(edges) - 1
    on = {n: db[n] > (-14 if n != "vocals" else -20) for n in ("drums", "bass", "vocals", "other")}

    # energy 0..1 per bar: loudness of the mix plus how many layers are in
    tot = (db["total"] + 30) / 30
    layers = (on["drums"].astype(float) * 1.0 + on["bass"] * 0.8 + on["other"] * 0.4 + on["vocals"] * 0.3) / 2.5
    energy = np.clip(0.55 * np.clip(tot, 0, 1) + 0.45 * layers, 0, 1)

    # state per 4-bar phrase, then merge equal neighbours into sections
    def state(b0, b1):
        d = float(np.mean(on["drums"][b0:b1]))
        ba = float(np.mean(on["bass"][b0:b1]))
        v = float(np.mean(on["vocals"][b0:b1]))
        return (d >= 0.5, ba >= 0.5, v >= 0.4)

    phrases = [(b, min(b + 4, nb)) for b in range(0, nb, 4)]
    segs = []
    for b0, b1 in phrases:
        s = state(b0, b1)
        if segs and segs[-1]["state"] == s:
            segs[-1]["bar1"] = b1
        else:
            segs.append({"bar0": b0, "bar1": b1, "state": s})
    # absorb one-phrase blips (4 bars) between equal neighbours
    i = 1
    while i < len(segs) - 1:
        if segs[i]["bar1"] - segs[i]["bar0"] <= 4 and segs[i - 1]["state"] == segs[i + 1]["state"]:
            segs[i - 1]["bar1"] = segs[i + 1]["bar1"]
            del segs[i:i + 2]
        else:
            i += 1

    # move each boundary to the bar within +-3 where the drums or bass actually step (>= 6 dB)
    def step(k):
        if k < 2 or k > nb - 2:
            return 0.0
        return sum(w * abs(float(np.mean(db[n][k:k + 2]) - np.mean(db[n][k - 2:k])))
                   for n, w in (("drums", 1.0), ("bass", 1.0), ("vocals", 0.4)))
    for k in range(1, len(segs)):
        b = segs[k]["bar0"]
        lo, hi = max(segs[k - 1]["bar0"] + 1, b - 3), min(segs[k]["bar1"] - 1, b + 3)
        best = max(range(lo, hi + 1), key=step) if hi >= lo else b
        if step(best) >= 6 and best != b:
            segs[k - 1]["bar1"] = segs[k]["bar0"] = best

    sections, drums_seen, prev_kind = [], False, None
    for k, s in enumerate(segs):
        d, ba, v = s["state"]
        b0, b1 = s["bar0"], s["bar1"]
        if k == 0 and not d:
            kind = "intro"
        elif k == len(segs) - 1 and (not d or float(np.mean(energy[b0:b1])) < 0.45):
            kind = "outro"
        elif not d and drums_seen:
            kind = "breakdown"
        elif d and prev_kind == "breakdown":
            kind = "drop"
        elif d and not ba:
            kind = "build"
        elif d and v:
            kind = "vocal"
        elif d:
            kind = "groove"
        else:
            kind = "intro"
        drums_seen = drums_seen or d
        prev_kind = kind
        sections.append({"kind": kind, "bar0": b0, "bar1": b1, "bars": b1 - b0,
                         "t0": round(edges[b0], 2), "t1": round(edges[b1], 2),
                         "drums": d, "bass": ba, "vocals": v,
                         "energy": round(float(np.mean(energy[b0:b1])), 2)})
    counts = {}
    for s in sections:
        counts[s["kind"]] = counts.get(s["kind"], 0) + 1
        s["name"] = f"{s['kind']} {counts[s['kind']]}"

    import librosa
    y = librosa.resample(full[: sr * 240], orig_sr=sr, target_sr=22050)
    centroid = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=22050)))
    tr = json.loads((proj / "analysis/transcript.json").read_text()) if (proj / "analysis/transcript.json").exists() else {}
    out = {
        "duration": round(dur, 2),
        "tempo": beats["tempo_summary"]["median"],
        "bar_s": round(float(np.median(np.diff(down))), 4),
        "bars_n": nb,
        "key": key_of(stems["other"][0] + stems["bass"][0], sr),
        "brightness_hz": round(centroid),
        "vocal_share": round(float(np.mean(on["vocals"])), 2),
        "sections": sections,
        "bars": [{"i": i, "t0": round(edges[i], 3), "t1": round(edges[i + 1], 3),
                  **{n: round(float(db[n][i]), 1) for n in db}, "energy": round(float(energy[i]), 3)}
                 for i in range(nb)],
        "lines": lines_from(tr),
    }
    (proj / "analysis/house.json").write_text(json.dumps(out, indent=1))
    return out


def summary(proj: Path, a: dict) -> str:
    rows = [f"## {proj.name}  ·  {a['duration']:.0f}s  ·  {a['tempo']} BPM  ·  {a['key']}  ·  {a['bars_n']} bars "
            f"({a['bar_s']:.2f}s/bar)  ·  brightness {a['brightness_hz']} Hz  ·  vocals in {a['vocal_share']:.0%} of bars"]
    for s in a["sections"]:
        flags = "".join(c if f else "·" for c, f in zip("DBV", (s["drums"], s["bass"], s["vocals"])))
        rows.append(f"  {s['t0']:6.1f}-{s['t1']:6.1f}  {s['bars']:3d} bars  {flags}  e={s['energy']:.2f}  {s['name']}")
    return "\n".join(rows)


if __name__ == "__main__":
    for d in sys.argv[1:]:
        p = Path(d)
        print(summary(p, analyse(p)), flush=True)
