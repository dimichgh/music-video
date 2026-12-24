"""OpenRouter relay for a machine that can reach openrouter.ai. Standard library only, Python 3.9+.

Sent over SSH on every call and run from memory (`python3 -c` with this file base64-encoded), so
it leaves nothing on the remote disk. Reads one JSON object on stdin: {"key": ..., "body": ...}.
The key is used for the request header only; it is never printed or written.

    op: ping | models | submit | poll <job> | download <job> | image | key | credits
download streams the MP4 to stdout; every other op prints one JSON object.
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = "https://openrouter.ai/api/v1"


def key_from(payload):
    k = payload.get("key") or os.environ.get("OPENROUTER_API_KEY")
    if not k:
        p = os.path.expanduser("~/.config/songfilm/keys.env")
        if os.path.exists(p):
            for line in open(p):
                if line.strip().startswith("OPENROUTER_API_KEY="):
                    k = line.split("=", 1)[1].strip().strip('"').strip("'")
    return k


def call(method, path, key=None, body=None, raw=False, timeout=600):
    headers = {"User-Agent": "songfilm-runner/0.1", "X-Title": "songfilm"}
    if key:
        headers["Authorization"] = "Bearer " + key
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read() if raw else json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        out = {"http_error": e.code, "body": e.read().decode("utf-8", "replace")[:2000]}
        if raw:
            sys.stderr.write(json.dumps(out) + "\n")
            sys.exit(3)
        return out


def main():
    op = sys.argv[1]
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    payload = {}
    if not sys.stdin.isatty():
        text = sys.stdin.read()
        payload = json.loads(text) if text.strip() else {}
    key = key_from(payload)
    if op == "ping":
        try:
            r = call("GET", "/videos/models", timeout=30)
            print(json.dumps({"ok": "http_error" not in r, "key": bool(key)}))
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"ok": False, "error": str(e)[:300], "key": bool(key)}))
    elif op == "models":
        print(json.dumps(call("GET", "/videos/models", timeout=60)))
    elif op == "submit":
        print(json.dumps(call("POST", "/videos", key, payload["body"], timeout=300)))
    elif op == "poll":
        print(json.dumps(call("GET", "/videos/" + arg, key, timeout=120)))
    elif op == "download":
        data = call("GET", "/videos/" + arg + "/content?index=0", key, raw=True)
        sys.stdout.buffer.write(data)
        sys.stdout.flush()
    elif op == "image":
        print(json.dumps(call("POST", "/chat/completions", key, payload["body"], timeout=600)))
    elif op == "images":
        print(json.dumps(call("POST", "/images" + ("/" + arg if arg else ""), key, payload["body"], timeout=600)))
    elif op == "fetch":
        if not (arg or "").startswith("https://"):
            print(json.dumps({"error": "fetch needs an https URL"}))
            sys.exit(2)
        req = urllib.request.Request(arg, headers={"User-Agent": "songfilm-runner/0.1"})
        with urllib.request.urlopen(req, timeout=300) as r:
            sys.stdout.buffer.write(r.read())
        sys.stdout.flush()
    elif op == "key":
        print(json.dumps(call("GET", "/key", key, timeout=60)))
    elif op == "credits":
        print(json.dumps(call("GET", "/credits", key, timeout=60)))
    else:
        print(json.dumps({"error": "unknown op " + op}))
        sys.exit(2)


main()
