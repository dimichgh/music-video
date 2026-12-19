import json, os, ssl, sys, tempfile, importlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yt_upload_patch as P
P.WAIT = 0
import httplib2
from googleapiclient.http import HttpRequest, MediaFileUpload

CH = 256 * 1024
d = tempfile.mkdtemp(); film = os.path.join(d, "film.mp4")
open(film, "wb").write(os.urandom(3 * CH + 1000)); SIZE = os.path.getsize(film)
sess = film + ".yt-session.json"
log = []

class Fake:
    def __init__(self, script): self.script = list(script)
    def request(self, uri, method="GET", body=None, headers=None, **kw):
        log.append((method, uri, (headers or {}).get("Content-Range")))
        step = self.script.pop(0)
        if isinstance(step, Exception): raise step
        status, hdrs, content = step
        return httplib2.Response(dict(status=status, **hdrs)), content

def req(http):
    m = MediaFileUpload(film, chunksize=CH, resumable=True, mimetype="video/*")
    return HttpRequest(http, lambda r, c: json.loads(c), "https://up.example/upload?uploadType=resumable",
                       method="POST", body="{}", headers={"content-type": "application/json"}, resumable=m)

def run(r):
    out = None
    while out is None:
        _, out = r.next_chunk()
    return out

# Run A: session opens, chunk 1 lands, chunk 2 hits a TLS error then a hard kill
A = Fake([(200, {"location": "https://up.example/S1"}, b""),
          (308, {"range": f"bytes=0-{CH-1}"}, b""),
          ssl.SSLCertVerificationError("self-signed certificate in certificate chain"),
          (308, {"range": f"bytes=0-{CH-1}"}, b""),          # status query after the TLS error
          RuntimeError("process killed")])
try: run(req(A))
except RuntimeError: pass
saved = json.load(open(sess))
assert saved["uri"] == "https://up.example/S1" and saved["size"] == SIZE, saved
assert oct(os.stat(sess).st_mode & 0o777) == "0o600"
print("A: session saved after kill, mode 600:", os.path.exists(sess))

# Run B: fresh request object, same file -> must NOT POST; asks range, continues, completes
log.clear()
B = Fake([(308, {"range": f"bytes=0-{2*CH-1}"}, b""),   # server already has 2 chunks
          (308, {"range": f"bytes=0-{3*CH-1}"}, b""),
          (200, {}, b'{"id": "VID123"}')])
out = run(req(B))
assert out["id"] == "VID123", out
assert not any(m == "POST" for m, _, _ in log), log
assert log[0][2] == f"bytes */{SIZE}", log[0]
assert log[1][2] == f"bytes {2*CH}-{3*CH-1}/{SIZE}", log[1]
assert log[2][2] == f"bytes {3*CH}-{SIZE-1}/{SIZE}", log[2]
assert not os.path.exists(sess)
print("B: no new session, resumed at byte", 2*CH, "-> completed, session file removed")
for l in log: print("   ", l[0], l[1], l[2])

# Run C: saved session is gone on the server (404) -> loud failure, file set aside, no POST
json.dump(dict(saved, created=__import__("time").time()), open(sess, "w")); os.chmod(sess, 0o600)
log.clear()
C = Fake([(404, {}, b'{"error": {"code": 404, "message": "gone"}}')])
try: run(req(C)); raise AssertionError("should have failed")
except SystemExit as e: print("C:", str(e)[:90], "| set aside:", [f for f in os.listdir(d) if "expired" in f] != [])
assert not any(m == "POST" for m, _, _ in log)

# Run D: file changed since the session was saved -> refuses
json.dump(dict(saved, size=1, created=__import__("time").time()), open(sess, "w"))
try: run(req(Fake([]))); raise AssertionError("should have refused")
except SystemExit as e: print("D:", str(e)[:80])
print("ALL OK")

# Run E: the interception sticks to this process -> after 4 cert failures with a saved session, exit 75
for f in os.listdir(d):
    if "yt-session" in f: os.remove(os.path.join(d, f))
cert = lambda: ssl.SSLCertVerificationError("self-signed certificate in certificate chain")
E = Fake([(200, {"location": "https://up.example/S2"}, b""), (308, {"range": f"bytes=0-{CH-1}"}, b""),
          cert(), cert(), cert(), cert(), cert()])
try: run(req(E)); raise AssertionError("should have exited")
except SystemExit as e:
    assert e.code == 75, e.code
    assert json.load(open(sess))["uri"] == "https://up.example/S2"
    print("E: exit 75 after 4 cert failures, session kept for the next process")
