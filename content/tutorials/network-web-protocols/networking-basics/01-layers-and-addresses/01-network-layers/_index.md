---
title: "Network Layers"
linkTitle: "Network Layers"
description: "Learn why networks are built in layers, how data is wrapped in headers on the way down, and how to build and read a real IPv4 and UDP packet."
weight: 1
---

{{< part "concept" "Why networks use layers" >}}

Sending a web page needs many different jobs: turn bits into electric signals, find the next machine, find the right machine across the world, make the data arrive complete and in order, and speak the language of the web. One program doing all of this would be impossible to change.

Networks solve this with **layers**. Each layer does **one job** and offers a simple service to the layer above. Each layer **adds its own header** in front of the data when sending (**encapsulation**) and removes it when receiving.

The **TCP/IP model** has four layers (the older **OSI model** splits them into seven):

| TCP/IP layer | Job | Examples |
|---|---|---|
| Application | The language of the program | HTTP, DNS, SMTP, TLS |
| Transport | Delivery between **programs** (ports) | TCP, UDP |
| Internet | Delivery between **machines** across networks | IP, ICMP |
| Link | Delivery to the **next device** on the same network | Ethernet, Wi-Fi |

A layer only talks to the **same layer** on the other machine. It does not care how the layers below work. This is why HTTP works the same over Wi-Fi and over a cable.

Data is wrapped by each layer on the way down and unwrapped on the way up.

```mermaid
flowchart TB
  A["Application: HTTP message"] --> B["Transport: TCP segment adds ports"] --> C["Internet: IP packet adds addresses"] --> D["Link: Ethernet frame adds MAC addresses"]
```

{{< part "code" "Wrap data in headers by hand" >}}

Python's `struct` module can build real packet bytes. This builds a UDP datagram, wraps it in an IPv4 header, and then reads it back.

```python {output=auto}
import struct

def checksum(data: bytes) -> int:
    """The Internet checksum (RFC 1071): add 16-bit words, fold the carry, invert."""
    if len(data) % 2:
        data += b"\0"
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF

payload = b"hello"
udp = struct.pack("!HHHH", 5000, 53, 8 + len(payload), 0) + payload      # source port, dest port, length, checksum

header = struct.pack("!BBHHHBBH4s4s",
                     0x45, 0, 20 + len(udp), 0x1234, 0,                   # version+IHL, tos, total length, id, flags
                     64, 17, 0,                                           # ttl, protocol (17 = UDP), checksum (0 for now)
                     bytes([192, 168, 0, 10]), bytes([192, 168, 0, 1]))   # source and destination address
header = header[:10] + struct.pack("!H", checksum(header)) + header[12:]
packet = header + udp

print(len(packet), "bytes =", len(header), "IP header +", len(udp), "UDP datagram")
version_ihl, _, total, _, _, ttl, protocol, _, src, dst = struct.unpack("!BBHHHBBH4s4s", packet[:20])
print("version", version_ihl >> 4, "| header length", (version_ihl & 0xF) * 4, "| ttl", ttl, "| protocol", protocol)
print("from", ".".join(map(str, src)), "to", ".".join(map(str, dst)))
print("header checksum is valid:", checksum(packet[:20]) == 0)
print("payload:", packet[20 + 8:])
```

```text {filename="Output"}
33 bytes = 20 IP header + 13 UDP datagram
version 4 | header length 20 | ttl 64 | protocol 17
from 192.168.0.10 to 192.168.0.1
header checksum is valid: True
payload: b'hello'
```

- The IP header comes first (20 bytes), then the UDP header (8 bytes), then your data.
- `!` means **network byte order** (big-endian): the most significant byte comes first on the wire.
- A receiver recomputes the checksum over the header. A result of `0` means the header is not damaged.

Protocol numbers are names for the next layer up:

```python {output=auto}
import socket

print({name: socket.getprotobyname(name) for name in ("icmp", "tcp", "udp")})
```

```text {filename="Output"}
{'icmp': 1, 'tcp': 6, 'udp': 17}
```

{{< part "ops" "Layers in daily debugging" >}}

When something does not work, **go layer by layer**, from the bottom: Is the cable or Wi-Fi up (link)? Does the machine have an address and a route (internet)? Can the port be reached (transport)? Does the program answer correctly (application)?

- **MTU:** a link can carry only a limited packet size, usually **1500 bytes** on Ethernet. Larger IP packets are split (**fragmented**) or dropped. A classic symptom: small requests work, big ones hang, often over VPNs or tunnels that lower the MTU.
- **TTL:** each router lowers the **time to live** by one. At zero, the packet is dropped. This stops loops, and it is how `traceroute` works.

```python {output=auto}
import struct
from pathlib import Path

def checksum(data: bytes) -> int:
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF

print("loopback MTU:", int(Path("/sys/class/net/lo/mtu").read_text()) >= 1500)
known = bytes.fromhex("4500 0073 0000 4000 4011 b861 c0a8 0001 c0a8 00c7".replace(" ", ""))
print("a documented header is valid:", checksum(known) == 0)
```

```text {filename="Output"}
loopback MTU: True
a documented header is valid: True
```

The second line uses the example header from the IPv4 article on Wikipedia, so you can compare your own code with a published value.

| Symptom | Likely cause | First action |
|---|---|---|
| Small requests work, large ones hang | MTU problem (VPN, tunnel) | Test with `ping -M do -s 1400 host` and lower the MTU |
| "Network unreachable" | No route or no address | `ip addr`, `ip route` |
| Connection refused | Nothing listens on that port | Check the service and the port (`ss -ltn`) |

{{< part "impact" "What you can do now" >}}

- Name the four TCP/IP layers and the job of each.
- Explain encapsulation by building and reading a real IPv4 + UDP packet.
- Debug a network problem layer by layer, and recognize MTU and TTL effects.

{{< callout type="exercise" title="Exercise: Parse an IPv4 header" >}}
Write `parse_ipv4_header(raw)` that returns a dict with `version`, `header_length`, `ttl`, `protocol`, `src`, `dst` (as dotted text) and `checksum_ok` (True when the header checksum is valid). Test it with the header from the lesson.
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

def parse_ipv4_header(raw: bytes) -> dict:
    version_ihl, _, _, _, _, ttl, protocol, _, src, dst = struct.unpack("!BBHHHBBH4s4s", raw[:20])
    length = (version_ihl & 0xF) * 4
    return {
        "version": version_ihl >> 4,
        "header_length": length,
        "ttl": ttl,
        "protocol": protocol,
        "src": ".".join(map(str, src)),
        "dst": ".".join(map(str, dst)),
        "checksum_ok": checksum(raw[:length]) == 0,
    }

good = bytes.fromhex("4500 0073 0000 4000 4011 b861 c0a8 0001 c0a8 00c7".replace(" ", ""))
info = parse_ipv4_header(good)
assert info == {"version": 4, "header_length": 20, "ttl": 64, "protocol": 17,
                "src": "192.168.0.1", "dst": "192.168.0.199", "checksum_ok": True}
damaged = good[:8] + b"\x3f" + good[9:]                 # change the ttl byte
assert parse_ipv4_header(damaged)["checksum_ok"] is False
```

</details>

{{< quiz id="lay1" q="What does a layer add when data goes down the stack?" options="Its own header|A copy of the data|Encryption only" answer="1" explain="Each layer wraps the data with a header (encapsulation). The receiver removes the headers layer by layer." >}}

**Further reading**

- [RFC 1122: Requirements for Internet Hosts, Communication Layers](https://www.rfc-editor.org/rfc/rfc1122)
- [RFC 791: Internet Protocol](https://www.rfc-editor.org/rfc/rfc791)
- [RFC 1071: Computing the Internet Checksum](https://www.rfc-editor.org/rfc/rfc1071)
