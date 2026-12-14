---
title: "HTTP/3 and QUIC"
linkTitle: "HTTP/3 and QUIC"
description: "Learn how QUIC runs on UDP with built-in encryption and independent streams, why HTTP/3 removes TCP head-of-line blocking, and how clients find HTTP/3."
weight: 3
---

{{< part "concept" "Why a new transport" >}}

HTTP/2 multiplexes streams on one **TCP** connection. But TCP delivers bytes **in order**, so one lost packet stops **all** streams until it is resent. Changing TCP is hard, because routers, firewalls and operating systems all depend on how it behaves.

**QUIC** solves this by building a new transport **on top of UDP** (which everything already allows), and **HTTP/3** is HTTP carried over QUIC. Main ideas:
- **Independent streams:** a lost packet delays **only its own stream**.
- **Built-in encryption:** QUIC includes **TLS 1.3**. Almost everything, including most of the header, is encrypted.
- **Fast setup:** transport and encryption are set up together in **one round trip** (or zero, for a returning client: **0-RTT**).
- **Connection IDs:** a connection is identified by an ID, not by the IP address and port. So it can **survive a network change**, for example from Wi-Fi to mobile data.
- **QPACK** compresses headers (a variant of HPACK that works when streams arrive out of order).

Clients first connect with HTTP/2 or HTTP/1.1, and learn that **HTTP/3 is available** from the `Alt-Svc` response header: `Alt-Svc: h3=":443"; ma=86400`.

HTTP/3 puts independent streams on QUIC, over UDP.

```mermaid
flowchart TB
  subgraph H2["HTTP/2"]
    direction TB
    h2a["HTTP/2"] --> h2b["TLS"] --> h2c["TCP"] --> h2d["IP"]
  end
  subgraph H3["HTTP/3"]
    direction TB
    h3a["HTTP/3"] --> h3b["QUIC with TLS 1.3"] --> h3c["UDP"] --> h3d["IP"]
  end
```

{{< part "code" "Variable-length integers and packet types" >}}

QUIC writes integers in 1, 2, 4 or 8 bytes. The **first two bits** tell the length. This is used everywhere in QUIC and HTTP/3. The test values are from RFC 9000, Appendix A.1.

```python {output=auto}
def encode_varint(value: int) -> bytes:
    for prefix, size in ((0b00, 1), (0b01, 2), (0b10, 4), (0b11, 8)):
        if value < (1 << (8 * size - 2)):
            raw = value.to_bytes(size, "big")
            return bytes([raw[0] | (prefix << 6)]) + raw[1:]
    raise ValueError("value too large")

def decode_varint(data: bytes, offset: int = 0) -> tuple[int, int]:
    size = 1 << (data[offset] >> 6)
    value = data[offset] & 0x3F
    for byte in data[offset + 1 : offset + size]:
        value = (value << 8) | byte
    return value, offset + size

for text in ("c2197c5eff14e88c", "9d7f3e7d", "7bbd", "25"):
    print(text, "->", decode_varint(bytes.fromhex(text))[0])
print(encode_varint(37).hex(), encode_varint(15293).hex(), encode_varint(494878333).hex())

def describe_first_byte(first: int) -> str:
    if first & 0x80 == 0:
        return "short header (1-RTT data packet)"
    kind = {0: "Initial", 1: "0-RTT", 2: "Handshake", 3: "Retry"}[(first >> 4) & 0b11]
    return f"long header, {kind}"

print([describe_first_byte(b) for b in (0xC3, 0xD1, 0xE5, 0x41)])
```

```text {filename="Output"}
c2197c5eff14e88c -> 151288809941952652
9d7f3e7d -> 494878333
7bbd -> 15293
25 -> 37
25 7bbd 9d7f3e7d
['long header, Initial', 'long header, 0-RTT', 'long header, Handshake', 'short header (1-RTT data packet)']
```

The `Alt-Svc` header advertises HTTP/3:

```python {output=auto}
def parse_alt_svc(value: str) -> list[dict]:
    services = []
    for entry in value.split(","):
        parts = [p.strip() for p in entry.split(";")]
        protocol, _, authority = parts[0].partition("=")
        info = {"protocol": protocol, "authority": authority.strip('"'), "max_age": 86400}
        for param in parts[1:]:
            key, _, val = param.partition("=")
            if key == "ma":
                info["max_age"] = int(val)
        services.append(info)
    return services

print(parse_alt_svc('h3=":443"; ma=3600, h2=":443"; ma=3600'))
```

```text {filename="Output"}
[{'protocol': 'h3', 'authority': ':443', 'max_age': 3600}, {'protocol': 'h2', 'authority': ':443', 'max_age': 3600}]
```

{{< part "ops" "Running HTTP/3" >}}

- **UDP must be allowed.** Many firewalls and corporate networks block or limit UDP 443. Clients **fall back** to HTTP/2 automatically, so keep HTTP/2 enabled.
- **Load balancers and CDNs** must support QUIC. Check their documentation. A load balancer that spreads UDP packets by address can break connection IDs.
- **CPU cost:** QUIC runs in user space and encrypts everything, so it can use more CPU than TCP with hardware offload.
- **Debugging is harder:** packets are encrypted. Use the server's logs, `qlog` traces, and browser developer tools (protocol column). Tools like `curl` need a build with HTTP/3 support.
- **0-RTT data can be replayed.** Only allow safe (idempotent) requests in 0-RTT.

```bash {norun=true}
curl --http3 -sI https://example.com | head -n 1       # needs a curl build with HTTP/3 support
curl -sI https://example.com | grep -i alt-svc         # does the server advertise h3?
```

| Symptom | Likely cause | First action |
|---|---|---|
| Clients never use HTTP/3 | UDP 443 blocked, or no `Alt-Svc` header | Open UDP 443, send `Alt-Svc` |
| HTTP/3 breaks behind a load balancer | Not QUIC aware | Use QUIC-aware load balancing |
| Cannot read the traffic in a packet capture | QUIC is encrypted | Use qlog or the key log file |

{{< part "impact" "What you can do now" >}}

- Explain what QUIC adds over TCP: independent streams, built-in TLS, connection IDs.
- Encode and decode QUIC variable-length integers, and read the packet type bits.
- Plan an HTTP/3 rollout with a safe fallback to HTTP/2.

{{< callout type="exercise" title="Exercise: Round-trip QUIC integers" >}}
Write `encode_varint` and `decode_varint(data, offset)` (returns the value and the next offset). Check the four RFC 9000 values, and show that decoding two numbers one after the other from one byte string works.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def encode_varint(value: int) -> bytes:
    for prefix, size in ((0b00, 1), (0b01, 2), (0b10, 4), (0b11, 8)):
        if value < (1 << (8 * size - 2)):
            raw = value.to_bytes(size, "big")
            return bytes([raw[0] | (prefix << 6)]) + raw[1:]
    raise ValueError("value too large")

def decode_varint(data: bytes, offset: int = 0) -> tuple[int, int]:
    size = 1 << (data[offset] >> 6)
    value = data[offset] & 0x3F
    for byte in data[offset + 1 : offset + size]:
        value = (value << 8) | byte
    return value, offset + size

assert decode_varint(bytes.fromhex("c2197c5eff14e88c"))[0] == 151_288_809_941_952_652
assert decode_varint(bytes.fromhex("9d7f3e7d"))[0] == 494_878_333
assert decode_varint(bytes.fromhex("7bbd"))[0] == 15_293
assert decode_varint(bytes.fromhex("25"))[0] == 37
assert decode_varint(bytes.fromhex("4025"))[0] == 37               # a non-minimal encoding is allowed
for value in (0, 63, 64, 16_383, 16_384, 2 ** 30 - 1, 2 ** 30, 2 ** 62 - 1):
    assert decode_varint(encode_varint(value))[0] == value
stream = encode_varint(37) + encode_varint(15_293)
first, position = decode_varint(stream)
second, end = decode_varint(stream, position)
assert (first, second, end) == (37, 15_293, len(stream))
```

</details>

{{< quiz id="h31" q="Why can HTTP/3 avoid TCP head-of-line blocking?" options="Each QUIC stream is independent, over UDP|It uses larger packets|It skips encryption" answer="1" explain="A lost packet only delays the stream it belongs to." >}}

**Further reading**

- [RFC 9000: QUIC, A UDP-Based Multiplexed and Secure Transport](https://www.rfc-editor.org/rfc/rfc9000)
- [RFC 9114: HTTP/3](https://www.rfc-editor.org/rfc/rfc9114)
- [RFC 9204: QPACK, Field Compression for HTTP/3](https://www.rfc-editor.org/rfc/rfc9204)
