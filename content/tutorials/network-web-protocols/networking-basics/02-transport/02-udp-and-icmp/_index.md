---
title: "UDP and ICMP"
linkTitle: "UDP and ICMP"
description: "Learn how UDP sends independent datagrams without connections, how ICMP reports network errors and powers ping, and how to build an ICMP echo packet."
weight: 2
---

{{< part "concept" "Why a second transport protocol" >}}

TCP gives reliability at a cost: a handshake, waiting for acknowledgements, and delays when packets are lost. Some uses do not want this: voice and video (a late packet is useless), DNS (one small question, one small answer), games, and modern protocols like QUIC.

**UDP** is the minimal transport protocol. It adds only **ports** and a checksum to IP:
- **No connection:** just send a **datagram** to an address and port.
- **Message boundaries are kept:** one `send` is one `recv`.
- **No guarantee:** datagrams can be lost, duplicated or reordered, and nobody tells you. If you need reliability, the application must build it.

**ICMP** is the network's **control and error** protocol. Routers and hosts use it to report problems ("destination unreachable", "time exceeded") and to answer **echo requests**, which is what `ping` sends.

UDP sends independent datagrams with no connection; ICMP reports errors about them.

```mermaid
sequenceDiagram
  participant C as Client
  participant R as Router
  participant S as Server
  C->>S: UDP datagram, no handshake
  R-->>C: ICMP message: TTL exceeded or unreachable
```

{{< part "code" "Datagrams, an error report and a real ping" >}}

UDP keeps message boundaries:

```python {output=auto}
import socket

receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
receiver.bind(("127.0.0.1", 0))
address = receiver.getsockname()

sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sender.sendto(b"first", address)
sender.sendto(b"second", address)
print(receiver.recvfrom(100)[0], receiver.recvfrom(100)[0])      # two sends, two receives
receiver.close()
sender.close()
```

```text {filename="Output"}
b'first' b'second'
```

Sending to a port where **nobody listens** makes the host answer with an ICMP error, and Python reports it as an exception:

```python {output=auto}
import socket

probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
probe.bind(("127.0.0.1", 0))
free_port = probe.getsockname()[1]
probe.close()                                       # now nothing listens on that port

client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
client.settimeout(2)
client.connect(("127.0.0.1", free_port))
client.send(b"anyone there?")
try:
    client.recv(100)
except ConnectionRefusedError:
    print("ICMP 'port unreachable' arrived as ConnectionRefusedError")
client.close()
```

```text {filename="Output"}
ICMP 'port unreachable' arrived as ConnectionRefusedError
```

A real ping uses ICMP echo request (type 8) and echo reply (type 0):

```bash {output=auto}
ping -c 1 -W 2 127.0.0.1 | grep -o '1 packets transmitted, 1 received'
```

```text {filename="Output"}
1 packets transmitted, 1 received
```

{{< part "ops" "Behavior to design for" >}}

- **UDP loses data silently.** Add sequence numbers, acknowledgements or time-outs where it matters. Or use a protocol that does it (QUIC, DNS retries).
- **Size matters.** A datagram larger than the **MTU** is fragmented, and losing one fragment loses the datagram. Keep datagrams below about 1200 bytes if you cannot control the path.
- **Firewalls often block UDP.** If a UDP service works on the same machine but not across a network, check firewall rules.
- **Do not block ICMP completely.** Path MTU discovery needs "fragmentation needed" messages. Blocking them causes the "small works, big hangs" problem.
- **`ping` works, service does not:** ICMP is fine, so the host is reachable. The problem is at the transport or application layer.

| Symptom | Likely cause | First action |
|---|---|---|
| UDP client waits forever | Packet lost, no reply | Always set a time-out, and retry |
| `ConnectionRefusedError` on UDP | The port is closed (ICMP error) | Check that the service listens on that port |
| `ping` fails, service may still work | ICMP is filtered | Test the real port with `nc`, `curl` or `ss` |
| Large UDP messages vanish | Fragmentation drops | Reduce the datagram size |

| ICMP type | Meaning |
|---|---|
| 8 / 0 | Echo request / echo reply (ping) |
| 3 | Destination unreachable (code 3 = port unreachable) |
| 11 | Time exceeded (TTL reached zero; used by `traceroute`) |

{{< part "impact" "What you can do now" >}}

- Choose between TCP and UDP for a use case.
- Use UDP sockets with time-outs, and read ICMP error effects.
- Read ICMP types, and know why not to filter all ICMP.

{{< callout type="exercise" title="Exercise: Build an ICMP echo request" >}}
An ICMP echo request is: type `8`, code `0`, checksum, identifier, sequence number, then the payload. The checksum is the Internet checksum over the whole message. Write `build_echo_request(ident, seq, payload)` and `parse_icmp(raw)` that returns `(type, code, checksum_ok, ident, seq)`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import struct

def checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\0"
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF

def build_echo_request(ident: int, seq: int, payload: bytes) -> bytes:
    without_checksum = struct.pack("!BBHHH", 8, 0, 0, ident, seq) + payload
    return struct.pack("!BBHHH", 8, 0, checksum(without_checksum), ident, seq) + payload

def parse_icmp(raw: bytes) -> tuple[int, int, bool, int, int]:
    icmp_type, code, _, ident, seq = struct.unpack("!BBHHH", raw[:8])
    return icmp_type, code, checksum(raw) == 0, ident, seq

packet = build_echo_request(0x1234, 7, b"ping data")
assert parse_icmp(packet) == (8, 0, True, 0x1234, 7)
assert packet[8:] == b"ping data"
damaged = packet[:-1] + b"X"
assert parse_icmp(damaged)[2] is False
assert parse_icmp(build_echo_request(1, 2, b"odd"))[2] is True      # odd-length payload
```

</details>

{{< quiz id="udp1" q="What happens when you send UDP datagrams?" options="Each one is delivered as a separate message, with no guarantee|They arrive as one stream|They are always acknowledged" answer="1" explain="UDP keeps message boundaries but does not guarantee delivery, order or duplicates." >}}

**Further reading**

- [RFC 768: User Datagram Protocol](https://www.rfc-editor.org/rfc/rfc768)
- [RFC 792: Internet Control Message Protocol](https://www.rfc-editor.org/rfc/rfc792)
- [Python Library: socket](https://docs.python.org/3/library/socket.html)
