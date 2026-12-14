---
title: "IP Addressing and Subnetting"
linkTitle: "IP Addressing and Subnetting"
description: "Learn how IPv4 and IPv6 addresses and CIDR prefixes work, how to split a network into subnets, and which address ranges are private or special."
weight: 2
---

{{< part "concept" "Why addresses are split into a network part and a host part" >}}

An **IPv4 address** is 32 bits, written as four numbers: `192.168.10.77`. An **IPv6 address** is 128 bits, written in hexadecimal: `2001:db8::1`.

Every address has two parts: a **network part** (which network) and a **host part** (which machine in it). A **prefix length** tells how many bits belong to the network. This notation is **CIDR**: `192.168.10.0/24` means the first 24 bits are the network, and the last 8 bits are the host. The same idea as a **subnet mask**: `/24` is `255.255.255.0`.

Why it matters: a router only needs to know **networks**, not every machine. And a machine can tell if a destination is **on its own network** (send directly) or **elsewhere** (send to the gateway).

A `/24` has 2⁸ = 256 addresses. Two are reserved: the **network address** (all host bits 0) and the **broadcast address** (all host bits 1). So 254 are usable.

A subnet mask splits an address into the network part and the host part.

```mermaid
flowchart LR
  A["192.168.1.130/26"] --> N["network: 192.168.1.128"]
  A --> H["host: 2"]
  N --> R["range 128 to 191, broadcast 191"]
```

{{< part "code" "Explore networks with ipaddress" >}}

```python {output=auto}
import ipaddress

net = ipaddress.ip_network("192.168.10.0/24")
print(net.netmask, net.num_addresses, net.network_address, net.broadcast_address)

hosts = list(net.hosts())
print(hosts[0], hosts[-1], len(hosts))
print(ipaddress.ip_address("192.168.10.77") in net, ipaddress.ip_address("192.168.11.5") in net)

print(list(net.subnets(new_prefix=26)))          # split into four /26 networks
print(net.supernet(new_prefix=23))               # join with its neighbor

v6 = ipaddress.ip_network("2001:db8::/32")       # a documentation-only prefix
print(v6.num_addresses == 2 ** 96, ipaddress.ip_address("2001:db8::1").exploded)

interface = ipaddress.ip_interface("10.0.5.20/22")
print(interface.network, interface.ip)
```

```text {filename="Output"}
255.255.255.0 256 192.168.10.0 192.168.10.255
192.168.10.1 192.168.10.254 254
True False
[IPv4Network('192.168.10.0/26'), IPv4Network('192.168.10.64/26'), IPv4Network('192.168.10.128/26'), IPv4Network('192.168.10.192/26')]
192.168.10.0/23
True 2001:0db8:0000:0000:0000:0000:0000:0001
10.0.4.0/22 10.0.5.20
```

Special ranges you must know:

```python {output=auto}
import ipaddress

for text in ("10.1.2.3", "172.16.0.1", "192.168.0.1", "127.0.0.1", "169.254.1.1", "8.8.8.8"):
    address = ipaddress.ip_address(text)
    kind = "private" if address.is_private and not address.is_loopback and not address.is_link_local else \
           "loopback" if address.is_loopback else "link-local" if address.is_link_local else "public"
    print(f"{text:12} {kind}")
```

```text {filename="Output"}
10.1.2.3     private
172.16.0.1   private
192.168.0.1  private
127.0.0.1    loopback
169.254.1.1  link-local
8.8.8.8      public
```

{{< part "ops" "Planning and avoiding collisions" >}}

- **Private ranges (RFC 1918):** `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`. They are not routed on the public internet. Behind them, many networks reuse the same addresses.
- **Overlapping ranges break connections.** If two sites or clouds use `10.0.0.0/16`, a VPN or peering between them cannot work. Plan address blocks **before** you build, and check with `overlaps`.
- **Link-local `169.254.0.0/16`** appears when a machine could not get an address (for example DHCP failed).
- **Loopback `127.0.0.1`** reaches your own machine. A server that listens only on loopback cannot be reached from outside. A server on `0.0.0.0` listens on all interfaces.
- **Leave room to grow.** A `/28` (14 usable hosts) is small. Moving to a bigger network later is painful.

```python {output=auto}
import ipaddress

office = ipaddress.ip_network("10.0.0.0/16")
cloud = ipaddress.ip_network("10.0.128.0/17")
other = ipaddress.ip_network("10.1.0.0/16")
print("office and cloud overlap:", office.overlaps(cloud))
print("office and other overlap:", office.overlaps(other))
```

```text {filename="Output"}
office and cloud overlap: True
office and other overlap: False
```

| Symptom | Likely cause | First action |
|---|---|---|
| VPN is up but some hosts are unreachable | Overlapping address ranges | Compare both sides with `ip route` and renumber one |
| Service reachable locally, not from other machines | Bound to `127.0.0.1` | Bind to `0.0.0.0` (and check the firewall) |
| `169.254.x.x` address on an interface | DHCP did not answer | Check the DHCP server and the cable or Wi-Fi |

{{< part "impact" "What you can do now" >}}

- Read CIDR notation and calculate the number of addresses and usable hosts.
- Split a network into subnets and check if an address belongs to one.
- Avoid overlapping private ranges, and recognize loopback and link-local addresses.

{{< callout type="exercise" title="Exercise: Choose the smallest subnet" >}}
Write `smallest_prefix_for(hosts)` that returns the **longest IPv4 prefix length** (smallest subnet) with at least `hosts` **usable** addresses (remember the network and broadcast addresses). For example 50 hosts need `/26`, 254 need `/24`, and 255 need `/23`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import ipaddress

def smallest_prefix_for(hosts: int) -> int:
    for prefix in range(30, -1, -1):                       # from small networks to large
        usable = ipaddress.ip_network(f"10.0.0.0/{prefix}", strict=False).num_addresses - 2
        if usable >= hosts:
            return prefix
    raise ValueError("too many hosts")

assert smallest_prefix_for(2) == 30
assert smallest_prefix_for(50) == 26          # 64 addresses, 62 usable
assert smallest_prefix_for(254) == 24
assert smallest_prefix_for(255) == 23
assert smallest_prefix_for(1000) == 22
```

</details>

{{< quiz id="ip1" q="How many usable host addresses does a /24 IPv4 network have?" options="254|256|255" answer="1" explain="A /24 has 256 addresses. The network and broadcast addresses are not usable for hosts." >}}

**Further reading**

- [RFC 4632: Classless Inter-domain Routing (CIDR)](https://www.rfc-editor.org/rfc/rfc4632)
- [RFC 1918: Address Allocation for Private Internets](https://www.rfc-editor.org/rfc/rfc1918)
- [Python Library: ipaddress](https://docs.python.org/3/library/ipaddress.html)
