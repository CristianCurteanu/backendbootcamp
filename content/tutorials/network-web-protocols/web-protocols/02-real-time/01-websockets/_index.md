---
title: "WebSockets"
linkTitle: "WebSockets"
description: "Learn how a normal HTTP request becomes a two-way WebSocket connection, how frames and masking work, and how to build a small client and server."
weight: 1
---

{{< part "concept" "Why WebSockets" >}}

HTTP is **request and response**: the client always starts. For chat, live prices, games or collaboration, the **server must send data at any time**, and both sides send many small messages. Polling (asking again and again) wastes time and resources.

A **WebSocket** is a **long-lived, two-way connection** over TCP. It starts as an ordinary HTTP request with an **Upgrade**. If the server agrees (status **101 Switching Protocols**), the connection stops speaking HTTP, and both sides send **frames**.

The handshake proves that the server understands WebSockets: the client sends a random `Sec-WebSocket-Key`; the server answers with `Sec-WebSocket-Accept`, which is the **SHA-1 hash of the key plus a fixed GUID**, in Base64.

A frame has a small header: the **FIN** bit, an **opcode** (`1` text, `2` binary, `8` close, `9` ping, `10` pong), a **MASK** bit, a **length** and the payload. Frames **from the client** must be **masked** with a random 4-byte key. Frames from the server are not.

An HTTP request upgrades the connection; then both sides send frames.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: GET with Upgrade: websocket
  S-->>C: 101 Switching Protocols
  C->>S: frame
  S->>C: frame
  S->>C: frame
```

{{< part "code" "Handshake and frames" >}}

```python {output=auto}
import base64
import hashlib
import struct

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

def accept_key(client_key: str) -> str:
    return base64.b64encode(hashlib.sha1((client_key + GUID).encode()).digest()).decode()

print(accept_key("dGhlIHNhbXBsZSBub25jZQ=="))               # the example from RFC 6455

def build_frame(payload: bytes, opcode: int = 1, mask_key: bytes | None = None) -> bytes:
    header = bytes([0x80 | opcode])                          # FIN + opcode
    mask_bit = 0x80 if mask_key else 0
    length = len(payload)
    if length < 126:
        header += bytes([mask_bit | length])
    elif length < 65536:
        header += bytes([mask_bit | 126]) + struct.pack("!H", length)
    else:
        header += bytes([mask_bit | 127]) + struct.pack("!Q", length)
    if mask_key:
        payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        header += mask_key
    return header + payload

masked = build_frame(b"Hello", mask_key=bytes.fromhex("37fa213d"))
print(masked.hex(" "))                                       # RFC 6455: 81 85 37 fa 21 3d 7f 9f 4d 51 58
print(len(build_frame(b"x" * 200)), "bytes for a 200-byte message (4 bytes of header)")
```

```text {filename="Output"}
s3pPLMBiTxaQ9kYGzzhZRbK+xOo=
81 85 37 fa 21 3d 7f 9f 4d 51 58
204 bytes for a 200-byte message (4 bytes of header)
```

A tiny server and client talk over a real socket:

```python {output=auto}
import base64
import hashlib
import socket
import threading

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

def accept_key(client_key: str) -> str:
    return base64.b64encode(hashlib.sha1((client_key + GUID).encode()).digest()).decode()

def build_frame(payload: bytes, mask_key: bytes | None = None) -> bytes:        # short messages only (< 126 bytes)
    if mask_key:
        payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        return bytes([0x81, 0x80 | len(payload)]) + mask_key + payload
    return bytes([0x81, len(payload)]) + payload

def read_frame(conn: socket.socket) -> bytes:
    first, second = conn.recv(2)
    length = second & 0x7F
    masked = bool(second & 0x80)
    key = conn.recv(4) if masked else b""
    payload = conn.recv(length)
    return bytes(b ^ key[i % 4] for i, b in enumerate(payload)) if masked else payload

def server(listener: socket.socket) -> None:
    conn, _ = listener.accept()
    request = conn.recv(4096).decode()
    client_key = next(line.split(": ")[1] for line in request.split("\r\n") if line.lower().startswith("sec-websocket-key"))
    conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                  f"Sec-WebSocket-Accept: {accept_key(client_key)}\r\n\r\n").encode())
    conn.sendall(build_frame(b"echo: " + read_frame(conn)))          # the server's frame is not masked
    conn.close()

listener = socket.socket()
listener.bind(("127.0.0.1", 0))
listener.listen()
threading.Thread(target=server, args=(listener,), daemon=True).start()

client = socket.create_connection(listener.getsockname(), timeout=5)
key = base64.b64encode(b"0123456789abcdef").decode()
client.sendall((f"GET /chat HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
reply = client.recv(4096).decode()
print(reply.splitlines()[0], "| key accepted:", accept_key(key) in reply)
client.sendall(build_frame(b"hello", mask_key=b"\x01\x02\x03\x04"))
print(read_frame(client))
client.close()
```

```text {filename="Output"}
HTTP/1.1 101 Switching Protocols | key accepted: True
b'echo: hello'
```

{{< part "ops" "Running WebSockets safely" >}}

- **Idle connections get closed** by proxies and load balancers (often after 60 seconds). Send **ping/pong** frames or application heartbeats.
- **Check the `Origin` header** during the handshake. Without it, a malicious web page can open a WebSocket to your server using the visitor's cookies (**cross-site WebSocket hijacking**).
- **Authenticate at the handshake** (a cookie or a short-lived token). Avoid long-lived tokens in the URL, because URLs end up in logs.
- **Use `wss://`** (WebSocket over TLS). Plain `ws://` is readable and is often blocked by proxies.
- **Plan for scale:** each connection holds a socket and memory. Check file descriptor limits, and use a message bus to reach users that are connected to other servers.
- **Set limits:** maximum message size, messages per second, and total connections per user.
- **Reconnect with backoff:** connections will break. Clients should reconnect after a growing, random delay.

| Symptom | Likely cause | First action |
|---|---|---|
| Connections drop after about a minute | Proxy idle time-out | Send pings, raise the proxy time-out |
| `400` or `426` on connect | A proxy does not pass `Upgrade` headers | Configure the proxy for WebSockets |
| Server runs out of memory with many users | Large buffers per connection | Limit message sizes, lower the buffers |

{{< part "impact" "What you can do now" >}}

- Explain the upgrade handshake and how the accept key is computed.
- Build and parse WebSocket frames, including masking and extended lengths.
- Secure and scale a WebSocket service: origin checks, heartbeats, limits and reconnects.

{{< callout type="exercise" title="Exercise: Parse a WebSocket frame" >}}
Write `parse_frame(data)` that returns `(fin, opcode, payload)`. It must handle **masked** frames (client to server), and the 16-bit **extended length** (length code 126). Test it with the masked example from RFC 6455 and with a 200-byte unmasked frame.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import struct

def parse_frame(data: bytes) -> tuple[bool, int, bytes]:
    fin = bool(data[0] & 0x80)
    opcode = data[0] & 0x0F
    masked = bool(data[1] & 0x80)
    length = data[1] & 0x7F
    pos = 2
    if length == 126:
        length = struct.unpack("!H", data[pos:pos + 2])[0]
        pos += 2
    elif length == 127:
        length = struct.unpack("!Q", data[pos:pos + 8])[0]
        pos += 8
    key = b""
    if masked:
        key, pos = data[pos:pos + 4], pos + 4
    payload = data[pos:pos + length]
    if masked:
        payload = bytes(b ^ key[i % 4] for i, b in enumerate(payload))
    return fin, opcode, payload

rfc_example = bytes.fromhex("81 85 37 fa 21 3d 7f 9f 4d 51 58".replace(" ", ""))
assert parse_frame(rfc_example) == (True, 1, b"Hello")

long_frame = bytes([0x81, 126]) + struct.pack("!H", 200) + b"a" * 200
assert parse_frame(long_frame) == (True, 1, b"a" * 200)
close = bytes([0x88, 0x00])
assert parse_frame(close) == (True, 8, b"")
```

</details>

{{< quiz id="ws1" q="What status code does the server send to accept a WebSocket upgrade?" options="101 Switching Protocols|200 OK|301 Moved Permanently" answer="1" explain="101 means that the connection now speaks another protocol." >}}

**Further reading**

- [RFC 6455: The WebSocket Protocol](https://www.rfc-editor.org/rfc/rfc6455)
- [MDN: WebSockets API](https://developer.mozilla.org/en-US/docs/Web/API/WebSockets_API)
- [OWASP: WebSocket Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html)
