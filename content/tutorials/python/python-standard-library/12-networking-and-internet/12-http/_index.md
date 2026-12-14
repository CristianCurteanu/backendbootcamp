---
title: 'HTTP modules'
description: 'Use HTTP status codes and the low-level http.client in Python. Read HTTPStatus names, send a request, and check the response safely.'
linkTitle: 'HTTP modules'
weight: 12
---

{{< part "concept" "Why the http package" >}}

**HTTP** is the language of web APIs. The **http** package gives you two useful things: **HTTPStatus** (every status code with a name) and **http.client** (a low-level client that sends requests and reads responses).

Most projects use `requests` or `httpx` for calls. You still need `http` to read status codes clearly and to understand what those libraries do for you.

{{< part "code" "Status codes and a request" >}}

```python {output=auto}
from http import HTTPStatus

print(HTTPStatus.NOT_FOUND.value, HTTPStatus.NOT_FOUND.phrase)
print(HTTPStatus(204).phrase, "-", HTTPStatus(204).description)
print([s.name for s in HTTPStatus if s.value in (200, 201, 301, 404, 500)])
```

```text {filename="Output"}
404 Not Found
No Content - Request fulfilled, nothing follows
['OK', 'CREATED', 'MOVED_PERMANENTLY', 'NOT_FOUND', 'INTERNAL_SERVER_ERROR']
```

Now a request. A tiny local server answers, so the example runs without internet.

```python {output=auto}
import http.client
import http.server
import json
import threading

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = json.dumps({"path": self.path}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass

server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
conn.request("GET", "/hello?x=1", headers={"Accept": "application/json"})
response = conn.getresponse()
print(response.status, response.reason, response.getheader("Content-Type"))
print(json.loads(response.read()))
conn.close()
server.shutdown()
server.server_close()
```

```text {filename="Output"}
200 OK application/json
{'path': '/hello?x=1'}
```

- `HTTPStatus.NAME.value` is the number. `.phrase` is the short text. `.description` explains it.
- `HTTPConnection(host, port, timeout=...)` opens a connection. Use `HTTPSConnection` for HTTPS.
- `request(method, path, headers=...)` sends. `getresponse()` waits for the answer.

{{< part "ops" "Pitfalls and checks" >}}

- Always set a `timeout`. The default waits forever.
- Read the whole body (`response.read()`) before you reuse the connection.
- Check the status **before** you parse the body: `200 <= response.status < 300`.
- Use `HTTPSConnection` for any real server. Plain HTTP sends data in the clear.

| Range | Meaning | Your action |
|---|---|---|
| 2xx | Success | Use the body |
| 3xx | Redirect | Follow `Location`, or let your client do it |
| 4xx | Your request is wrong | Fix the request. Do not retry blindly. |
| 5xx | Server problem | Retry with a delay, then report |

{{< part "impact" "What you can do now" >}}

- Read status codes by name.
- Send a raw HTTP request and read the response.
- Choose the right reaction for each status range.

{{< quiz id="http1" q="Which status range means the CLIENT made a mistake?" options="2xx|4xx|5xx" answer="2" explain="4xx codes tell you that the request is wrong." >}}
