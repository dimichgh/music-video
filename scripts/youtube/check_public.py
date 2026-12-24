#!/usr/bin/env python3
"""Can a stranger open these videos? Asks YouTube's oEmbed address without any login.

    check_public.py ID_OR_URL ...

"open" = public or unlisted; "refused" = private, deleted or not embeddable. Privacy itself: release.py show.
"""
import json, re, sys, urllib.error, urllib.parse, urllib.request

if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    sys.exit(__doc__)
bad = 0
for v in sys.argv[1:]:
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", v)
    vid = m[1] if m else v
    u = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(f"https://www.youtube.com/watch?v={vid}", safe="")
    try:
        with urllib.request.urlopen(u, timeout=30) as r:
            print(vid, "open", "|", json.load(r)["title"])
    except urllib.error.HTTPError as e:
        bad += 1
        print(vid, "refused", f"(HTTP {e.code})")
    except (urllib.error.URLError, ValueError) as e:
        bad += 1
        print(vid, "unknown:", str(e)[:160])
sys.exit(1 if bad else 0)
