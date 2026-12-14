---
title: 'A framework for network servers'
description: 'Build network servers with socketserver. Write a request handler, run a threading TCP server, and shut it down cleanly.'
linkTitle: 'A framework for network servers'
weight: 17
---

{{< part "concept" "Why socketserver" >}}

Writing `bind`, `listen` and `accept` loops by hand is repetitive. **socketserver** gives you ready server classes. You write a **handler** class with a `handle()` method. The server calls it for each connection. `http.server` and `xmlrpc.server` are built on it.

For production web services, use a framework and a real server (for example Uvicorn or Gunicorn). Use `socketserver` for small tools, tests and teaching.

{{< part "code" "A threaded echo server" >}}

```python {output=auto}
import socket
import socketserver
import threading

class EchoHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        for line in self.rfile:
            self.wfile.write(line.upper())

class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

with Server(("127.0.0.1", 0), EchoHandler) as server:
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    with socket.create_connection(("127.0.0.1", port), timeout=2) as client:
        client.sendall(b"hello\nworld\n")
        client.shutdown(socket.SHUT_WR)
        print(client.makefile("rb").read())

    server.shutdown()
```

```text {filename="Output"}
b'HELLO\nWORLD\n'
```

- `StreamRequestHandler` gives you `rfile` and `wfile`, which work like files.
- `ThreadingTCPServer` handles each connection in a new thread. `TCPServer` handles one at a time.
- `serve_forever()` blocks, so run it in a thread, then call `shutdown()` from another.

{{< part "ops" "Pitfalls and checks" >}}

- Set `daemon_threads = True`, or open connections can stop the program from exiting.
- Always limit what a client can send. `for line in self.rfile` reads a line of any size. Use `self.rfile.readline(65536)` to set a limit.
- Handle `socket.timeout` by setting `timeout` on the handler class.
- Bind to `127.0.0.1` unless you really need other machines to connect.
- `ThreadingTCPServer` creates one thread per connection. A flood of connections can exhaust memory.

```python {output=auto}
import socketserver

print(socketserver.ThreadingMixIn in socketserver.ThreadingTCPServer.__mro__)
print(issubclass(socketserver.ThreadingTCPServer, socketserver.TCPServer))
```

```text {filename="Output"}
True
True
```

{{< part "impact" "What you can do now" >}}

- Write a request handler and run it in a threaded server.
- Shut a server down cleanly.
- Limit input size and bind safely.

{{< quiz id="ss1" q="What method do you write in a handler?" options="handle|run|serve" answer="1" explain="The server calls `handle()` for each request." >}}
