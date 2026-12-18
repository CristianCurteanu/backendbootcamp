---
title: "WebSockets"
linkTitle: "WebSockets"
description: "Build two-way real-time endpoints with WebSockets: the handshake, message loops, a broadcast manager, authentication, disconnects and backpressure."
weight: 3
---

{{< part "concept" "A connection that stays open in both directions" >}}

HTTP is request and response: the client asks, the server answers, and the exchange ends. A **WebSocket** starts as an HTTP request (the *upgrade handshake*) and then becomes a long-lived, **full-duplex** channel. Both sides can send messages at any time. It suits chat, collaborative editing, live dashboards and games.

FastAPI exposes this through Starlette's `WebSocket` object. The pattern is always the same:

1. `await websocket.accept()` completes the handshake.
2. A loop calls `receive_text()` / `receive_json()` and `send_text()` / `send_json()`.
3. A client leaving raises `WebSocketDisconnect`, which you catch to clean up.

Three differences from normal endpoints matter in production:

- **State lives in your process.** A connection belongs to one worker. To message a user connected to another worker or server, you need a shared channel such as Redis pub/sub.
- **There is no per-message status code.** Errors are messages you design, or a **close code** (such as 1008 for policy violation) that ends the connection.
- **Headers and auth are only available at the handshake.** Browsers cannot set an `Authorization` header on a WebSocket, so you authenticate with a token in the query string or a cookie, or with a first message.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: HTTP upgrade request
  S-->>C: 101 Switching Protocols
  C->>S: message
  S-->>C: message
  C->>S: close
```

{{< part "code" "From an echo to a broadcast room" >}}

### An echo endpoint

The server accepts, then echoes each message until the client disconnects. The test client opens a WebSocket in a `with` block.

```python {output=auto}
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient

app = FastAPI()

@app.websocket("/ws/echo")
async def echo(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            text = await websocket.receive_text()
            await websocket.send_text(f"echo: {text}")
    except WebSocketDisconnect:
        pass

client = TestClient(app)
with client.websocket_connect("/ws/echo") as ws:
    ws.send_text("hello")
    print(ws.receive_text())
    ws.send_text("again")
    print(ws.receive_text())
```

### A connection manager for rooms

Keep the open sockets of each room in a manager, so one message can be sent to everyone in the room. The manager also forgets a socket when it leaves.

```python {cont=true}
from collections import defaultdict

class RoomManager:
    def __init__(self):
        self.rooms: dict[str, list[WebSocket]] = defaultdict(list)

    async def join(self, room: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.rooms[room].append(websocket)

    def leave(self, room: str, websocket: WebSocket) -> None:
        if websocket in self.rooms[room]:
            self.rooms[room].remove(websocket)

    async def broadcast(self, room: str, message: dict) -> None:
        for connection in list(self.rooms[room]):
            try:
                await connection.send_json(message)
            except Exception:           # a dead connection must not stop the loop
                self.leave(room, connection)

manager = RoomManager()

@app.websocket("/ws/rooms/{room}")
async def room_endpoint(websocket: WebSocket, room: str, name: str = "anon"):
    await manager.join(room, websocket)
    await manager.broadcast(room, {"event": "join", "user": name})
    try:
        while True:
            data = await websocket.receive_json()
            await manager.broadcast(room, {"event": "message", "user": name, "text": data["text"]})
    except WebSocketDisconnect:
        manager.leave(room, websocket)
        await manager.broadcast(room, {"event": "leave", "user": name})

with client.websocket_connect("/ws/rooms/general?name=ada") as ada:
    print(ada.receive_json())
    with client.websocket_connect("/ws/rooms/general?name=bo") as bo:
        print(bo.receive_json(), ada.receive_json())
        bo.send_json({"text": "hi ada"})
        print(ada.receive_json(), bo.receive_json())
    print(ada.receive_json())
print({room: len(sockets) for room, sockets in manager.rooms.items()})
```

### Authenticate at the handshake

Check the token **before** accepting. If it is bad, close with code 1008 (policy violation) and the client never gets a connection.

```python {cont=true}
from fastapi import Query, status
from fastapi.exceptions import WebSocketException

TOKENS = {"t-ada": "ada"}

async def ws_user(websocket: WebSocket, token: str | None = Query(None)) -> str:
    user = TOKENS.get(token or "")
    if user is None:
        raise WebSocketException(code=status.WS_1008_POLICY_VIOLATION, reason="invalid token")
    return user

from typing import Annotated
from fastapi import Depends

@app.websocket("/ws/private")
async def private(websocket: WebSocket, user: Annotated[str, Depends(ws_user)]):
    await websocket.accept()
    await websocket.send_json({"hello": user})
    await websocket.close()

with client.websocket_connect("/ws/private?token=t-ada") as ws:
    print(ws.receive_json())
try:
    with client.websocket_connect("/ws/private?token=bad") as ws:
        pass
except Exception as error:
    print(type(error).__name__, getattr(error, "code", None))
```

### Limit message size and rate

A connection is an open door. Validate every message, and close a client that misbehaves.

```python {cont=true}
import time

@app.websocket("/ws/limited")
async def limited(websocket: WebSocket):
    await websocket.accept()
    window_start, count = time.monotonic(), 0
    while True:
        try:
            text = await websocket.receive_text()
        except WebSocketDisconnect:
            return
        if len(text) > 100:
            await websocket.close(code=status.WS_1009_MESSAGE_TOO_BIG)
            return
        now = time.monotonic()
        if now - window_start > 1:
            window_start, count = now, 0
        count += 1
        if count > 3:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        await websocket.send_text("ok")

with client.websocket_connect("/ws/limited") as ws:
    replies = []
    for _ in range(3):
        ws.send_text("hi")
        replies.append(ws.receive_text())
    ws.send_text("hi")
    try:
        ws.receive_text()
    except Exception as error:
        replies.append(getattr(error, "code", type(error).__name__))
    print(replies)
```

```text {filename="Output"}
echo: hello
echo: again
{'event': 'join', 'user': 'ada'}
{'event': 'join', 'user': 'bo'} {'event': 'join', 'user': 'bo'}
{'event': 'message', 'user': 'bo', 'text': 'hi ada'} {'event': 'message', 'user': 'bo', 'text': 'hi ada'}
{'event': 'leave', 'user': 'bo'}
{'general': 0}
{'hello': 'ada'}
WebSocketDisconnect 1008
['ok', 'ok', 'ok', 1008]
```

### Read the results

- The echo showed the basic loop: receive, send, until disconnect.
- Ada saw her own `join`, Bo's `join`, Bo's message and Bo's `leave`. The manager was empty afterwards, which proves `leave` ran.
- The bad token never produced a connection: the handshake was rejected with close code 1008.
- The fourth message in one second closed the connection. A client that floods the server pays with its own connection.

{{< part "ops" "Running WebSockets in production" >}}

- **State is per process.** `RoomManager` above knows only its own worker's connections. With several workers or servers, publish messages to **Redis pub/sub** (or another broker) and let each process forward them to its sockets.
- **Capacity is connections, not requests.** Each socket holds memory and a file descriptor. Plan for thousands per process, raise `ulimit -n`, and load-test with realistic numbers.
- **Configure proxies.** The proxy must pass the `Upgrade` and `Connection` headers and allow long read timeouts. nginx needs `proxy_http_version 1.1`, and `proxy_read_timeout` above your heartbeat.
- **Heartbeat.** Send a ping or small message every 20 to 30 seconds so that idle connections are not dropped and dead ones are noticed. Uvicorn can send protocol pings with `--ws-ping-interval`.
- **Authenticate and authorize each room.** Check not only who the user is but whether they may join this room. Check the `Origin` header to reduce cross-site WebSocket hijacking, because browsers send cookies on WebSocket handshakes.
- **Limit message size.** Uvicorn's `--ws-max-size` caps messages (default 16 MiB). Lower it to what your protocol needs.
- **Handle slow consumers.** A client that does not read fills the buffer, and `send` may wait. Use a bounded queue per connection and drop or disconnect slow clients.
- **Use `wss://` only.** Plain `ws://` is readable and modifiable on the network.

| Symptom | Likely cause | First action |
|---|---|---|
| Connections drop after 60 seconds idle | Proxy idle timeout | Heartbeat, raise `proxy_read_timeout` |
| Messages reach only some users | Users on different workers | Use Redis pub/sub for fan-out |
| `403` on connect from a browser | Handshake auth failed or origin check | Check token, cookie and `Origin` |
| Memory climbs with connections | Sockets not removed on error | `finally` cleanup, remove dead sockets |

{{< part "impact" "What you can do now" >}}

- Write WebSocket endpoints with a clean receive loop and disconnect handling.
- Broadcast to rooms with a manager, and know why that needs Redis at scale.
- Authenticate at the handshake with close codes, and limit message size and rate.
- Configure proxies and heartbeats for real deployments.

{{< callout type="exercise" title="Exercise: A counter channel" >}}
Write a WebSocket endpoint `/ws/counter` that keeps a per-connection counter. The client sends JSON `{"op": "inc"}` or `{"op": "dec"}` and the server replies `{"value": n}`. Any other message gets `{"error": "unknown op"}` and the connection stays open. Check the replies for the sequence `inc`, `inc`, `dec`, `nope`, `inc` with the test client.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient

app = FastAPI()

@app.websocket("/ws/counter")
async def counter(websocket: WebSocket):
    await websocket.accept()
    value = 0
    try:
        while True:
            message = await websocket.receive_json()
            op = message.get("op") if isinstance(message, dict) else None
            if op == "inc":
                value += 1
            elif op == "dec":
                value -= 1
            else:
                await websocket.send_json({"error": "unknown op"})
                continue
            await websocket.send_json({"value": value})
    except WebSocketDisconnect:
        pass

client = TestClient(app)
with client.websocket_connect("/ws/counter") as ws:
    replies = []
    for op in ["inc", "inc", "dec", "nope", "inc"]:
        ws.send_json({"op": op})
        replies.append(ws.receive_json())
assert replies == [{"value": 1}, {"value": 2}, {"value": 1}, {"error": "unknown op"}, {"value": 2}], replies
```

</details>

{{< quiz id="fa11a" q="Why can a room manager held in memory not serve a multi-worker deployment alone?" options="Each worker only knows its own connections|WebSockets cannot run on more than one worker|Managers are not thread safe in Python" answer="0" explain="A WebSocket belongs to the worker that accepted it. Cross-worker messaging needs a shared channel such as Redis pub/sub." >}}

{{< quiz id="fa11b" q="How does a browser client usually pass a token to a WebSocket endpoint?" options="In the query string, a cookie, or a first message|In an Authorization header it sets in JavaScript|In the response body" answer="0" explain="The browser WebSocket API cannot set custom headers on the handshake, so tokens go in the URL, cookies or the first message." >}}

**Further reading**

- [FastAPI: WebSockets](https://fastapi.tiangolo.com/advanced/websockets/)
- [RFC 6455: The WebSocket Protocol](https://www.rfc-editor.org/rfc/rfc6455.html)
- [OWASP: WebSocket Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html#websockets)
- Matthew Fowler, *Python Concurrency with asyncio* (Manning, 2022).
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), on publish and subscribe messaging.
