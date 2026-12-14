---
title: "DHCP"
linkTitle: "DHCP"
description: "Learn how a new machine gets an address and settings automatically with DHCP, the four-step Discover, Offer, Request, Ack exchange, and how to read a packet."
weight: 2
---

{{< part "concept" "Why DHCP" >}}

A new machine on a network needs an **IP address**, a **subnet mask**, a **default gateway** (router) and a **DNS server**. Typing these on every machine is slow and error-prone. **DHCP** (Dynamic Host Configuration Protocol) gives them out **automatically**, and takes them back when they are not used.

The exchange has four steps, nicknamed **DORA**. At the start the client has no address and does not know the server, so it **broadcasts** over UDP (client port 68, server port 67):

1. **Discover:** the client asks "is there a DHCP server?"
2. **Offer:** a server proposes an address and settings.
3. **Request:** the client says "I accept this offer."
4. **Acknowledge:** the server confirms. The address is **leased** for a time.

A **lease** has a duration. The client **renews** it (at half of the lease time) so it keeps its address. Servers, in contrast, usually get **fixed** addresses.

A new device gets its address through four messages, known as DORA.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as DHCP server
  C->>S: Discover
  S-->>C: Offer
  C->>S: Request
  S-->>C: Acknowledge
```

{{< part "code" "Build and read a DHCP packet" >}}

A DHCP message is the older BOOTP layout (a 236-byte header), then a **magic cookie**, then **options** in a *code, length, value* format.

```python {output=auto}
import struct

MAGIC_COOKIE = bytes([0x63, 0x82, 0x53, 0x63])

def build_discover(mac: bytes, xid: int) -> bytes:
    fixed = struct.pack("!BBBBIHH4s4s4s4s16s64s128s",
                        1, 1, 6, 0,             # op = request, hardware type = Ethernet, hw length = 6, hops
                        xid, 0, 0x8000,         # transaction id, seconds, flags = broadcast
                        b"\0" * 4, b"\0" * 4, b"\0" * 4, b"\0" * 4,   # client, your, server, gateway addresses
                        mac + b"\0" * 10, b"", b"")
    options = bytes([53, 1, 1]) + bytes([55, 4, 1, 3, 6, 15]) + bytes([255])   # type=DISCOVER, wanted: mask, router, DNS, domain; end
    return fixed + MAGIC_COOKIE + options

packet = build_discover(bytes.fromhex("020000aabbcc"), 0xDEADBEEF)
print(len(packet), "bytes | magic cookie ok:", packet[236:240] == MAGIC_COOKIE)

def parse_options(blob: bytes) -> dict[int, bytes]:
    options, position = {}, 0
    while position < len(blob) and blob[position] != 255:
        code, length = blob[position], blob[position + 1]
        options[code] = blob[position + 2 : position + 2 + length]
        position += 2 + length
    return options

options = parse_options(packet[240:])
print("message type (1 = DISCOVER):", options[53][0], "| requested options:", list(options[55]))
```

```text {filename="Output"}
250 bytes | magic cookie ok: True
message type (1 = DISCOVER): 1 | requested options: [1, 3, 6, 15]
```

A server's **Offer** carries the settings. This builds one and decodes it:

```python {output=auto}
import ipaddress
import struct

offer_options = (bytes([53, 1, 2])                                           # type = OFFER
                 + bytes([1, 4]) + ipaddress.ip_address("255.255.255.0").packed    # subnet mask
                 + bytes([3, 4]) + ipaddress.ip_address("192.168.1.1").packed      # router
                 + bytes([6, 4]) + ipaddress.ip_address("192.168.1.2").packed      # DNS server
                 + bytes([51, 4]) + struct.pack("!I", 86400)                       # lease time in seconds
                 + bytes([255]))

def parse(blob: bytes) -> dict[int, bytes]:
    result, i = {}, 0
    while blob[i] != 255:
        result[blob[i]] = blob[i + 2 : i + 2 + blob[i + 1]]
        i += 2 + blob[i + 1]
    return result

found = parse(offer_options)
print("mask:", ipaddress.ip_address(found[1]), "| router:", ipaddress.ip_address(found[3]),
      "| dns:", ipaddress.ip_address(found[6]), "| lease:", struct.unpack("!I", found[51])[0] // 3600, "hours")
```

```text {filename="Output"}
mask: 255.255.255.0 | router: 192.168.1.1 | dns: 192.168.1.2 | lease: 24 hours
```

{{< part "ops" "Reading DHCP in practice" >}}

- **`ip addr` shows `dynamic`** for an address that came from DHCP, with the remaining lease time.
- **Address `169.254.x.x`** means the client did **not** get an answer (no server, wrong network, blocked broadcasts).
- **A rogue DHCP server** (for example a home router plugged into the office network) can give wrong settings to many machines. Switches can block it (*DHCP snooping*).
- **Use static addresses (or reservations) for servers.** A server whose address changes breaks everything that points to it.
- **Short leases** free addresses quickly but create more traffic. A pool that is **too small** runs out of addresses.

```bash {norun=true}
ip -4 addr show                        # look for "dynamic" and "valid_lft"
networkctl status                      # with systemd-networkd: the DHCP lease details
journalctl -u systemd-networkd | grep -i dhcp
```

| Symptom | Likely cause | First action |
|---|---|---|
| New machine has `169.254.x.x` | No DHCP answer | Check the DHCP server, the VLAN, the cable or Wi-Fi |
| Two machines have the same address | A static address inside the DHCP pool | Exclude static addresses from the pool |
| Machines got the wrong gateway or DNS | Rogue DHCP server | Find the server with a packet capture, enable DHCP snooping |

{{< part "impact" "What you can do now" >}}

- Explain what DHCP does, the DORA steps, and what a lease is.
- Build a DHCP Discover packet and decode the options of an Offer.
- Diagnose `169.254.x.x` addresses and rogue servers.

{{< callout type="exercise" title="Exercise: Decode a DHCP offer into readable settings" >}}
Write `describe_offer(options)` that takes the option dict (code to bytes) and returns a dict with `type` (`"DISCOVER"`, `"OFFER"`, `"REQUEST"` or `"ACK"` from option 53), `mask`, `router`, `dns` (dotted text) and `lease_hours` (option 51). Test it with an Offer that you build with the code of the lesson.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import ipaddress
import struct

TYPES = {1: "DISCOVER", 2: "OFFER", 3: "REQUEST", 5: "ACK"}

def parse_options(blob: bytes) -> dict[int, bytes]:
    result, i = {}, 0
    while i < len(blob) and blob[i] != 255:
        result[blob[i]] = blob[i + 2 : i + 2 + blob[i + 1]]
        i += 2 + blob[i + 1]
    return result

def describe_offer(options: dict[int, bytes]) -> dict:
    return {
        "type": TYPES.get(options[53][0], "OTHER"),
        "mask": str(ipaddress.ip_address(options[1])),
        "router": str(ipaddress.ip_address(options[3])),
        "dns": str(ipaddress.ip_address(options[6])),
        "lease_hours": struct.unpack("!I", options[51])[0] // 3600,
    }

blob = (bytes([53, 1, 2])
        + bytes([1, 4]) + bytes([255, 255, 255, 0])
        + bytes([3, 4]) + bytes([10, 0, 0, 1])
        + bytes([6, 4]) + bytes([10, 0, 0, 2])
        + bytes([51, 4]) + struct.pack("!I", 7200)
        + bytes([255]))
assert describe_offer(parse_options(blob)) == {
    "type": "OFFER", "mask": "255.255.255.0", "router": "10.0.0.1", "dns": "10.0.0.2", "lease_hours": 2,
}
```

</details>

{{< quiz id="dhcp1" q="In what order do the four DHCP messages come?" options="Discover, Offer, Request, Acknowledge|Request, Offer, Discover, Acknowledge|Offer, Discover, Acknowledge, Request" answer="1" explain="DORA: the client discovers, the server offers, the client requests, the server acknowledges." >}}

**Further reading**

- [RFC 2131: Dynamic Host Configuration Protocol](https://www.rfc-editor.org/rfc/rfc2131)
- [RFC 2132: DHCP Options and BOOTP Vendor Extensions](https://www.rfc-editor.org/rfc/rfc2132)
- [Linux man-pages: ip-address](https://man7.org/linux/man-pages/man8/ip-address.8.html)
