"""Import for its side effect: YouTube API calls and upload chunks retry on network and TLS failures, and an
interrupted upload can be continued by a later run instead of starting over.

On 2026-11-28, a TLS interception on this network ("self-signed certificate in certificate chain") killed two film
uploads mid-file, each leaving a half-uploaded private stub. Later that day, a second interception lasted over an
hour and killed the 6 GB album upload at 39%, leaving a third stub.

What this does:
- Retry: a network or TLS failure waits 30 s and tries again on the SAME request or upload session.
  googleapiclient marks the upload as errored, asks the server how many bytes it has, and continues. Certificate
  verification stays on, so nothing is trusted that wasn't before. It gives up after YT_RETRY_BUDGET seconds
  (default 3600), so a real outage still fails.
- Fresh process on a stuck interception: at 14:10 the interception stuck to the uploading process while a fresh
  process reached YouTube with Google's own certificate. After 4 certificate failures in a row with a saved session,
  the upload exits with code 75; running it again continues the same session from a new process.
- Resume across runs: as soon as YouTube opens an upload session, its URI is saved next to the film as
  <film>.yt-session.json (mode 0600, never printed). A later run on the same, unchanged file (same path, size and
  mtime) continues that session, so no new video or stub is created. The file is deleted when the upload
  completes. A session that YouTube no longer knows (404/410), or one older than 6 days, is set aside as
  .expired.json and the run fails loudly instead of quietly starting a new video.
"""
import json
import os
import socket
import ssl
import time
from pathlib import Path

import httplib2
from googleapiclient import http as gh
from googleapiclient.errors import HttpError

NETWORK = (ssl.SSLError, ConnectionError, TimeoutError, socket.gaierror, httplib2.ServerNotFoundError,
           httplib2.RedirectMissingLocation)
WAIT = 30
BUDGET = int(os.environ.get("YT_RETRY_BUDGET", "3600"))
MAX_SESSION_AGE = 6 * 86400
RESTART_AFTER, RESTART_CODE = 4, 75    # the interception can stick to one process (see the docstring)


def _say_retry(what, e, n):
    print(f"  ⟳ {what}: {type(e).__name__}: {str(e)[:110]} — retry {n} in {WAIT}s "
          f"(same session, certificate checks on)", flush=True)


def patient(fn, what):
    def wrapped(self, *a, **k):
        t0, n = time.time(), 0
        while True:
            try:
                return fn(self, *a, **k)
            except NETWORK as e:
                n += 1
                if time.time() - t0 > BUDGET:
                    raise
                _say_retry(what, e, n)
                time.sleep(WAIT)
    return wrapped


# ------------------------------------------------------------------ upload sessions that survive the process

def _film(req):
    return getattr(getattr(req, "resumable", None), "_filename", None)


def _session_path(req):
    f = _film(req)
    return Path(f + ".yt-session.json") if f else None


def _key(film):
    st = os.stat(film)
    return {"file": os.path.abspath(film), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def _set_aside(sp, why):
    dest = sp.with_name(sp.name.replace(".yt-session.json", f".yt-session.{why}.{int(time.time())}.json"))
    sp.rename(dest)
    return dest


def _restore(req):
    """Before the first chunk of a new request, pick up a saved session for this exact file."""
    if req.resumable_uri is not None or getattr(req, "_session_checked", False):
        return
    req._session_checked = True
    sp = _session_path(req)
    if not sp or not sp.exists():
        return
    d = json.loads(sp.read_text())
    if {k: d.get(k) for k in ("file", "size", "mtime_ns")} != _key(_film(req)):
        raise SystemExit(f"✘ {sp.name} belongs to a different version of this file. Look at it, then move it "
                         f"away to start a new upload (that creates a new video).")
    age = time.time() - d["created"]
    if age > MAX_SESSION_AGE:
        dest = _set_aside(sp, "expired")
        raise SystemExit(f"✘ the saved upload session is {age / 86400:.1f} days old; set aside as {dest.name}. "
                         f"Its half-uploaded video stays on the channel. Run again to start a new upload.")
    req.resumable_uri = d["uri"]
    req._in_error_state = True          # next_chunk asks YouTube how many bytes it already has
    req._resumed_session = True
    print(f"  ↻ continuing the upload session opened {time.strftime('%Y-%m-%d %H:%M', time.localtime(d['created']))}"
          f" (same video, no new upload)", flush=True)


def _save(req):
    sp = _session_path(req)
    if not sp or req.resumable_uri is None or sp.exists():
        return
    d = dict(_key(_film(req)), uri=req.resumable_uri, created=time.time())
    fd = os.open(sp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(d, fh)


def _done(req):
    sp = _session_path(req)
    if sp and sp.exists():
        sp.unlink()


def _make_next_chunk(orig):
    def next_chunk(self, *a, **k):
        _restore(self)
        t0, n = time.time(), 0
        while True:
            try:
                status, body = orig(self, *a, **k)
            except NETWORK as e:
                _save(self)              # the session may have opened in this very call
                n += 1
                if time.time() - t0 > BUDGET:
                    raise
                sp = _session_path(self)
                if isinstance(e, ssl.SSLCertVerificationError) and n >= RESTART_AFTER and sp and sp.exists():
                    print(f"  ⟲ {n} certificate failures in a row on this process; a fresh process got through on "
                          f"2026-11-28, so exiting ({RESTART_CODE}): run again (or let the loop) to continue the "
                          f"saved session", flush=True)
                    raise SystemExit(RESTART_CODE)
                _say_retry("upload chunk", e, n)
                time.sleep(WAIT)
                continue
            except HttpError as e:
                if getattr(self, "_resumed_session", False) and e.resp.status in (404, 410):
                    sp = _session_path(self)
                    dest = _set_aside(sp, "expired") if sp and sp.exists() else None
                    raise SystemExit(f"✘ YouTube no longer knows the saved upload session (HTTP {e.resp.status}); "
                                     f"set aside as {dest.name if dest else '?'}. Its half-uploaded video stays "
                                     f"on the channel. Run again to start a new upload.")
                _save(self)
                raise
            _save(self)
            if body is not None:
                _done(self)
            return status, body
    return next_chunk


if not getattr(gh.HttpRequest, "_patient", False):
    gh.HttpRequest.next_chunk = _make_next_chunk(gh.HttpRequest.next_chunk)
    gh.HttpRequest.execute = patient(gh.HttpRequest.execute, "API call")
    gh.HttpRequest._patient = True
