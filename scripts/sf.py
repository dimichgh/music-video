#!/usr/bin/env python3
"""sf.py: the songfilm toolkit. One command per job; each prints ONE JSON object on stdout.

    <skill>/.venv/bin/python <skill>/scripts/sf.py <command> [args]

  doctor                       what this machine can do; which keys are present (never their values)
  init     --song F [--suno prompt.md | --lyrics F --style F] [--out DIR]   a film folder for any song
  decide   --project P --text "..." [--gate concept|song|lead|board|prompts|v1]   the decisions log
  status   --project P [--stage S --note N --running R --needs X]           STATUS.md, rewritten
  listen   all|stems|words|beats|hits|report --project P                    the clock everything hangs off
  board    draft|set|audit|sheet --project P                                the storyboard and its audit
  plates   book|gen|ingest|sheet|pick|edit|prep --project P                 stills (Midjourney, gpt-image); prep: depth
  clips    models|new|lock|window|estimate|submit|poll|list --project P     moving shots (Veo, OpenRouter)
  look     --project P --image F | --cands [--mode --keep --white]          the grade: bw, spot colour, faded, negative
  previs   --project P --shot S [--spec F]                                  a grey-box Blender render of a camera move
  edit     build --project P                                                the edit list: what plays at each song time
  render   --project P [--from T --to T] [--draft] | --encode [--name v1] [--audio F]   frames, then the film
  mix      --project P [--from T --to T] [--name v2]                        the comic cut's sound effects under the master
  check    sheets|flash|history --project P                                 contact sheets, WCAG flash, frame independence
  host     put|rm|list [--file F --name N]                                  a direct HTTPS link for a file (secret gist)
  spend    approve|status|freeze|unfreeze --project P                       the spend gate and the ledger

Name the project on every command (an `export` inside a backgrounded chain once sent commands
to the wrong film).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "sf"))

from common import Fail, emit  # noqa: E402


def build() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="sf.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor")

    s = sub.add_parser("init")
    s.add_argument("--song", required=True)
    s.add_argument("--suno", help="a pasted Suno prompt (Styles:/Voice:/Lyrics: blocks) saved to a file")
    s.add_argument("--lyrics")
    s.add_argument("--style")
    s.add_argument("--brief", help="the director's ask, verbatim, in a file")
    s.add_argument("--title")
    s.add_argument("--artist")
    s.add_argument("--slug")
    s.add_argument("--out", help="film folder (default ~/Documents/songfilm/<slug>)")
    s.add_argument("--scale", choices=["quick", "studio", "full"])
    s.add_argument("--aspect", choices=["16:9", "9:16", "1:1", "4:5"])
    s.add_argument("--instrumental", action="store_true")
    s.add_argument("--force", action="store_true")

    s = sub.add_parser("decide")
    s.add_argument("--project", required=True)
    s.add_argument("--text", required=True, help="the person's words, verbatim")
    s.add_argument("--by", default="director")
    s.add_argument("--stage", default="note")
    s.add_argument("--effect", help="what it changed")
    s.add_argument("--supersedes")
    s.add_argument("--gate", choices=["concept", "song", "lead", "board", "prompts", "v1"])
    s.add_argument("--hash", help="what the approval covers: for --gate board, the output of `board hash`")

    s = sub.add_parser("status")
    s.add_argument("--project", required=True)
    for k in ("stage", "note", "running", "needs"):
        s.add_argument(f"--{k}")

    s = sub.add_parser("listen")
    s.add_argument("what", choices=["all", "stems", "words", "beats", "hits", "report"])
    s.add_argument("--project", required=True)
    s.add_argument("--force", action="store_true")
    s.add_argument("--bias", action="store_true", help="prompt Whisper with the sheet (can make it hear the sheet)")
    s.add_argument("--no-previews", action="store_true")

    s = sub.add_parser("board")
    s.add_argument("what", choices=["draft", "set", "audit", "sheet", "show", "hash"])
    s.add_argument("--project", required=True)
    s.add_argument("--shot", help="shot id for `set`")
    s.add_argument("--field", action="append", default=[], help="key=value (value parsed as JSON when it can be)")
    s.add_argument("--from", dest="src", help="JSON file: {shot_id: {field: value}} or a list of shots")
    s.add_argument("--plates", help="JSON file: [{plate, set, prompt, aspect}] to add/replace")
    s.add_argument("--replace-plates", action="store_true", help="with --plates: the file's list replaces board.plates")
    s.add_argument("--meta", help="JSON file: treatment, device, chapters, look notes")
    s.add_argument("--force", action="store_true")
    s.add_argument("--pages", default="all")

    s = sub.add_parser("plates")
    s.add_argument("what", choices=["book", "gen", "ingest", "sheet", "pick", "edit", "list", "prep"])
    s.add_argument("--project", required=True)
    s.add_argument("--only", help="comma-separated plate keys")
    s.add_argument("--provider", choices=["openai", "openrouter", "midjourney"])
    s.add_argument("--model")
    s.add_argument("--quality")
    s.add_argument("--n", type=int, default=1, help="candidates per plate (API providers)")
    s.add_argument("--inbox", help="folder of Midjourney downloads (default plates/inbox)")
    s.add_argument("--pick", action="append", default=[], help="plate=candidate, e.g. storm-city=3")
    s.add_argument("--plate", help="plate to edit")
    s.add_argument("--prompt", help="edit instruction: what to change and what must stay")
    s.add_argument("--cand", help="candidate to edit (default: the pick)")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--force", action="store_true")

    s = sub.add_parser("clips")
    s.add_argument("what", choices=["models", "new", "lock", "window", "estimate", "submit", "poll", "list"])
    s.add_argument("--project", help="required for everything but `models`")
    s.add_argument("--clip", help="clip id (new: names a second clip of a shot; <id>-c1 makes a cover of <id>)")
    s.add_argument("--shot")
    s.add_argument("--kind", choices=["motion", "sung"], help="default: sung when the shot's tier is sung")
    s.add_argument("--refresh", action="store_true", help="models: fetch OpenRouter's list again")
    s.add_argument("--provider", choices=["veo", "openrouter"])
    s.add_argument("--model")
    s.add_argument("--duration", type=int)
    s.add_argument("--resolution")
    s.add_argument("--start", help="start image (default: the shot's picked plate)")
    s.add_argument("--prompt-file")
    s.add_argument("--only")
    s.add_argument("--audio-url", help="HTTPS URL of the clean vocal window (sung clips on OpenRouter)")
    s.add_argument("--previs", action="store_true", help="new: previs/<shot>.mp4 drives the camera (Seedance 2.x)")
    s.add_argument("--alt-of", help="new: an A/B take of this clip (same shot; it may share the start frame, the edit keeps one)")
    s.add_argument("--sound", action="store_true", help="new: a motion clip with the scene's own sound (Seedance 2.x prices it the same as silent); the edit can still mute it")
    s.add_argument("--ref", action="append", help="new: another image reference after the start image, reference "
                                                  "mode only (a character sheet, a set); repeatable")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--wait", action="store_true")

    s = sub.add_parser("look")
    s.add_argument("--project", required=True)
    s.add_argument("--image", help="grade one image")
    s.add_argument("--cands", action="store_true", help="grade every plate candidate, with numbered sheets")
    s.add_argument("--only", help="comma-separated plate keys (with --cands)")
    s.add_argument("--mode", choices=["bw", "spot", "faded", "negative", "native"])
    s.add_argument("--keep", help="hues kept in colour for spot mode: red,yellow,blue")
    s.add_argument("--white", help="hues turned glowing white (blood): red")
    s.add_argument("--out")

    s = sub.add_parser("previs")
    s.add_argument("--project", required=True)
    s.add_argument("--shot", required=True)
    s.add_argument("--spec", help="previs spec JSON (default previs/<shot>.json)")

    s = sub.add_parser("edit")
    s.add_argument("what", choices=["build"])
    s.add_argument("--project", required=True)

    s = sub.add_parser("render")
    s.add_argument("--project", required=True)
    s.add_argument("--from", dest="from_t", type=float, help="song time to start at (s)")
    s.add_argument("--to", dest="to_t", type=float, help="song time to stop at (s)")
    s.add_argument("--draft", action="store_true", help="half size, into render/draft")
    s.add_argument("--workers", type=int, help="parallel processes (default: CPU count - 4)")
    s.add_argument("--encode", action="store_true", help="encode the rendered frames with the master audio")
    s.add_argument("--name", help="--encode: out/<name>.mp4 (default v1, or draft)")
    s.add_argument("--audio", help="--encode: the soundtrack, relative to the project (default: the song's master)")

    s = sub.add_parser("mix")
    s.add_argument("--project", required=True)
    s.add_argument("--from", dest="from_t", type=float, help="song time the sound effects start at (s)")
    s.add_argument("--to", dest="to_t", type=float, help="song time they stop at (s)")
    s.add_argument("--name", help="render/mix/<name>.wav (default v2)")

    s = sub.add_parser("check")
    s.add_argument("what", choices=["sheets", "flash", "history"])
    s.add_argument("--project", required=True)
    s.add_argument("--draft", action="store_true", help="read render/draft instead of render/frames")
    s.add_argument("--video", help="flash: the file to check (default out/v1-review.mp4)")

    s = sub.add_parser("host")
    s.add_argument("what", choices=["put", "rm", "list"])
    s.add_argument("--file")
    s.add_argument("--name", help="the hosted file's name (default: the file's own)")

    s = sub.add_parser("spend")
    s.add_argument("what", choices=["approve", "status", "freeze", "unfreeze"])
    s.add_argument("--project", required=True)
    s.add_argument("--scope", choices=["plates", "clips", "edits"])
    s.add_argument("--only")
    s.add_argument("--text", help="the person's yes, verbatim")
    s.add_argument("--usd", type=float, help="the edit allowance for --scope edits")
    return ap


def main(argv: list[str]) -> int:
    a = build().parse_args(argv)
    try:
        if a.cmd == "doctor":
            from doctor import cmd_doctor
            cmd_doctor(a)
        elif a.cmd == "init":
            from project import cmd_init
            cmd_init(a)
        elif a.cmd == "decide":
            from project import cmd_decide
            cmd_decide(a)
        elif a.cmd == "status":
            from project import cmd_status
            cmd_status(a)
        elif a.cmd == "listen":
            from listen import cmd_listen
            cmd_listen(a)
        elif a.cmd == "board":
            from board import cmd_board
            cmd_board(a)
        elif a.cmd == "plates":
            from plates import cmd_plates
            cmd_plates(a)
        elif a.cmd == "clips":
            from clips import cmd_clips
            cmd_clips(a)
        elif a.cmd == "look":
            from look import cmd_look
            cmd_look(a)
        elif a.cmd == "previs":
            from previs import cmd_previs
            cmd_previs(a)
        elif a.cmd == "edit":
            from edit import cmd_edit
            cmd_edit(a)
        elif a.cmd == "render":
            from render import cmd_render
            cmd_render(a)
        elif a.cmd == "mix":
            from sfx import cmd_mix
            cmd_mix(a)
        elif a.cmd == "check":
            from check import cmd_check
            cmd_check(a)
        elif a.cmd == "host":
            from host import cmd_host
            cmd_host(a)
        elif a.cmd == "spend":
            from spend import cmd_spend
            cmd_spend(a)
    except Fail as e:
        emit({"ok": False, "error": str(e), **e.extra})
        return 1
    except Exception as e:  # noqa: BLE001 - the contract is one JSON object, even on a crash
        import traceback
        traceback.print_exc()
        body = getattr(e, "body", None)
        emit({"ok": False, "error": f"{type(e).__name__}: {e}", **({"body": str(body)[:800]} if body else {})})
        return 1
    import common
    return 0 if common.LAST_OK else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
