---
title: "HTTP/2"
linkTitle: "HTTP/2"
description: "Learn how HTTP/2 sends many requests at once over one connection with binary frames, streams and header compression, and how to read frames and HPACK yourself."
weight: 2
---

{{< part "concept" "Why HTTP/2" >}}

Pages need many resources: HTML, CSS, scripts, images. With HTTP/1.1, one connection answers **one request at a time**, so browsers open several connections and engineers invented tricks (sprites, bundling). HTTP/2 fixes this at the protocol level, while keeping the **same methods, headers and status codes**.

What changes:
- **Binary framing:** messages are split into small binary **frames**, each marked with a **stream ID**.
- **Multiplexing:** many **streams** share **one TCP connection**. Frames of different requests are interleaved, so a slow response no longer blocks others (at the HTTP level).
- **Header compression (HPACK):** headers repeat a lot (`user-agent`, cookies). HPACK sends an index into a table instead of the full text.
- **Prioritization and flow control** per stream.
- Browsers use HTTP/2 only over **TLS**. The client and server agree on it during the TLS handshake, with the **ALPN** extension (`h2`).

HTTP/2 still runs on **TCP**. One lost packet delays **all** streams. HTTP/3 solves that (next lesson).

Many streams share one connection, and their frames are interleaved.

```mermaid
flowchart LR
  A["stream 1: HEADERS, DATA"] --> M["one TCP connection: frames 1, 3, 1, 3"]
  B["stream 3: HEADERS, DATA"] --> M
```

{{< part "code" "Read frames and compressed headers" >}}

Every frame starts with a **9-byte header**: length (3 bytes), type (1), flags (1), and stream ID (4 bytes, the first bit is reserved).

```python {output=auto}
import struct

TYPES = {0: "DATA", 1: "HEADERS", 2: "PRIORITY", 3: "RST_STREAM", 4: "SETTINGS",
         5: "PUSH_PROMISE", 6: "PING", 7: "GOAWAY", 8: "WINDOW_UPDATE", 9: "CONTINUATION"}

PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"          # every client connection starts with this

def parse_frame_header(data: bytes) -> tuple[int, str, int, int]:
    length = int.from_bytes(data[:3], "big")
    frame_type, flags, stream = struct.unpack("!BBI", data[3:9])
    return length, TYPES[frame_type], flags, stream & 0x7FFFFFFF

print(PREFACE)
print(parse_frame_header(bytes.fromhex("000000040000000000")))          # an empty SETTINGS frame
print(parse_frame_header(bytes.fromhex("000008060000000000")))          # a PING with 8 bytes of data

frames = [(1, b"<html>"), (3, b"body{}"), (1, b"</html>"), (3, b"a{}")]   # (stream, data) interleaved on the wire
streams: dict[int, bytes] = {}
for stream, data in frames:
    streams[stream] = streams.get(stream, b"") + data
print(streams)
```

```text {filename="Output"}
b'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n'
(0, 'SETTINGS', 0, 0)
(8, 'PING', 0, 0)
{1: b'<html></html>', 3: b'body{}a{}'}
```

- The two requests (streams 1 and 3) were sent **interleaved**, and are put back together by stream ID.

HPACK is a compact way to write headers. This decoder handles the three kinds used in the example of RFC 7541, Appendix C.3.1:

```python {output=auto}
STATIC = {1: (":authority", ""), 2: (":method", "GET"), 3: (":method", "POST"), 4: (":path", "/"),
          5: (":path", "/index.html"), 6: (":scheme", "http"), 7: (":scheme", "https"), 8: (":status", "200")}

def decode_int(data: bytes, pos: int, prefix_bits: int) -> tuple[int, int]:
    mask = (1 << prefix_bits) - 1
    value = data[pos] & mask
    pos += 1
    if value == mask:                                    # the number continues in the next bytes
        shift = 0
        while True:
            byte = data[pos]
            pos += 1
            value += (byte & 0x7F) << shift
            shift += 7
            if not byte & 0x80:
                break
    return value, pos

def decode_headers(block: bytes) -> list[tuple[str, str]]:
    headers, pos = [], 0
    while pos < len(block):
        first = block[pos]
        if first & 0x80:                                 # indexed header field
            index, pos = decode_int(block, pos, 7)
            headers.append(STATIC[index])
        elif first & 0x40:                               # literal with incremental indexing
            index, pos = decode_int(block, pos, 6)
            length, pos = decode_int(block, pos, 7)      # (no Huffman coding in this example)
            headers.append((STATIC[index][0], block[pos:pos + length].decode()))
            pos += length
        else:
            raise NotImplementedError("other representations are not needed here")
    return headers

block = bytes.fromhex("828684410f7777772e6578616d706c652e636f6d")
print(len(block), "bytes instead of", len(":method: GET :scheme: http :path: / :authority: www.example.com"), "characters")
print(decode_headers(block))
```

```text {filename="Output"}
20 bytes instead of 63 characters
[(':method', 'GET'), (':scheme', 'http'), (':path', '/'), (':authority', 'www.example.com')]
```

{{< part "ops" "What changes in practice" >}}

- **Fewer connections:** one connection per host is enough. Do not use domain sharding or giant bundles just for HTTP/1.1.
- **Limit streams per connection.** A client that opens and resets streams very fast can overload a server. This was used in the **HTTP/2 Rapid Reset** attacks of 2023. Set `SETTINGS_MAX_CONCURRENT_STREAMS` and rate limits, and keep servers updated.
- **TCP head-of-line blocking** remains: packet loss delays every stream. On bad mobile networks HTTP/2 can be slower than expected.
- **Server push** was meant to send resources before they were requested. Major browsers have removed or disabled it. Use `103 Early Hints` or preload links instead.
- **Debugging needs tools:** the traffic is binary and encrypted. Use browser developer tools, `curl --http2 -v`, or `nghttp -v`.

```bash {norun=true}
curl -sI --http2 https://example.com | head -n 1        # "HTTP/2 200" when HTTP/2 was used
curl -v --http2 https://example.com 2>&1 | grep -i alpn # "ALPN: server accepted h2"
```

| Symptom | Likely cause | First action |
|---|---|---|
| Server falls back to HTTP/1.1 | ALPN not offered, or a proxy only speaks HTTP/1.1 | Check TLS settings and the proxy version |
| One large download slows the whole page | Flow-control window too small, or priorities ignored | Tune window sizes, check the proxy |
| Memory and CPU spikes under attack | Too many streams | Limit concurrent streams and reset rates |

{{< part "impact" "What you can do now" >}}

- Explain binary frames, streams, multiplexing and HPACK.
- Read an HTTP/2 frame header and decode simple HPACK headers.
- Know what HTTP/2 fixes, what it does not fix, and how to protect servers.

{{< callout type="exercise" title="Exercise: Build and parse HTTP/2 frames" >}}
Write `build_frame(frame_type, flags, stream_id, payload)` and `parse_frame(data)` that returns `(type_number, flags, stream_id, payload)`. Test with a PING frame (type 6) with the payload `b"12345678"` on stream 0.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import struct

def build_frame(frame_type: int, flags: int, stream_id: int, payload: bytes) -> bytes:
    return len(payload).to_bytes(3, "big") + struct.pack("!BBI", frame_type, flags, stream_id & 0x7FFFFFFF) + payload

def parse_frame(data: bytes) -> tuple[int, int, int, bytes]:
    length = int.from_bytes(data[:3], "big")
    frame_type, flags, stream = struct.unpack("!BBI", data[3:9])
    return frame_type, flags, stream & 0x7FFFFFFF, data[9:9 + length]

ping = build_frame(6, 0, 0, b"12345678")
assert ping.hex() == "000008060000000000" + b"12345678".hex()
assert parse_frame(ping) == (6, 0, 0, b"12345678")
data = build_frame(0, 1, 5, b"<html></html>")            # DATA frame, END_STREAM flag, stream 5
assert parse_frame(data) == (0, 1, 5, b"<html></html>")
assert parse_frame(build_frame(4, 0, 0, b"")) == (4, 0, 0, b"")
```

</details>

{{< quiz id="h21" q="What lets HTTP/2 answer many requests at once on one connection?" options="Streams of interleaved frames|More TCP connections|Larger packets" answer="1" explain="Frames of different streams are mixed on one connection and reassembled by stream ID." >}}

**Further reading**

- [RFC 9113: HTTP/2](https://www.rfc-editor.org/rfc/rfc9113)
- [RFC 7541: HPACK, Header Compression for HTTP/2](https://www.rfc-editor.org/rfc/rfc7541)
- [MDN: Evolution of HTTP](https://developer.mozilla.org/en-US/docs/Web/HTTP/Evolution_of_HTTP)
