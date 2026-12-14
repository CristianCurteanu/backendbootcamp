---
title: "Blocking and Non-Blocking I/O"
linkTitle: "Blocking and Non-Blocking I/O"
description: "Learn what happens when a read has no data yet, how blocking and non-blocking modes differ, and how time-outs and error codes make servers robust."
weight: 2
---

{{< part "concept" "Why waiting for data is a design decision" >}}

A `read` on a socket or pipe may have **no data yet**. The system can react in two ways:

- **Blocking mode (the default):** the call **waits** until data arrives. The thread sleeps and uses no CPU. It is simple, but the thread cannot do anything else meanwhile.
- **Non-blocking mode:** the call **returns at once**. If there is no data, it reports "would block" (the error `EAGAIN`, in Python `BlockingIOError`). The program must try again later.

A **time-out** is a middle way: wait, but only up to a limit.

For a server with thousands of connections, one blocked thread per connection is expensive. Non-blocking I/O lets **one thread serve many connections** (next lesson).

A blocking call waits; a non-blocking call returns at once.

```mermaid
sequenceDiagram
  participant P as Program
  participant K as Kernel
  P->>K: recv() blocking
  Note over P: sleeps until data arrives
  K-->>P: data
  P->>K: recv() non-blocking
  K-->>P: error: would block
```

{{< part "code" "The three behaviors" >}}

```python {output=auto}
import socket
import time

a, b = socket.socketpair()                 # two connected sockets

a.settimeout(0.2)                          # blocking, but with a time-out
start = time.perf_counter()
try:
    a.recv(10)
except TimeoutError:
    print("time-out after waiting:", 0.15 < time.perf_counter() - start < 1.0)

a.setblocking(False)                       # non-blocking: never waits
start = time.perf_counter()
try:
    a.recv(10)
except BlockingIOError as error:
    print("BlockingIOError, errno", error.errno, "returned fast:", time.perf_counter() - start < 0.05)

b.sendall(b"data arrived")
print(a.recv(100))                          # now there is something to read
```

```text {filename="Output"}
time-out after waiting: True
BlockingIOError, errno 11 returned fast: True
b'data arrived'
```

The same switch exists for any descriptor, for example a pipe:

```python {output=auto}
import os

read_end, write_end = os.pipe()
os.set_blocking(read_end, False)
try:
    os.read(read_end, 10)
except BlockingIOError:
    print("empty pipe: would block")
os.write(write_end, b"x")
print(os.read(read_end, 10))
```

```text {filename="Output"}
empty pipe: would block
b'x'
```

{{< part "ops" "Rules for robust I/O" >}}

- **Always set a time-out** (or use non-blocking mode). Without one, a silent peer blocks your thread forever.
- **Do not poll in a loop.** `while True: try: recv()` burns 100% CPU. Wait with `select`/`epoll` (next lesson) or `asyncio`.
- **Handle partial reads and writes.** `recv(100)` may return 7 bytes. `send` may write fewer bytes than you gave it. Use `sendall`, and loop until you have a full message.
- **An empty result `b""` means the peer closed the connection**, not "no data".

```python {output=auto}
import socket

a, b = socket.socketpair()
b.sendall(b"abc")
b.close()
print(a.recv(100), a.recv(100))             # data first, then b"" for "closed"
```

```text {filename="Output"}
b'abc' b''
```

| Symptom | Likely cause | First action |
|---|---|---|
| A worker hangs forever | A blocking read with no time-out | Set a time-out on every network call |
| 100% CPU while "waiting" | A polling loop on a non-blocking socket | Use `select`, `epoll` or `asyncio` |
| Messages arrive cut in half | Assumed one `recv` = one message | Add framing (length prefix or delimiter) |

{{< part "impact" "What you can do now" >}}

- Explain blocking, non-blocking and time-out behavior.
- Switch a socket or pipe to non-blocking mode and handle `BlockingIOError`.
- Avoid the three mistakes: no time-out, busy polling, and treating `recv` as one message.

{{< callout type="exercise" title="Exercise: A safe non-blocking read" >}}
Write `try_read(sock, size)` for a **non-blocking** socket. It returns the bytes that are available, `None` when no data is available yet, and `b""` when the peer has closed the connection.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import socket

def try_read(sock: socket.socket, size: int):
    try:
        return sock.recv(size)           # b"" means the peer closed
    except BlockingIOError:
        return None                      # nothing yet

a, b = socket.socketpair()
a.setblocking(False)
assert try_read(a, 10) is None
b.sendall(b"hello")
assert try_read(a, 10) == b"hello"
assert try_read(a, 10) is None
b.close()
assert try_read(a, 10) == b""
```

</details>

{{< quiz id="nb1" q="What does recv return when the peer closed the connection?" options="An empty bytes object|None|An exception only" answer="1" explain="An empty result means end of stream: the other side has closed." >}}

**Further reading**

- [Linux man-pages: fcntl and O_NONBLOCK](https://man7.org/linux/man-pages/man2/fcntl.2.html)
- [Python Library: socket, notes on timeouts](https://docs.python.org/3/library/socket.html#notes-on-socket-timeouts)
- [Python Library: os.set_blocking](https://docs.python.org/3/library/os.html#os.set_blocking)
