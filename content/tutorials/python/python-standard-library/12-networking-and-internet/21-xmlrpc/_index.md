---
title: 'XMLRPC server and client modules'
description: 'Call remote functions with xmlrpc. Run a simple XML-RPC server and client, and understand why modern APIs prefer JSON over HTTP.'
linkTitle: 'XMLRPC server and client modules'
weight: 21
---

{{< part "concept" "Why xmlrpc" >}}

**XML-RPC** lets one program call a function on another program over HTTP. Data travels as XML. It is simple and old. You still meet it in some legacy systems, wikis and bug trackers.

New APIs usually use **REST with JSON** or gRPC. The standard `xmlrpc` package has a client (`xmlrpc.client`) and a server (`xmlrpc.server`).

{{< part "code" "A server and a client" >}}

```python {output=auto}
import threading
from xmlrpc.client import ServerProxy
from xmlrpc.server import SimpleXMLRPCServer

def add(a: int, b: int) -> int:
    return a + b

def greet(name: str) -> str:
    return f"Hello, {name}!"

server = SimpleXMLRPCServer(("127.0.0.1", 0), logRequests=False)
server.register_function(add)
server.register_function(greet, "say_hello")
server.register_introspection_functions()
threading.Thread(target=server.serve_forever, daemon=True).start()

with ServerProxy(f"http://127.0.0.1:{server.server_address[1]}") as proxy:
    print(proxy.add(2, 3))
    print(proxy.say_hello("Ana"))
    print(proxy.system.listMethods())

server.shutdown()
server.server_close()
```

```text {filename="Output"}
5
Hello, Ana!
['add', 'say_hello', 'system.listMethods', 'system.methodHelp', 'system.methodSignature']
```

- `register_function(func, name)` makes a function callable remotely.
- On the client, `proxy.add(2, 3)` looks like a normal call, but it sends an HTTP request.
- `register_introspection_functions()` turns on `system.listMethods()`, which shows what the server offers.

{{< part "ops" "Pitfalls and checks" >}}

{{< callout type="danger" title="Security" >}}
`xmlrpc.server` has **no authentication or encryption**. Never expose it to the internet. Parsing XML from strangers can also hit XML attacks (huge or nested documents). Use a gateway with HTTPS and authentication, and bind to `127.0.0.1` for local use.
{{< /callout >}}

- Errors on the server arrive as `xmlrpc.client.Fault`. Catch it on the client.
- XML-RPC supports simple types only: numbers, strings, lists, dicts, booleans, dates. Not your own classes.
- Integers must fit in 32 bits. Larger numbers raise `OverflowError`.

```python {output=auto}
from xmlrpc.client import dumps

try:
    dumps((2**40,))
except OverflowError as error:
    print("OverflowError:", error)
```

```text {filename="Output"}
OverflowError: int exceeds XML-RPC limits
```

{{< part "impact" "What you can do now" >}}

- Run a small XML-RPC server and call it.
- Read the security limits of `xmlrpc`.
- Choose JSON or gRPC for new APIs.

{{< quiz id="xr1" q="Which format does XML-RPC use to send data?" options="JSON|XML|Protocol Buffers" answer="2" explain="The name says it: calls and results are encoded as XML." >}}
