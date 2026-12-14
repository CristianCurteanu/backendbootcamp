---
title: "NAT"
linkTitle: "NAT"
description: "Learn how Network Address Translation lets many private machines share one public address, what it breaks, and how to build the translation table yourself."
weight: 3
---

{{< part "concept" "Why NAT exists" >}}

IPv4 has only about 4.3 billion addresses, and there are far more devices. **Network Address Translation (NAT)** lets a whole network of machines with **private** addresses share **one public address**.

A NAT device (usually the router) rewrites packets. When a private machine opens a connection to the internet, the router replaces the **source address and port** with its own public address and a **new public port**, and **remembers the mapping** in a table. When the answer comes back, it looks up the port, and rewrites the destination back to the private machine.

The most common form is **PAT** (port address translation), also called *masquerade*.

NAT has an important side effect: connections from the **outside** to a private machine have **no mapping**, so the router drops them. This blocks scanning, but it also means **you cannot reach a server behind NAT** unless you create a mapping on purpose (**port forwarding**).

The router rewrites private source addresses to its public address and remembers the mapping.

```mermaid
flowchart LR
  P["192.168.1.10:50000"] --> R["NAT router: public 203.0.113.5"] --> S["server: sees 203.0.113.5:62000"]
  S -.->|"reply"| R -.->|"table lookup"| P
```

{{< part "code" "A NAT table in 30 lines" >}}

```python {output=auto}
class Nat:
    def __init__(self, public_ip: str, first_port: int = 40000) -> None:
        self.public_ip = public_ip
        self._next_port = first_port
        self._out: dict[tuple[str, int], int] = {}        # (private ip, private port) -> public port
        self._in: dict[int, tuple[str, int]] = {}         # public port -> (private ip, private port)
        self.port_forwards: dict[int, tuple[str, int]] = {}

    def outbound(self, private_ip: str, private_port: int) -> tuple[str, int]:
        key = (private_ip, private_port)
        if key not in self._out:
            self._out[key] = self._next_port
            self._in[self._next_port] = key
            self._next_port += 1
        return self.public_ip, self._out[key]

    def inbound(self, public_port: int):
        return self.port_forwards.get(public_port) or self._in.get(public_port)

nat = Nat("203.0.113.7")
print(nat.outbound("192.168.1.10", 51000))
print(nat.outbound("192.168.1.11", 51000))              # same private port, other machine
print(nat.outbound("192.168.1.10", 51000))              # the same connection reuses its mapping

print("reply to 40000 goes to:", nat.inbound(40000))
print("unsolicited packet to 8080:", nat.inbound(8080))

nat.port_forwards[8080] = ("192.168.1.50", 80)          # port forwarding: a rule made on purpose
print("after port forward:", nat.inbound(8080))
```

```text {filename="Output"}
('203.0.113.7', 40000)
('203.0.113.7', 40001)
('203.0.113.7', 40000)
reply to 40000 goes to: ('192.168.1.10', 51000)
unsolicited packet to 8080: None
after port forward: ('192.168.1.50', 80)
```

- Two machines used the **same private port**, and got **different public ports**. This is why the table is needed.
- An unsolicited packet has no entry, so it is dropped. A port-forwarding rule creates one.

Some addresses are neither private nor public. **Carrier-grade NAT (CGNAT)** uses its own shared range, `100.64.0.0/10`:

```python {output=auto}
import ipaddress

shared = ipaddress.ip_address("100.64.0.1")
print("in the CGNAT range:", shared in ipaddress.ip_network("100.64.0.0/10"))
print("private:", shared.is_private, "| global:", shared.is_global)
print("192.168.1.10 private:", ipaddress.ip_address("192.168.1.10").is_private)
```

```text {filename="Output"}
in the CGNAT range: True
private: False | global: False
192.168.1.10 private: True
```

{{< part "ops" "What NAT changes for backend work" >}}

- **Servers need a public path.** Behind NAT, use port forwarding, a load balancer with a public address, or a tunnel.
- **Idle connections are forgotten.** NAT devices delete mappings after a **time-out** (often 30 to 300 seconds). A long-lived idle connection then breaks silently. Use **keepalive** messages, for example TCP keepalive or application heartbeats.
- **The client address you see is the NAT's address.** Many users share one address (an office, a mobile carrier). Do not treat an IP address as a person. Rate limits per IP can block whole offices.
- **Behind a proxy or load balancer,** the real client address is in a header such as `X-Forwarded-For`. Trust it only from your own proxies.
- **IPv6** has enough addresses for every device, so it does not need NAT. Firewalls then do the protection.

| Symptom | Likely cause | First action |
|---|---|---|
| Idle connection works at first, then fails | NAT time-out removed the mapping | Enable keepalive, lower the idle time |
| Many users blocked by one rate limit | They share a public address | Rate-limit by account or token as well |
| Cannot connect to a home or office server | No port forwarding | Add a rule, or use a tunnel or relay |

{{< part "impact" "What you can do now" >}}

- Explain how NAT rewrites addresses and ports, and why inbound packets are dropped.
- Build a small NAT table, and show how port forwarding adds a rule.
- Plan for NAT time-outs and for many users behind one address.

{{< callout type="exercise" title="Exercise: Make the NAT forget old mappings" >}}
Extend the `Nat` class from the lesson. Add `expire(key)` that removes the mapping for `(private_ip, private_port)` and returns whether it existed. After expiry, a reply to the old public port must be dropped, and a new connection from the same private socket must get a **new** public port.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class Nat:
    def __init__(self, public_ip: str, first_port: int = 40000) -> None:
        self.public_ip = public_ip
        self._next_port = first_port
        self._out: dict[tuple[str, int], int] = {}
        self._in: dict[int, tuple[str, int]] = {}

    def outbound(self, private_ip: str, private_port: int) -> tuple[str, int]:
        key = (private_ip, private_port)
        if key not in self._out:
            self._out[key] = self._next_port
            self._in[self._next_port] = key
            self._next_port += 1
        return self.public_ip, self._out[key]

    def inbound(self, public_port: int):
        return self._in.get(public_port)

    def expire(self, key: tuple[str, int]) -> bool:
        public_port = self._out.pop(key, None)
        if public_port is None:
            return False
        del self._in[public_port]
        return True

nat = Nat("203.0.113.7")
first = nat.outbound("10.0.0.5", 5000)
assert nat.inbound(first[1]) == ("10.0.0.5", 5000)
assert nat.expire(("10.0.0.5", 5000)) is True
assert nat.inbound(first[1]) is None
assert nat.expire(("10.0.0.5", 5000)) is False
second = nat.outbound("10.0.0.5", 5000)
assert second[1] != first[1]
```

</details>

{{< quiz id="nat1" q="What happens to an unsolicited packet from the internet to a private address?" options="The NAT drops it because it has no mapping|It reaches the machine|It is converted to IPv6" answer="1" explain="Without a table entry or a port-forwarding rule, the NAT does not know where to send it." >}}

**Further reading**

- [RFC 3022: Traditional IP Network Address Translator](https://www.rfc-editor.org/rfc/rfc3022)
- [RFC 6598: IANA-Reserved IPv4 Prefix for Shared Address Space](https://www.rfc-editor.org/rfc/rfc6598)
- [RFC 4787: NAT Behavioral Requirements for UDP](https://www.rfc-editor.org/rfc/rfc4787)
