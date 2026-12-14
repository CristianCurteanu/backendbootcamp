---
title: "DNS"
linkTitle: "DNS"
description: "Learn how DNS turns names into addresses, what record types and TTL mean, how a query looks on the wire, and how to debug resolution problems."
weight: 1
---

{{< part "concept" "Why DNS" >}}

People use names (`example.com`). Networks use addresses (`93.184.216.34`). **DNS** (the Domain Name System) is the global, distributed database that connects them. Almost every network action starts with a DNS lookup.

How it works:
- Names form a **tree**, read from right to left: `www.example.com` is `www` in `example` in `com`.
- Your program asks a **recursive resolver** (from your network or provider). The resolver asks the **root servers**, then the `com` servers, then the servers **responsible for** `example.com` (the *authoritative* servers), and **caches** the answer.
- Each answer has a **TTL** (time to live, in seconds): how long a cache may keep it.

Common record types:

| Type | Holds |
|---|---|
| `A` / `AAAA` | an IPv4 / IPv6 address |
| `CNAME` | an alias to another name |
| `MX` | where to send mail for the domain |
| `NS` | the name servers of the zone |
| `TXT` | free text (domain verification, SPF) |

DNS uses **UDP port 53** for small queries, and **TCP** for large answers.

A resolver walks from the root to the authoritative server and caches the answer.

```mermaid
sequenceDiagram
  participant C as Client
  participant R as Recursive resolver
  participant Root as Root server
  participant T as .com server
  participant A as Authoritative server
  C->>R: example.com?
  R->>Root: example.com?
  Root-->>R: ask the .com servers
  R->>T: example.com?
  T-->>R: ask the authoritative server
  R->>A: example.com?
  A-->>R: 93.184.216.34
  R-->>C: 93.184.216.34
```

{{< part "code" "Build a DNS query by hand" >}}

A DNS message is a 12-byte **header**, then the **question**. Names are written as length-prefixed labels: `www.example.com` becomes `3www7example3com0`. A small local DNS server (written here so the example is repeatable) answers one name.

```python {output=auto}
import socket
import struct
import threading

def encode_name(name: str) -> bytes:
    return b"".join(bytes([len(label)]) + label.encode() for label in name.split(".")) + b"\0"

def build_query(name: str, query_id: int = 0x1A2B) -> bytes:
    header = struct.pack("!HHHHHH", query_id, 0x0100, 1, 0, 0, 0)      # id, flags (recursion desired), 1 question
    return header + encode_name(name) + struct.pack("!HH", 1, 1)       # type A, class IN

query = build_query("app.example.test")
print(len(query), "bytes:", query[:12].hex(), "+", query[12:])

def fake_dns_server(sock: socket.socket) -> None:
    data, client = sock.recvfrom(512)
    query_id, _, _, _, _, _ = struct.unpack("!HHHHHH", data[:12])
    question = data[12:]
    header = struct.pack("!HHHHHH", query_id, 0x8180, 1, 1, 0, 0)       # a response, no error, 1 answer
    answer = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + bytes([10, 1, 2, 3])   # pointer to the name, A, IN, TTL 60, 4 bytes
    sock.sendto(header + question + answer, client)

server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
server.bind(("127.0.0.1", 0))
threading.Thread(target=fake_dns_server, args=(server,), daemon=True).start()

client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
client.settimeout(2)
client.sendto(query, server.getsockname())
response = client.recv(512)
answers = struct.unpack("!H", response[6:8])[0]
ttl, rdlength = struct.unpack("!IH", response[-10:-4])
address = ".".join(map(str, response[-4:]))
print("answers:", answers, "| address:", address, "| ttl:", ttl)
```

```text {filename="Output"}
34 bytes: 1a2b01000001000000000000 + b'\x03app\x07example\x04test\x00\x00\x01\x00\x01'
answers: 1 | address: 10.1.2.3 | ttl: 60
```

- The reply repeats the question, then adds the **answer**. `\xc0\x0c` is a **compression pointer**: "the name is at offset 12", so the name is not written twice.

The operating system does this for you, and checks local files first:

```python {output=auto}
import socket
from pathlib import Path

hosts_line = next(line for line in Path("/etc/nsswitch.conf").read_text().splitlines() if line.startswith("hosts:"))
print("lookup order has 'files' before 'dns':", hosts_line.index("files") < hosts_line.index("dns"))
print({info[4][0] for info in socket.getaddrinfo("localhost", None, socket.AF_INET)})
```

```text {filename="Output"}
lookup order has 'files' before 'dns': True
{'127.0.0.1'}
```

{{< part "ops" "Debugging DNS problems" >}}

- **"It is always DNS."** If a service name does not resolve, nothing works. Test resolution first.
- **TTL and caching:** after you change a record, old answers stay in caches until their TTL ends. This is what people call **propagation**. Lower the TTL **before** a planned change.
- **Negative caching:** "this name does not exist" is cached too.
- **Failure types:** `NXDOMAIN` (name does not exist), `SERVFAIL` (server problem), time-out (no answer).
- **Containers and clusters** have their own resolvers and search domains. A short name may resolve in one place and not in another.
- **Applications may cache DNS forever** (some runtimes do). After a failover, long-running programs may keep using the old address.

```bash {norun=true}
dig example.com A +short              # the address records
dig @8.8.8.8 example.com MX           # ask a specific resolver
dig +trace example.com                # follow the chain from the root servers
cat /etc/resolv.conf                  # which resolver this machine uses
```

| Symptom | Likely cause | First action |
|---|---|---|
| Works by IP, fails by name | DNS problem | `dig name`, check `/etc/resolv.conf` |
| Old address after a change | TTL and caches | Wait for the TTL, flush the cache, lower TTL before changes |
| Works on the host, fails in a container | Different resolver or search domain | Check the container's `/etc/resolv.conf` |

{{< part "impact" "What you can do now" >}}

- Explain how a name is resolved, and what record types and TTL mean.
- Build and read a DNS message with `struct`.
- Debug "works by IP, fails by name" and planned DNS changes.

{{< callout type="exercise" title="Exercise: Encode and decode DNS names" >}}
Write `encode_name(name)` (labels with length prefixes, ending with a zero byte) and `decode_name(data, offset)` that returns `(name, next_offset)` and also follows **compression pointers** (two bytes that start with `0b11`, and hold a 14-bit offset).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def encode_name(name: str) -> bytes:
    return b"".join(bytes([len(label)]) + label.encode() for label in name.split(".")) + b"\0"

def decode_name(data: bytes, offset: int) -> tuple[str, int]:
    labels: list[str] = []
    end = None                                   # where parsing continues after the name
    while True:
        length = data[offset]
        if length == 0:
            offset += 1
            break
        if length & 0xC0 == 0xC0:                # a compression pointer
            pointer = ((length & 0x3F) << 8) | data[offset + 1]
            if end is None:
                end = offset + 2
            offset = pointer
            continue
        labels.append(data[offset + 1 : offset + 1 + length].decode())
        offset += 1 + length
    return ".".join(labels), (end if end is not None else offset)

encoded = encode_name("www.example.com")
assert encoded == b"\x03www\x07example\x03com\x00"
assert decode_name(encoded, 0) == ("www.example.com", len(encoded))

message = b"\x00" * 12 + encode_name("mail.example.com") + b"\x00\x01\x00\x01" + b"\xc0\x0c"
name, after = decode_name(message, len(message) - 2)             # the pointer at the end refers to offset 12
assert name == "mail.example.com" and after == len(message)
```

</details>

{{< quiz id="dns1" q="What does the TTL of a DNS record control?" options="How long caches may keep the answer|How many hops the query takes|The record size" answer="1" explain="After the TTL expires, a cache must ask again." >}}

**Further reading**

- [RFC 1035: Domain Names, Implementation and Specification](https://www.rfc-editor.org/rfc/rfc1035)
- [RFC 1034: Domain Names, Concepts and Facilities](https://www.rfc-editor.org/rfc/rfc1034)
- [Linux man-pages: nsswitch.conf](https://man7.org/linux/man-pages/man5/nsswitch.conf.5.html)
