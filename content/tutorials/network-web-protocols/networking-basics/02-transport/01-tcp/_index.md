---
title: "TCP"
linkTitle: "TCP"
description: "Learn how TCP builds a reliable, ordered byte stream with a handshake, acknowledgements, flow control and congestion control, and how to see its states."
weight: 1
---

{{< part "concept" "Why TCP" >}}

The network below TCP (IP) is **unreliable**: packets can be lost, duplicated, delayed or arrive out of order. Most programs need a **reliable, ordered stream of bytes**. **TCP** builds it on top of IP.

How TCP does it:
- **Connection setup, the three-way handshake:** the client sends `SYN`; the server answers `SYN+ACK`; the client sends `ACK`. Both sides now agree on starting **sequence numbers**.
- **Sequence numbers and acknowledgements (ACK):** every byte is numbered. The receiver confirms what it got. Missing data is **retransmitted**.
- **Flow control:** the receiver announces a **window**: how much data it can accept. The sender never sends more.
- **Congestion control:** the sender slows down when the **network** is overloaded. It starts slowly (**slow start**, the window doubles each round), then grows carefully (**+1 per round**), and halves when it detects loss.
- **Closing:** each side sends `FIN`. The side that closes first keeps the connection in **TIME_WAIT** for a short time.

TCP delivers a **stream**, not messages: two `send` calls may arrive as one `recv`, and one `send` as two.

The three-way handshake opens a TCP connection.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: SYN
  S-->>C: SYN, ACK
  C->>S: ACK
  Note over C,S: connection established
```

{{< part "code" "Watch a real connection, and simulate congestion control" >}}

```python {output=auto}
import socket
import subprocess
import time

server = socket.socket()
server.bind(("127.0.0.1", 0))
server.listen()
port = server.getsockname()[1]

client = socket.create_connection(("127.0.0.1", port))
connection, _ = server.accept()

def states(filter_expression: str) -> str:
    return subprocess.run(["ss", "-tanH"] + filter_expression.split(), capture_output=True, text=True).stdout

print("established:", "ESTAB" in states(f"sport = :{port}"))

client.sendall(b"one")
client.sendall(b"two")
time.sleep(0.2)
print("two sends, one receive:", connection.recv(100))     # a stream has no message boundaries

client.close()                                              # the client closes first...
connection.close()
time.sleep(0.2)
print("the closing side waits in TIME-WAIT:", "TIME-WAIT" in states(f"dport = :{port}"))
server.close()
```

```text {filename="Output"}
established: True
two sends, one receive: b'onetwo'
the closing side waits in TIME-WAIT: True
```

Slow start and congestion avoidance, simulated (one step per round trip):

```python {output=auto}
def congestion_window(rounds: int, ssthresh: int, loss_at: int | None = None) -> list[int]:
    cwnd, history = 1, []
    for round_number in range(1, rounds + 1):
        history.append(cwnd)
        if round_number == loss_at:
            ssthresh = max(cwnd // 2, 2)          # halve the threshold on loss
            cwnd = ssthresh
        elif cwnd < ssthresh:
            cwnd = min(cwnd * 2, ssthresh)        # slow start: double
        else:
            cwnd += 1                             # congestion avoidance: add one
    return history

print(congestion_window(12, ssthresh=16, loss_at=8))
```

```text {filename="Output"}
[1, 2, 4, 8, 16, 17, 18, 19, 9, 10, 11, 12]
```

{{< part "ops" "TCP behavior you will meet in production" >}}

- **TIME_WAIT:** many short connections from one client to one server can use up all local ports in `TIME_WAIT`. Reuse connections (keep-alive, pooling).
- **Slow start makes new connections slow** at first. This is one reason to reuse connections and use HTTP/2.
- **Nagle's algorithm** groups small writes, adding a small delay. Latency-sensitive protocols set `TCP_NODELAY`.
- **A dead peer is not noticed** until you send data. Use **keepalive** or application heartbeats, and time-outs.
- **Backlog:** `listen(n)` sets how many pending connections the kernel queues. A full queue drops new connections under load.

```python {output=auto}
import socket

s = socket.socket()
print("Nagle is on by default:", s.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY) == 0)
s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
print("after TCP_NODELAY:", s.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))
s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
print("keepalive:", s.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE))
s.close()
```

```text {filename="Output"}
Nagle is on by default: True
after TCP_NODELAY: 1
keepalive: 1
```

| Symptom | Likely cause | First action |
|---|---|---|
| `Cannot assign requested address` under load | Local ports exhausted by `TIME_WAIT` | Reuse connections, widen the port range |
| New connections are slow, reused ones are fast | Handshake and slow start | Use connection pooling |
| Requests hang after a network change | Dead connection not detected | Set time-outs and keepalive |
| Messages arrive joined or split | TCP is a stream | Add framing: length prefix or delimiter |

{{< part "impact" "What you can do now" >}}

- Describe the handshake, acknowledgements, flow control and congestion control.
- Observe connection states with `ss`, and explain `TIME_WAIT`.
- Set `TCP_NODELAY` and keepalive, and remember that TCP has no message boundaries.

{{< callout type="exercise" title="Exercise: Decode TCP flags" >}}
The TCP header has a flags byte. Bits: `FIN=0x01`, `SYN=0x02`, `RST=0x04`, `PSH=0x08`, `ACK=0x10`, `URG=0x20`. Write `decode_flags(value)` that returns the names of the set flags as a sorted list, and `handshake_step(value)` that names the three handshake packets: `SYN` is `"1: client hello"`, `SYN+ACK` is `"2: server answer"`, and `ACK` alone is `"3: client confirms"`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
FLAGS = {0x01: "FIN", 0x02: "SYN", 0x04: "RST", 0x08: "PSH", 0x10: "ACK", 0x20: "URG"}

def decode_flags(value: int) -> list[str]:
    return sorted(name for bit, name in FLAGS.items() if value & bit)

def handshake_step(value: int) -> str:
    flags = decode_flags(value)
    if flags == ["SYN"]:
        return "1: client hello"
    if flags == ["ACK", "SYN"]:
        return "2: server answer"
    if flags == ["ACK"]:
        return "3: client confirms"
    return "not a handshake packet"

assert decode_flags(0x02) == ["SYN"]
assert decode_flags(0x12) == ["ACK", "SYN"]
assert decode_flags(0x11) == ["ACK", "FIN"]
assert [handshake_step(v) for v in (0x02, 0x12, 0x10)] == ["1: client hello", "2: server answer", "3: client confirms"]
assert handshake_step(0x18) == "not a handshake packet"
```

</details>

{{< quiz id="tcp1" q="Which side of a TCP connection enters TIME_WAIT?" options="The side that closes first|The server always|Neither side" answer="1" explain="The active closer keeps the connection in TIME_WAIT to handle late packets." >}}

**Further reading**

- [RFC 9293: Transmission Control Protocol (TCP)](https://www.rfc-editor.org/rfc/rfc9293)
- [RFC 5681: TCP Congestion Control](https://www.rfc-editor.org/rfc/rfc5681)
- [Linux man-pages: tcp](https://man7.org/linux/man-pages/man7/tcp.7.html)
