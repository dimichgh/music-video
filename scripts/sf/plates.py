"""plates: the stills every shot is built on.

    sf.py plates book   --project P [--provider midjourney|openai|openrouter]   prompt book + jobs.json + cost
    sf.py plates gen    --project P [--only a,b] [--n 2]      API providers, behind the spend gate
    sf.py plates ingest --project P [--inbox DIR]             Midjourney downloads, matched to their jobs
    sf.py plates sheet  --project P [--only a,b]              numbered contact sheets + large faces
    sf.py plates pick   --project P --pick plate=3 [--pick ...]
    sf.py plates edit   --project P --plate X --prompt "change …; keep … exactly" [--cand 2]
    sf.py plates list   --project P
    sf.py plates prep   --project P [--only a,b] [--force]   depth maps for 2.5D (Depth Anything V2 Small)

Midjourney has no API and its terms forbid automating it: a person runs the book's copy
blocks in the web app and downloads into plates/inbox/. Ingest identifies each file by its own
prompt text and job id, never by its position.
"""
from __future__ import annotations

import difflib
import json
import re
import shutil
import struct
import zlib
from pathlib import Path

from common import Fail, Project, emit, fail, file_sha, log, norm_token, now, read_json, sha, update_json, write_json
from spend import gate

FRAMING_WORDS = ("extreme close-up", "close-up", "medium close-up", "medium shot", "medium wide", "medium",
                 "full-length", "full length", "full shot", "wide", "extreme wide", "establishing", "aerial",
                 "over-the-shoulder", "insert", "macro", "low-angle", "high-angle", "top-down", "overhead", "pov")
NO_TEXT = "no text, no letters, no logos"
IMG = (".png", ".jpg", ".jpeg", ".webp")
REF_ROLES = {   # what each reference image gives the new image, and what it must not
    "face": "Image {i} shows the man's face: keep his identity exactly (face shape, nose, eyes, brows, stubble, "
            "hairline and grey); take nothing else from it, not its framing, light or background.",
    "face-older": "Image {i} shows this man twenty years younger: keep his bone structure and features, aged to "
                  "the age described below; take nothing else from it.",
    "layout": "Image {i} is a grey-box layout: keep its camera angle, lens, framing and where each shape stands; "
              "render every surface, material and light as described below and none of its grey.",
}


def board_plates(p: Project) -> tuple[list, dict]:
    b = read_json(p.path("board", "shots.json"))
    if not b:
        fail("no board yet")
    return b.get("plates", []), {s["id"]: s for s in b["shots"]}


def api_size(p: Project) -> str:
    w, h = p.size
    if w >= h:
        return "2048x1152" if w * 9 == h * 16 else "1536x1024"
    return "1152x2048" if h * 9 == w * 16 else "1024x1536"


def plate_checks(p: Project, x: dict, shots: dict) -> list[str]:
    pr = x["prompt"].strip()
    low = pr.lower()
    probs = []
    if not any(low.startswith(f) for f in FRAMING_WORDS):
        probs.append("framing first (close-up, medium, wide …)")
    if not low.rstrip(" .").endswith(NO_TEXT):
        probs.append(f"end with '{NO_TEXT}' (all type is drawn in code)")
    lead = p.get("lead") or {}
    uses_lead = any(shots.get(s, {}).get("lead_on_screen") for s in x.get("used_by", []))
    if lead and uses_lead and not any(lead.get(k) and lead[k] in pr for k in ("canon", "far")):
        probs.append("the lead's identity text, verbatim (full for close/medium, far for full length and wider)")
    for w in p.get("banned", []) or []:
        if re.search(rf"\b{re.escape(w.lower())}\b", low):
            probs.append(f"banned word '{w}'")
    if re.search(r"\byoung\b", low) and lead:
        probs.append("'young' drifts adult leads toward a teenage face; state the age")
    return probs


def cmd_book(p: Project, a) -> dict:
    plates, shots = board_plates(p)
    provider = a.provider or p.get("plates.provider", "midjourney")
    words = p.load("analysis/words.json", required=False) or {"lines": []}
    line_text = {l["line"]: l["text"] for l in words["lines"]}
    params = (p.get("plates.mj_params") or "--ar 16:9 --raw").strip()
    if p.get("plates.mj_profile"):
        params += f" --p {p.get('plates.mj_profile')}"
    size, quality = api_size(p), a.quality or p.get("plates.openai_quality", "high")
    n = a.n or 1
    from providers import openai_price
    jobs, md, problems = {}, [], {}
    total = 0.0
    for x in plates:
        refs, chk = [], []
        for r in x.get("refs") or []:
            f = p.path(r["file"])
            if r.get("role") not in REF_ROLES:
                chk.append(f"reference role {r.get('role')!r} (use {', '.join(REF_ROLES)})")
            elif not f.exists():
                chk.append(f"reference {r['file']} is missing")
            else:
                refs.append({"file": r["file"], "role": r["role"], "sha": file_sha(f)})
        full = f"{x['prompt'].strip()} {params}" if provider == "midjourney" else x["prompt"].strip()
        if refs and provider != "midjourney":
            full = " ".join(REF_ROLES[r["role"]].format(i=i) for i, r in enumerate(refs, 1)) + " New image: " + full
        est = 0.0 if provider == "midjourney" else round(openai_price(size, quality) * n * (1.3 if refs else 1), 4)
        total += est
        h = sha(json.dumps([provider, full, size, quality, n] + ([[r["role"], r["sha"]] for r in refs] if refs else [])))
        jobs[x["plate"]] = {"prompt": x["prompt"].strip(), "full_text": full, "provider": provider, "size": size,
                            "quality": quality, "n": n, "hash": h, "est_usd": est, "used_by": x.get("used_by", []),
                            **({"refs": refs} if refs else {})}
        chk += plate_checks(p, x, shots)
        if provider == "midjourney" and len(x["prompt"]) > 800:
            chk.append(f"{len(x['prompt'])} chars: Midjourney rewrites prompts past ~800")
        if chk:
            problems[x["plate"]] = chk
        used = ", ".join(f"{sid} {shots[sid]['t0']:.1f}s" for sid in x.get("used_by", []) if sid in shots)
        lyr = "" if p.get("film.kind") == "story" else " / ".join(
            line_text.get(ln, "") for sid in x.get("used_by", []) for ln in shots.get(sid, {}).get("lines", []))
        md += [f"### {x['plate']}", "", f"Shots: {used or 'none'}" + (f" · ♪ {lyr[:160]}" if lyr else ""),
               *([f"**Fix first:** {'; '.join(chk)}"] if chk else []), "", "```", full, "```", ""]
    write_json(p.path("plates", "jobs.json"), jobs)
    head = [f"# Plate prompt book: {p.data.get('title')}", "",
            f"Provider: **{provider}** · {len(plates)} plates" +
            (f" · {size} {quality} × {n} · about ${total:.2f}" if provider != "midjourney" else
             f" · paste each block into midjourney.com (V8.2 is the default); 4 images per job; "
             f"download into `{p.rel(p.path('plates', 'inbox'))}`, then `plates ingest`"), "",
            "Framing first → identity text → wardrobe → action and place in frame → empty space for type → the "
            f"film's style family → \"{NO_TEXT}\".", ""]
    p.path("plates", "prompts.md").write_text("\n".join(head + md) + "\n")
    return {"book": str(p.path("plates", "prompts.md")), "plates": len(plates), "provider": provider,
            "est_usd": round(total, 2), "problems": problems}


# ============================================================================ API generation

def cmd_gen(p: Project, a) -> dict:
    jobs = read_json(p.path("plates", "jobs.json"))
    if not jobs:
        fail("no jobs: run `plates book` first")
    only = set(a.only.split(",")) if a.only else None
    from providers import HTTPError, openai_generate, openai_usage_usd, openrouter_image
    done, errors = [], []
    for plate, j in jobs.items():
        if only and plate not in only:
            continue
        if j["provider"] == "midjourney":
            fail("these jobs are Midjourney jobs: run them by hand and `plates ingest`",
                 hint="or rebuild the book with --provider openai")
        d = p.path("plates", "cands", plate)
        if d.exists() and any(d.iterdir()) and not a.force:
            continue
        runs = sum(1 for e in p.ledger_entries() if e.get("scope") == "plates" and e.get("item") == plate
                   and e.get("hash") == j["hash"] and e.get("status") == "delivered")
        try:
            gate(p, "plates", plate, j["hash"], j["est_usd"], used=runs)
        except Fail as e:
            if not a.dry_run:
                raise
            done.append({"plate": plate, "est_usd": j["est_usd"], "blocked": str(e)})
            continue
        if a.dry_run:
            done.append({"plate": plate, "est_usd": j["est_usd"], "approved": True})
            continue
        for r in j.get("refs") or []:
            if not p.path(r["file"]).exists() or file_sha(p.path(r["file"])) != r["sha"]:
                fail(f"{plate}: reference {r['file']} changed since `plates book`; book again (and ask again)")
        try:
            if j["provider"] == "openai" and j.get("refs"):
                from providers import OPENAI_EDIT_MODEL, openai_edit
                imgs, meta = openai_edit([p.path(r["file"]) for r in j["refs"]], j["full_text"], j["size"],
                                         j["quality"], a.model or OPENAI_EDIT_MODEL, n=j["n"])
                usage_usd = openai_usage_usd(meta.get("usage"))
            elif j["provider"] == "openai":
                imgs, meta = openai_generate(j["full_text"], j["size"], j["quality"], j["n"], a.model or p.get("plates.openai_model"))
                usage_usd = openai_usage_usd(meta.get("usage"))
            else:
                imgs, meta = openrouter_image(a.model or p.get("plates.openrouter_model", "google/gemini-3.1-flash-image-preview"),
                                              j["full_text"], [])
                usage_usd = None
        except HTTPError as e:
            status = "refused" if e.code == 400 and "moderation" in e.body else "failed"
            p.ledger({"provider": j["provider"], "kind": "image", "item": plate, "units": j["n"], "est_usd": 0,
                      "status": status, "error": e.body[:300]})
            errors.append({"plate": plate, "status": status, "error": e.body[:300]})
            continue
        d.mkdir(parents=True, exist_ok=True)
        k0 = len([x for x in d.iterdir() if x.suffix in IMG])
        files = []
        for k, data in enumerate(imgs, k0 + 1):
            f = d / f"{k}.png"
            f.write_bytes(data)
            files.append(p.rel(f))
        p.ledger({"provider": j["provider"], "model": meta.get("model"), "kind": "image", "item": plate, "units": len(imgs),
                  "est_usd": j["est_usd"], "usage_usd": usage_usd, "status": "delivered", "scope": "plates",
                  "hash": j["hash"]})
        done.append({"plate": plate, "files": files})
        log(f"plate {plate}: {len(files)} candidates")
    return {"generated": done, "errors": errors}


# ============================================================================ Midjourney ingest

UUID = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")


def image_meta(path: Path) -> dict:
    """Prompt text and job id from PNG text chunks or JPEG/WebP XMP; filename as the fallback."""
    raw = path.read_bytes()
    texts = []
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        i = 8
        while i + 8 <= len(raw):
            ln, typ = struct.unpack(">I4s", raw[i:i + 8])
            body = raw[i + 8:i + 8 + ln]
            if typ == b"tEXt":
                texts.append(body.replace(b"\x00", b" ").decode("latin-1", "replace"))
            elif typ == b"zTXt":
                k, _, rest = body.partition(b"\x00")
                try:
                    texts.append(k.decode() + " " + zlib.decompress(rest[1:]).decode("utf-8", "replace"))
                except zlib.error:
                    pass
            elif typ == b"iTXt":
                k, _, rest = body.partition(b"\x00")
                comp, rest = rest[0], rest[2:]
                _, _, rest = rest.partition(b"\x00")
                _, _, rest = rest.partition(b"\x00")
                try:
                    texts.append(k.decode() + " " + (zlib.decompress(rest) if comp else rest).decode("utf-8", "replace"))
                except zlib.error:
                    pass
            if typ == b"IEND":
                break
            i += 12 + ln
    else:
        k = raw.find(b"<x:xmpmeta")
        if k >= 0:
            texts.append(raw[k: raw.find(b"</x:xmpmeta>", k) + 12].decode("utf-8", "replace"))
    blob = " ".join(texts)
    desc = None
    m = re.search(r"<dc:description>.*?<rdf:li[^>]*>(.*?)</rdf:li>", blob, re.S) or \
        re.search(r"Description\s+(.*?)(?:Job ID:|$)", blob, re.S)
    if m:
        desc = re.sub(r"\s+", " ", m.group(1)).strip()
    job = UUID.search(blob) or UUID.search(path.name)
    idx = re.search(r"_(\d)\.(png|jpe?g|webp)$", path.name, re.I)
    stem = UUID.split(path.stem)[0] if UUID.search(path.stem) else path.stem
    return {"description": desc, "job_id": job.group(1) if job else None, "index": int(idx.group(1)) if idx else None,
            "filename_prompt": re.sub(r"^[^_]+_", "", stem).replace("_", " ").strip()}


def _norm(text: str) -> str:
    text = re.sub(r"--\w+(\s+[^\s-][^\s]*)?", " ", text or "")       # drop Midjourney parameters
    return " ".join(t for t in (norm_token(w) for w in text.split()) if t)


def match_job(meta: dict, jobs: dict) -> tuple[str | None, float]:
    best, score = None, 0.0
    for key in ("description", "filename_prompt"):
        q = _norm(meta.get(key) or "")
        if len(q) < 12:
            continue
        for plate, j in jobs.items():
            ref = _norm(j["prompt"])[: max(len(q), 40)]
            s = difflib.SequenceMatcher(None, q[: len(ref)], ref, autojunk=False).ratio()
            if s > score:
                best, score = plate, s
        if score >= 0.75:
            break
    return (best, round(score, 3)) if score >= 0.6 else (None, round(score, 3))


def cmd_ingest(p: Project, a) -> dict:
    jobs = read_json(p.path("plates", "jobs.json"))
    if not jobs:
        fail("no jobs: run `plates book` first")
    inbox = Path(a.inbox).expanduser() if a.inbox else p.path("plates", "inbox")
    done_dir = p.path("plates", "inbox", "_ingested")
    files = sorted(f for f in inbox.iterdir() if f.is_file() and f.suffix.lower() in IMG)
    got, unmatched = [], []
    for f in files:
        meta = image_meta(f)
        plate, score = match_job(meta, jobs)
        if not plate:
            unmatched.append({"file": f.name, "best_score": score, "prompt_seen": (meta["description"] or meta["filename_prompt"])[:120]})
            continue
        d = p.path("plates", "cands", plate)
        d.mkdir(parents=True, exist_ok=True)
        k = len([x for x in d.iterdir() if x.suffix.lower() in IMG]) + 1
        dst = d / f"{k}{f.suffix.lower()}"
        shutil.copy2(f, dst)
        update_json(p.path("plates", "ingest.json"),
                    lambda m: {**(m or {}), p.rel(dst): {"source": f.name, "job_id": meta["job_id"], "mj_index": meta["index"],
                                                         "match": score, "at": now()}}, {})
        if inbox == p.path("plates", "inbox"):
            done_dir.mkdir(exist_ok=True)
            shutil.move(str(f), done_dir / f.name)
        got.append({"file": f.name, "plate": plate, "cand": k, "match": score})
    return {"ingested": got, "unmatched": unmatched,
            "hint": "unmatched files: Midjourney rewrote a long prompt, or the file is from another batch. "
                    "Match those by hand: copy into plates/cands/<plate>/ and note it." if unmatched else None}


# ============================================================================ sheets, picks, edits

def _font(size):
    from PIL import ImageFont
    for f in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def cmd_sheet(p: Project, a) -> dict:
    from PIL import Image, ImageDraw
    only = set(a.only.split(",")) if a.only else None
    root = p.path("plates", "cands")
    out = p.path("plates", "sheets")
    out.mkdir(parents=True, exist_ok=True)
    picks = read_json(p.path("plates", "picks.json"), {}) or {}
    face_cascade = None
    try:
        import cv2
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    except Exception:
        pass
    made = []
    big, small = _font(64), _font(26)
    for d in sorted(x for x in root.iterdir() if x.is_dir()) if root.exists() else []:
        if only and d.name not in only:
            continue
        cands = sorted((f for f in d.iterdir() if f.suffix.lower() in IMG), key=lambda f: f.stem)
        if not cands:
            continue
        cw, chh = 960, 540
        cols = 2 if len(cands) <= 4 else 3
        rows = (len(cands) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cw, rows * chh + 80), (18, 18, 20))
        dr = ImageDraw.Draw(sheet)
        dr.text((20, 18), f"{d.name} · {len(cands)} candidates · pick: {picks.get(d.name, {}).get('cand', '-')}",
                font=small, fill=(230, 230, 230))
        faces = []
        for k, f in enumerate(cands):
            im = Image.open(f).convert("RGB")
            th = im.copy()
            th.thumbnail((cw, chh))
            x, y = (k % cols) * cw + (cw - th.width) // 2, 80 + (k // cols) * chh + (chh - th.height) // 2
            sheet.paste(th, (x, y))
            dr.text((x + 16, y + 8), f.stem, font=big, fill=(255, 220, 90), stroke_width=3, stroke_fill=(0, 0, 0))
            if face_cascade is not None:
                import numpy as np
                import cv2
                g = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2GRAY)
                for (fx, fy, fw, fh) in face_cascade.detectMultiScale(g, 1.1, 6, minSize=(im.width // 20, im.width // 20))[:2]:
                    m = int(fw * 0.35)
                    faces.append((f.stem, im.crop((max(0, fx - m), max(0, fy - m), fx + fw + m, fy + fh + m))))
        sheet.save(out / f"{d.name}.jpg", quality=88)
        made.append(str(out / f"{d.name}.jpg"))
        if faces:   # faces large: one streak, the clip, an adult face, natural anatomy …
            fs = 420
            fsheet = Image.new("RGB", (fs * min(4, len(faces)), fs * ((len(faces) + 3) // 4)), (18, 18, 20))
            fd = ImageDraw.Draw(fsheet)
            for k, (stem, crop) in enumerate(faces):
                crop = crop.resize((fs, fs))
                fsheet.paste(crop, ((k % 4) * fs, (k // 4) * fs))
                fd.text(((k % 4) * fs + 10, (k // 4) * fs + 6), stem, font=small, fill=(255, 220, 90),
                        stroke_width=2, stroke_fill=(0, 0, 0))
            fsheet.save(out / f"{d.name}.faces.jpg", quality=90)
            made.append(str(out / f"{d.name}.faces.jpg"))
    return {"sheets": made}


def cmd_pick(p: Project, a) -> dict:
    plates, _ = board_plates(p)
    used = {x["plate"]: x.get("used_by", []) for x in plates}
    picked = {}
    for spec in a.pick:
        plate, _, cand = spec.partition("=")
        d = p.path("plates", "cands", plate)
        f = next((x for x in d.glob(f"{cand}.*") if x.suffix.lower() in IMG), None) if d.exists() else None
        if not f:
            fail(f"no candidate {cand} for {plate}", have=[x.name for x in d.iterdir()] if d.exists() else [])
        picked[plate] = {"file": p.rel(f), "cand": cand, "shots": used.get(plate, []), "at": now()}
    update_json(p.path("plates", "picks.json"), lambda m: {**(m or {}), **picked}, {})
    return {"picked": picked}


def cmd_edit(p: Project, a) -> dict:
    if not a.plate or not a.prompt:
        fail("--plate and --prompt (what changes, and what must stay exactly)")
    picks = read_json(p.path("plates", "picks.json"), {}) or {}
    d = p.path("plates", "cands", a.plate)
    if a.cand:
        src = next((x for x in d.glob(f"{a.cand}.*") if x.suffix.lower() in IMG), None)
    else:
        src = p.path(picks[a.plate]["file"]) if a.plate in picks else None
    if not src or not src.exists():
        fail("nothing to edit: pick a candidate first or pass --cand")
    from providers import OPENAI_EDIT_MODEL, openai_edit, openai_price, openai_usage_usd
    size, quality = api_size(p), a.quality or "high"
    est = openai_price(size, quality) * 1.3
    gate(p, "edits", a.plate, "", est)
    if a.dry_run:
        return {"would_edit": p.rel(src), "est_usd": round(est, 3)}
    imgs, meta = openai_edit([src], a.prompt, size, quality, a.model or OPENAI_EDIT_MODEL)
    n = len(list(d.glob(f"{src.stem}e*"))) + 1
    dst = d / f"{src.stem}e{n}.png"
    dst.write_bytes(imgs[0])
    p.ledger({"provider": "openai", "model": meta["model"], "kind": "image-edit", "item": a.plate, "units": 1,
              "est_usd": round(est, 4), "usage_usd": openai_usage_usd(meta.get("usage")), "status": "delivered",
              "scope": "edits", "prompt": a.prompt[:300]})
    return {"edited": p.rel(dst), "from": p.rel(src),
            "next": "re-check the canon on the edit (edit models invent details), then `plates pick` it and "
                    "re-make anything built on the old plate"}


def cmd_list(p: Project) -> dict:
    plates, _ = board_plates(p)
    picks = read_json(p.path("plates", "picks.json"), {}) or {}
    rows = []
    for x in plates:
        d = p.path("plates", "cands", x["plate"])
        n = len([f for f in d.iterdir() if f.suffix.lower() in IMG]) if d.exists() else 0
        rows.append(f"{x['plate']:<28} cands {n:<3} pick {picks.get(x['plate'], {}).get('cand', '-'):<4} shots {','.join(x.get('used_by', []))}")
    return {"plates": rows}


DEPTH_MODEL = "depth-anything/Depth-Anything-V2-Small-hf"     # Apache-2.0; the Large model is non-commercial


def cmd_prep(p: Project, a) -> dict:
    """2.5D prep: a depth map per picked board plate, white = near, for the renderer's parallax. Local and free; the
    model is a one-time download of about 99 MB (ask the person first) and is only ever loaded from the cache. A map
    is redone when its plate's pick changes (depth.json keeps the source's hash)."""
    import numpy as np
    import torch
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    plates, _ = board_plates(p)
    picks = read_json(p.path("plates", "picks.json"), {}) or {}
    only = set(a.only.split(",")) if a.only else None
    try:
        proc = AutoImageProcessor.from_pretrained(DEPTH_MODEL, local_files_only=True)
        model = AutoModelForDepthEstimation.from_pretrained(DEPTH_MODEL, local_files_only=True).eval()
    except OSError:
        fail(f"{DEPTH_MODEL} is not in the Hugging Face cache",
             hint="ask the person first (about 99 MB), then huggingface_hub.snapshot_download of that repo")
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    model.to(dev)
    done, kept, missing = [], [], []
    for x in plates:
        key = x["plate"]
        if only and key not in only:
            continue
        pk = picks.get(key)
        if not pk:
            missing.append(key)
            continue
        src, out = p.path(pk["file"]), p.path("plates", "prep", key, "depth.png")
        meta, h = out.with_name("depth.json"), file_sha(p.path(pk["file"]))
        if out.exists() and not a.force and (read_json(meta, {}) or {}).get("src_sha") == h:
            kept.append(key)
            continue
        im = Image.open(src).convert("RGB")
        with torch.no_grad():
            d = model(**proc(images=im, return_tensors="pt").to(dev)).predicted_depth
            d = torch.nn.functional.interpolate(d.unsqueeze(1), size=im.size[::-1], mode="bicubic",
                                                align_corners=False)[0, 0].float().cpu().numpy()
        lo, hi = np.percentile(d, 1), np.percentile(d, 99)
        d = np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray((d * 255 + 0.5).astype(np.uint8)).save(out)
        write_json(meta, {"model": DEPTH_MODEL, "src": pk["file"], "src_sha": h, "at": now()})
        done.append(key)
    return {"prepped": len(done), "kept": len(kept), "no_pick": missing, "maps": "plates/prep/<plate>/depth.png",
            "next": "sf render: plates with a map move with parallax"}


def cmd_plates(a) -> None:
    p = Project(a.project)
    fn = {"book": lambda: cmd_book(p, a), "gen": lambda: cmd_gen(p, a), "ingest": lambda: cmd_ingest(p, a),
          "sheet": lambda: cmd_sheet(p, a), "pick": lambda: cmd_pick(p, a), "edit": lambda: cmd_edit(p, a),
          "list": lambda: cmd_list(p), "prep": lambda: cmd_prep(p, a)}[a.what]
    emit({"ok": True, **fn()})
