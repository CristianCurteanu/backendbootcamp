---
title: "I/O Multiplexing and Async I/O"
linkTitle: "I/O Multiplexing and Async I/O"
description: "Learn how one thread waits for many connections with select, poll and epoll, why epoll scales better, and how asyncio is built on top of it."
weight: 3
---

{{< part "concept" "Why one thread can serve thousands of connections" >}}

A server with 10,000 connections cannot use 10,000 threads without paying a lot of memory and switching time. **I/O multiplexing** solves this: one thread asks the kernel **"which of these descriptors are ready?"** and then handles only the ready ones. Nothing blocks on a single quiet connection.

The kernel offers three tools:

| Tool | How it works | Scales to many descriptors? |
|---|---|---|
| `select` | You pass a set each time; limited to 1024 descriptors | No |
| `poll` | Like select, without the 1024 limit | Slow: scans the whole list |
| `epoll` (Linux) | You **register** descriptors once; the kernel reports only the ready ones | **Yes** |

macOS and BSD use `kqueue`. Python's `selectors` module picks the best one for your system. `asyncio` is built on it. A newer Linux interface, **io_uring**, lets programs submit I/O requests in batches.

One thread waits on many sockets and handles those that are ready.

```mermaid
flowchart LR
  S1["socket 1"] --> M["select / epoll"]
  S2["socket 2"] --> M
  S3["socket 3"] --> M
  M -->|"ready: 1 and 3"| L["event loop handles them"]
```

{{< part "code" "epoll and selectors" >}}

```python {output=auto}
import select
import socket

pairs = [socket.socketpair() for _ in range(3)]
poller = select.epoll()
for index, (reader, _) in enumerate(pairs):
    poller.register(reader.fileno(), select.EPOLLIN)          # tell the kernel what to watch

print("nothing ready yet:", poller.poll(0))
pairs[0][1].sendall(b"a")
pairs[2][1].sendall(b"c")
ready = {fd for fd, _ in poller.poll(1)}
print("ready descriptors are 0 and 2:", ready == {pairs[0][0].fileno(), pairs[2][0].fileno()})
poller.close()
```

```text {filename="Output"}
nothing ready yet: []
ready descriptors are 0 and 2: True
```

The portable high-level version, with a callback per descriptor:

```python {output=auto}
import selectors
import socket

selector = selectors.DefaultSelector()
a, b = socket.socketpair()
a.setblocking(False)
selector.register(a, selectors.EVENT_READ, data="connection A")
b.sendall(b"ping")

for key, events in selector.select(timeout=1):
    print(key.data, "is readable:", key.fileobj.recv(10))
selector.close()
```

```text {filename="Output"}
connection A is readable: b'ping'
```

{{< part "ops" "Pitfalls of event loops" >}}

- **One slow handler blocks everyone.** In a single-threaded loop, a handler that takes 2 seconds delays all other connections for 2 seconds. Keep handlers short, or move heavy work to threads or processes.
- **`select` cannot handle descriptor numbers above 1023.** On busy servers this fails.
- **Edge-triggered `epoll` (`EPOLLET`) needs full reads:** you must read until `BlockingIOError`, or you will miss data. Level-triggered mode (the default) is easier.
- **Prefer `asyncio`** for applications. It hides these details, and works with `async`/`await`.

```python {output=auto}
import os
import select

read_end, write_end = os.pipe()
high = os.dup2(read_end, 1100)                    # a descriptor number above 1023
try:
    select.select([high], [], [], 0)
except ValueError as error:
    print("select() limit:", error)
select.epoll().register(high, select.EPOLLIN)
print("epoll accepts it")
```

```text {filename="Output"}
select() limit: filedescriptor out of range in select()
epoll accepts it
```

| Symptom | Likely cause | First action |
|---|---|---|
| All connections stall at the same moment | A blocking call inside the event loop | Find it (`asyncio` debug mode shows slow callbacks) |
| `ValueError: filedescriptor out of range in select()` | More than 1023 descriptors | Use `selectors` / `epoll` |
| Data is sometimes never processed | Edge-triggered mode without reading everything | Read until `BlockingIOError`, or use level-triggered mode |

{{< part "impact" "What you can do now" >}}

- Explain why one thread can serve many connections, and the roles of `select`, `poll` and `epoll`.
- Use `epoll` and `selectors` to wait for several descriptors.
- Avoid blocking the event loop, and know the `select` limit.

{{< callout type="exercise" title="Exercise: Serve three clients with one thread" >}}
Write `echo_server(listener, clients)` that uses `selectors` in **one thread** to accept connections and echo every received message back, until `clients` connections have connected **and closed**. Start three client threads that each send one message and check the echo.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import selectors
import socket
import threading

def echo_server(listener: socket.socket, clients: int) -> None:
    selector = selectors.DefaultSelector()
    listener.setblocking(False)
    selector.register(listener, selectors.EVENT_READ, data=None)
    finished = 0
    while finished < clients:
        for key, _ in selector.select(timeout=5):
            if key.data is None:                              # new connection
                connection, _ = listener.accept()
                connection.setblocking(False)
                selector.register(connection, selectors.EVENT_READ, data="client")
            else:
                data = key.fileobj.recv(1024)
                if data:
                    key.fileobj.sendall(data)                 # echo
                else:                                         # the client closed
                    selector.unregister(key.fileobj)
                    key.fileobj.close()
                    finished += 1
    selector.close()

listener = socket.socket()
listener.bind(("127.0.0.1", 0))
listener.listen()
port = listener.getsockname()[1]
server = threading.Thread(target=echo_server, args=(listener, 3))
server.start()

answers: dict[int, bytes] = {}

def client(number: int) -> None:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
        conn.sendall(f"hello {number}".encode())
        answers[number] = conn.recv(100)

threads = [threading.Thread(target=client, args=(i,)) for i in range(3)]
for t in threads: t.start()
for t in threads: t.join()
server.join(timeout=10)
listener.close()
assert not server.is_alive()
assert answers == {0: b"hello 0", 1: b"hello 1", 2: b"hello 2"}
```

</details>

{{< quiz id="mux1" q="Why does epoll scale better than select?" options="You register descriptors once and get only the ready ones|It uses more threads|It reads faster from disk" answer="1" explain="select scans the whole set every call. epoll keeps the set in the kernel and returns only ready descriptors." >}}

**Further reading**

- [Linux man-pages: epoll](https://man7.org/linux/man-pages/man7/epoll.7.html)
- [Python Library: selectors](https://docs.python.org/3/library/selectors.html)
- [Python Library: select](https://docs.python.org/3/library/select.html)
