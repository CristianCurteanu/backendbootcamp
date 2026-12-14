---
title: "CoAP"
linkTitle: "CoAP"
description: "Learn how CoAP gives small devices a REST-like protocol over UDP with a four-byte header, compact options and optional reliability, and build messages by hand."
weight: 2
---

{{< part "concept" "Why CoAP" >}}

**CoAP** (Constrained Application Protocol) is "HTTP for tiny devices": the same ideas (**GET, POST, PUT, DELETE** on **resources** that have URIs, and response codes like `2.05 Content` and `4.04 Not Found`), but made for devices with little memory, power and bandwidth, so it runs over **UDP** and has a very small binary format. It maps to HTTP, so a proxy can connect a CoAP device to the web.

Key points:
- **Four-byte header:** version (2 bits), **type** (2 bits), token length (4 bits), a **code** (class.detail, like `0.01` for GET), and a 16-bit **message ID**.
- **Types:** `CON` confirmable (needs an `ACK`, resent if lost), `NON` non-confirmable (fire and forget), `ACK`, and `RST`.
- A **token** (0 to 8 bytes) matches a response to its request, also when the response comes later.
- **Options** carry the path and other data. Each option stores a **delta** (the difference to the previous option number) and a length, so common options take only one byte of overhead. `Uri-Path` is option 11, `Content-Format` is 12, `Uri-Query` is 15.
- After the options comes the marker byte `0xFF`, then the **payload**.
- **Observe** (RFC 7641) lets a client subscribe to a resource and get a new response when it changes, which is similar to a push.

UDP has no reliability of its own. CoAP adds it only for `CON` messages: the sender resends with a growing time-out until an `ACK` arrives.

A confirmable request is answered with an ACK, and it is resent if no answer arrives.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Device
  C->>S: CON GET /temp, id 0x1234, token 71
  Note over C: no answer, so resend with a longer time-out
  C->>S: CON GET /temp, id 0x1234
  S-->>C: ACK 2.05 Content, id 0x1234, token 71, payload 21.5
```

{{< part "code" "Build, send and parse a CoAP message" >}}

### Encode and parse CoAP messages

CoAP messages have a four-byte header, a token and delta-encoded options.

```python {output=auto}
import socket
import struct
import threading

CON, NON, ACK, RST = 0, 1, 2, 3
URI_PATH, CONTENT_FORMAT = 11, 12

def encode_option(delta: int, value: bytes) -> bytes:
    def part(number: int) -> tuple[int, bytes]:
        if number < 13:
            return number, b""
        if number < 269:
            return 13, bytes([number - 13])
        return 14, struct.pack("!H", number - 269)
    delta_nibble, delta_extra = part(delta)
    length_nibble, length_extra = part(len(value))
    return bytes([(delta_nibble << 4) | length_nibble]) + delta_extra + length_extra + value

def build(message_type: int, code: int, message_id: int, token: bytes, options: list[tuple[int, bytes]], payload: bytes = b"") -> bytes:
    data = bytes([(1 << 6) | (message_type << 4) | len(token), code]) + struct.pack("!H", message_id) + token
    previous = 0
    for number, value in sorted(options):
        data += encode_option(number - previous, value)
        previous = number
    return data + (b"\xff" + payload if payload else b"")

def parse(data: bytes) -> dict:
    first, code, message_id = struct.unpack("!BBH", data[:4])
    token_length = first & 0x0F
    token = data[4:4 + token_length]
    position, number, path, payload = 4 + token_length, 0, [], b""
    while position < len(data):
        if data[position] == 0xFF:
            payload = data[position + 1:]
            break
        delta, length = data[position] >> 4, data[position] & 0x0F
        position += 1
        if delta == 13:
            delta, position = data[position] + 13, position + 1
        elif delta == 14:
            delta, position = struct.unpack("!H", data[position:position + 2])[0] + 269, position + 2
        if length == 13:
            length, position = data[position] + 13, position + 1
        elif length == 14:
            length, position = struct.unpack("!H", data[position:position + 2])[0] + 269, position + 2
        number += delta
        if number == URI_PATH:
            path.append(data[position:position + length].decode())
        position += length
    return {"type": ["CON", "NON", "ACK", "RST"][(first >> 4) & 3], "code": f"{code >> 5}.{code & 31:02d}",
            "id": message_id, "token": token.hex(), "path": "/" + "/".join(path), "payload": payload}

```

### A server and a request

A UDP server answers a confirmable GET with an acknowledgment that carries the data.

```python {cont=true}
request = build(CON, 0x01, 0x1234, b"\x71", [(URI_PATH, b"temp")])          # GET /temp
print("request :", request.hex(" "))
print("parsed  :", parse(request))

server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
server.bind(("127.0.0.1", 0))

def serve() -> None:
    data, client = server.recvfrom(1500)
    asked = parse(data)
    code = 0x45 if asked["path"] == "/temp" else 0x84                      # 2.05 Content, or 4.04 Not Found
    body = b"21.5" if code == 0x45 else b""
    reply = build(ACK, code, int(asked["id"]), bytes.fromhex(asked["token"]), [(CONTENT_FORMAT, b"")] if body else [], body)   # a piggybacked response
    server.sendto(reply, client)

threading.Thread(target=serve, daemon=True).start()
client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
client.settimeout(5)
client.sendto(request, server.getsockname())
reply, _ = client.recvfrom(1500)
print("response:", reply.hex(" "))
print("parsed  :", parse(reply))
```

```text {filename="Output"}
request : 41 01 12 34 71 b4 74 65 6d 70
parsed  : {'type': 'CON', 'code': '0.01', 'id': 4660, 'token': '71', 'path': '/temp', 'payload': b''}
response: 61 45 12 34 71 c0 ff 32 31 2e 35
parsed  : {'type': 'ACK', 'code': '2.05', 'id': 4660, 'token': '71', 'path': '/', 'payload': b'21.5'}
```

- The request is **10 bytes**: 4 header bytes, 1 token byte, 1 option byte (`b4` means option delta 11, length 4) and 4 bytes for `temp`.
- The `ACK` came with the same **message ID** and **token**, and carried the answer (a *piggybacked* response). Code `2.05` is `0x45`: class 2, detail 5.

{{< part "ops" "Using CoAP" >}}

- **Secure it with DTLS** (`coaps://`, port 5684) or **OSCORE** (end-to-end protection of messages). Plain CoAP on port 5683 has no encryption.
- **UDP can be abused for amplification.** Do not let unauthenticated clients trigger big responses to spoofed addresses. Use token validation and limit the sizes.
- **Keep messages small.** They should fit in one datagram, without IP fragmentation (about 1152 bytes of payload is the recommended maximum). For larger data use block-wise transfer (RFC 7959).
- **Use CON only when you need it.** Retransmissions use up battery. For frequent readings use NON, or Observe.
- **Gateways to HTTP:** a CoAP-HTTP proxy lets web apps read device resources. Check the mapping of codes (`2.05` to `200`, `4.04` to `404`).
- **NAT and sleeping devices:** a NAT mapping for UDP expires. Devices that sleep need a plan (a proxy or a mailbox service) so that the server can reach them.

| Symptom | Likely cause | First action |
|---|---|---|
| Requests time out | UDP blocked, or a wrong port | Test with `coap-client`, check the firewall |
| The same reading arrives twice | A `CON` was retransmitted because an `ACK` was lost | Deduplicate by message ID and token |
| Large responses fail | Message exceeds the path MTU | Use block-wise transfer |

{{< part "impact" "What you can do now" >}}

- Explain CoAP's message types, tokens, options and response codes, and compare it with HTTP and MQTT.
- Encode and decode a CoAP message, including options with deltas.
- Choose between CON and NON, and protect CoAP with DTLS or OSCORE.

{{< callout type="exercise" title="Exercise: Parse a CoAP response" >}}
Write `parse_response(data)` that returns `(code_text, content_format, payload)`. `code_text` looks like `"2.05"`. `content_format` is the number in option 12 (an empty value means 0), or `None` if the option is absent. Test it with a 2.05 response that has an empty Content-Format option and the payload `21.5`, with one that has Content-Format 50 and the payload `{}`, and with a 4.04 response that has no options.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def parse_response(data: bytes) -> tuple[str, int | None, bytes]:
    code = data[1]
    token_length = data[0] & 0x0F
    position, number, content_format, payload = 4 + token_length, 0, None, b""
    while position < len(data):
        if data[position] == 0xFF:
            payload = data[position + 1:]
            break
        delta, length = data[position] >> 4, data[position] & 0x0F
        if delta > 12 or length > 12:
            raise ValueError("extended options are not handled here")
        position += 1
        number += delta
        if number == 12:
            content_format = int.from_bytes(data[position:position + length], "big")
        position += length
    return f"{code >> 5}.{code & 31:02d}", content_format, payload

# 0x61 = version 1, type ACK, token length 1; 0x45 = code 2.05; message id 0x1234; token 0x71
assert parse_response(bytes.fromhex("6145123471c0ff32312e35")) == ("2.05", 0, b"21.5")
assert parse_response(bytes.fromhex("6145123471c132ff7b7d")) == ("2.05", 50, b"{}")
assert parse_response(bytes.fromhex("6184123471")) == ("4.04", None, b"")
```

</details>

{{< quiz id="coap1" q="Which CoAP message type is retransmitted until an ACK arrives?" options="CON, confirmable|NON, non-confirmable|RST, reset" answer="0" explain="A confirmable message is resent with a growing time-out until the receiver sends an ACK." >}}

**Further reading**

- [RFC 7252: The Constrained Application Protocol (CoAP)](https://www.rfc-editor.org/rfc/rfc7252)
- [RFC 7641: Observing Resources in CoAP](https://www.rfc-editor.org/rfc/rfc7641)
- [CoAP technology overview (coap.space)](https://coap.space/)
