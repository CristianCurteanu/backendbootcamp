---
title: 'HTTP servers'
description: 'Build a small HTTP server with http.server for tests and tools. Handle GET and POST, send JSON, and learn why it is not for production.'
linkTitle: 'HTTP servers'
weight: 18
---

{{< part "concept" "Why http.server" >}}

**http.server** is a tiny web server in the standard library. It is perfect for **tests, local tools and quick demos**: a fake API for your tests, a webhook receiver, `python -m http.server` to share a folder.

It is **not** for production: it has no security hardening, no good performance and no HTTPS by default.

{{< part "code" "A small JSON API" >}}

```python {output=auto}
import http.server
import json
import threading
import urllib.request

class ApiHandler(http.server.BaseHTTPRequestHandler):
    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(200, {"status": "ok"})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        if length > 10_000:
            self._send(413, {"error": "too large"})
            return
        data = json.loads(self.rfile.read(length) or b"{}")
        self._send(201, {"received": data})

    def log_message(self, *args: object) -> None:
        pass

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ApiHandler)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"

with urllib.request.urlopen(f"{base}/health", timeout=2) as r:
    print(r.status, r.read())

request = urllib.request.Request(f"{base}/items", data=b'{"name": "pen"}', method="POST")
with urllib.request.urlopen(request, timeout=2) as r:
    print(r.status, r.read())

server.shutdown()
server.server_close()
```

```text {filename="Output"}
200 b'{"status": "ok"}'
201 b'{"received": {"name": "pen"}}'
```

- Write one method per HTTP verb: `do_GET`, `do_POST`, and so on.
- `self.path` is the request path with the query string. `self.headers` holds headers.
- Always send `Content-Length`, so the client knows where the body ends.
- `ThreadingHTTPServer` serves several requests at the same time.

{{< part "ops" "Pitfalls and checks" >}}

{{< callout type="danger" title="Security" >}}
Do not put `http.server` on the internet. `python -m http.server` shares the **whole current folder**, including hidden files such as `.env`. Use it only on trusted networks, and bind to `127.0.0.1` when you can.
{{< /callout >}}

- Check `Content-Length` before you read the body. A large or missing value can exhaust memory.
- Wrap `json.loads` in `try/except json.JSONDecodeError` and return `400`.
- Override `log_message` to control or silence access logs.
- For real services, use FastAPI, Flask or Django behind a production server.

{{< part "impact" "What you can do now" >}}

- Create a fake API for tests.
- Send JSON with correct headers and status codes.
- Know the limits and risks of `http.server`.

{{< quiz id="hs1" q="Is http.server suitable for production?" options="Yes|No, use it for tests and tools|Only with Python 3.12" answer="2" explain="It lacks hardening and performance for production use." >}}
