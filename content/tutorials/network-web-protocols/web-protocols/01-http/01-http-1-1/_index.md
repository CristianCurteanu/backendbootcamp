---
title: "HTTP/1.1"
linkTitle: "HTTP/1.1"
description: "Learn how HTTP/1.1 requests and responses look on the wire, how persistent connections and chunked transfer work, and how to parse a response yourself."
weight: 1
---

{{< part "concept" "Why learn the plain-text protocol" >}}

**HTTP** is the protocol of the web and of most APIs. A client sends a **request**, and a server sends back a **response**. HTTP/1.1 is **text-based**, so you can read it. The ideas of HTTP/1.1 (methods, status codes, headers) are the same in HTTP/2 and HTTP/3. Only the way they are carried changes.

A request has a **request line** (method, path, version), **headers**, an empty line, and an optional **body**. A response has a **status line**, headers, an empty line and a body. Lines end with `\r\n`.

Key facts:
- **Methods:** `GET` reads, `POST` creates or processes, `PUT` replaces, `DELETE` removes. `GET`, `PUT` and `DELETE` are **idempotent**: repeating them has the same effect as doing them once. `POST` is not.
- **Status codes:** `2xx` success, `3xx` redirect, `4xx` client error, `5xx` server error.
- **`Host` header:** required in HTTP/1.1. One server can host many sites.
- **Persistent connections:** HTTP/1.1 keeps the TCP connection open for several requests by default (**keep-alive**), which saves handshakes.
- The body length is given by `Content-Length`, or by **chunked** encoding when the size is not known in advance.

One request and one response per round trip, on a connection that can be reused.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: GET /a HTTP/1.1
  S-->>C: 200 OK
  C->>S: GET /b HTTP/1.1, same connection
  S-->>C: 200 OK
```

{{< part "code" "Speak HTTP with a raw socket" >}}

A small local server answers. The client below writes the request by hand.

```python {output=auto}
import http.client
import http.server
import socket
import threading

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"                      # enable keep-alive

    def do_GET(self) -> None:
        if self.path == "/chunked":
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for part in (b"hello", b" world"):
                self.wfile.write(f"{len(part):x}\r\n".encode() + part + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
        else:
            body = b"hello"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
port = server.server_port

with socket.create_connection(("127.0.0.1", port)) as raw:
    raw.sendall(b"GET /hello HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
    data = b""
    while chunk := raw.recv(4096):
        data += chunk
head, _, body = data.partition(b"\r\n\r\n")
lines = head.decode().split("\r\n")
print(lines[0])
print([line for line in lines[1:] if line.startswith("Content-")])
print("body:", body)

conn = http.client.HTTPConnection("127.0.0.1", port)
conn.request("GET", "/hello"); conn.getresponse().read(); first_port = conn.sock.getsockname()[1]
conn.request("GET", "/hello"); conn.getresponse().read(); second_port = conn.sock.getsockname()[1]
print("two requests on one TCP connection:", first_port == second_port)
conn.close()

with socket.create_connection(("127.0.0.1", port)) as raw:
    raw.sendall(b"GET /chunked HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
    data = b""
    while chunk := raw.recv(4096):
        data += chunk
print("chunked body on the wire:", data.partition(b"\r\n\r\n")[2])
server.shutdown()
```

```text {filename="Output"}
HTTP/1.1 200 OK
['Content-Type: text/plain', 'Content-Length: 5']
body: b'hello'
two requests on one TCP connection: True
chunked body on the wire: b'5\r\nhello\r\n6\r\n world\r\n0\r\n\r\n'
```

- The first request used `Connection: close`, so the server closed the connection after answering.
- The second pair of requests shared **one TCP connection**: the same local port.
- In a chunked body, each chunk starts with its **size in hexadecimal** (`5`, `6`), and `0` ends the body.

{{< part "ops" "What to remember in production" >}}

- **Reuse connections.** A new TCP (and TLS) connection per request is slow. Use keep-alive and connection pools.
- **Head-of-line blocking:** on one HTTP/1.1 connection, requests are answered **in order**. A slow response blocks the ones behind it. Browsers open up to about six connections per host to work around this. HTTP/2 fixes it.
- **Retries:** retrying `POST` can create duplicates. Make unsafe operations **idempotent** with an idempotency key.
- **Always set time-outs** for connect, read and total time.
- **Limits:** set maximum header and body sizes in servers. Large or endless requests are a common attack.
- **Status codes mean something.** Use `404` for "not found", `429` for "slow down", `503` for "try again later", not `200` with an error text.

| Symptom | Likely cause | First action |
|---|---|---|
| Every request is slow | New connection each time | Enable keep-alive or a pool |
| Duplicate orders after a time-out | Client retried a `POST` | Add an idempotency key |
| Response body is cut off | Wrong `Content-Length`, or connection closed early | Compare the header with the real size; check proxies |

{{< part "impact" "What you can do now" >}}

- Read and write a raw HTTP/1.1 request and response.
- Explain keep-alive, `Content-Length` and chunked transfer, and idempotent methods.
- Choose time-outs, connection reuse and retry rules for an HTTP client.

{{< callout type="exercise" title="Exercise: Parse an HTTP response" >}}
Write `parse_response(raw)` that returns `(status, headers, body)`. `status` is an `int`. `headers` is a dict with **lowercase** names. The body must be correct for both `Content-Length` and `Transfer-Encoding: chunked` responses.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def parse_response(raw: bytes) -> tuple[int, dict[str, str], bytes]:
    head, _, rest = raw.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split()[1])
    headers = {}
    for line in lines[1:]:
        name, _, value = line.partition(":")
        headers[name.strip().lower()] = value.strip()
    if headers.get("transfer-encoding") == "chunked":
        body = b""
        while True:
            size_line, _, rest = rest.partition(b"\r\n")
            size = int(size_line.split(b";")[0], 16)
            if size == 0:
                break
            body += rest[:size]
            rest = rest[size + 2:]                    # skip the chunk and its \r\n
        return status, headers, body
    length = int(headers.get("content-length", len(rest)))
    return status, headers, rest[:length]

plain = b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nContent-Type: text/plain\r\n\r\nhelloEXTRA"
assert parse_response(plain) == (200, {"content-length": "5", "content-type": "text/plain"}, b"hello")
chunked = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n6\r\n world\r\n0\r\n\r\n"
assert parse_response(chunked)[2] == b"hello world"
assert parse_response(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")[0] == 404
```

</details>

{{< quiz id="h11" q="Why is POST risky to retry?" options="It may not be idempotent, so a retry can repeat the action|It is always slow|It has no body" answer="1" explain="Repeating a POST may create a second order or a second payment." >}}

**Further reading**

- [RFC 9112: HTTP/1.1](https://www.rfc-editor.org/rfc/rfc9112)
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110)
- [MDN: HTTP overview](https://developer.mozilla.org/en-US/docs/Web/HTTP/Overview)
