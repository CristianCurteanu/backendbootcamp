---
title: "Server-Sent Events"
linkTitle: "Server-Sent Events"
description: "Learn how a server pushes text events over plain HTTP, how the event format and automatic reconnection work, and when SSE fits better than WebSockets."
weight: 2
---

{{< part "concept" "Why SSE is often enough" >}}

Many real-time features only need the **server to push** data to the client: progress bars, notifications, live scores, log streams, and streamed AI answers. The client does not send messages while connected.

**Server-Sent Events (SSE)** do exactly this over **plain HTTP**:
- The client opens a normal `GET` request.
- The server answers with `Content-Type: text/event-stream` and **keeps the response open**, writing events as text.
- The browser's `EventSource` reads the events, and **reconnects automatically** if the connection drops, telling the server the last event ID it saw (`Last-Event-ID` header).

Compared with WebSockets: SSE is **one-way**, **text only**, uses ordinary HTTP (so it works with existing proxies, cookies and HTTP/2), and has reconnection built in. WebSockets are **two-way** and can send binary data.

The format: lines of `field: value`, and an **empty line ends an event**. Fields: `data`, `event` (name, default `message`), `id`, `retry` (reconnect delay in ms). A line starting with `:` is a **comment** (used as a heartbeat).

The server keeps one response open and writes events into it.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: GET, Accept: text/event-stream
  S-->>C: 200, stays open
  S-->>C: event 1
  S-->>C: event 2
  Note over C,S: on disconnect the client reconnects with Last-Event-ID
```

{{< part "code" "A server that streams events, and a parser" >}}

```python {output=auto}
import http.client
import http.server
import threading

class Events(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(b": connected\n\n")                              # a comment
        self.wfile.write(b"id: 1\nevent: progress\ndata: 50\n\n")
        self.wfile.write(b"id: 2\nevent: progress\ndata: 100\n\n")
        self.wfile.write(b"id: 3\ndata: first line\ndata: second line\n\n")   # two data lines = one event
        self.wfile.flush()

    def log_message(self, *args: object) -> None:
        pass

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Events)
threading.Thread(target=server.serve_forever, daemon=True).start()

conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
conn.request("GET", "/stream", headers={"Accept": "text/event-stream"})
response = conn.getresponse()
print(response.status, response.getheader("Content-Type"))
stream_text = response.read().decode()
conn.close()
server.shutdown()

def parse_sse(text: str) -> list[dict]:
    events, current = [], {"event": "message", "data": [], "id": None}
    for line in text.split("\n"):
        if line == "":                                        # an empty line ends the event
            if current["data"]:
                events.append({"event": current["event"], "data": "\n".join(current["data"]), "id": current["id"]})
            current = {"event": "message", "data": [], "id": current["id"]}
        elif line.startswith(":"):
            continue                                          # comment
        else:
            field, _, value = line.partition(":")
            value = value.removeprefix(" ")
            if field == "data":
                current["data"].append(value)
            elif field in ("event", "id"):
                current[field] = value
    return events

for event in parse_sse(stream_text):
    print(event)
```

```text {filename="Output"}
200 text/event-stream
{'event': 'progress', 'data': '50', 'id': '1'}
{'event': 'progress', 'data': '100', 'id': '2'}
{'event': 'message', 'data': 'first line\nsecond line', 'id': '3'}
```

- The comment line produced no event. The two `data:` lines were joined with a newline.

{{< part "ops" "What to configure" >}}

- **Proxies buffer responses** and can hold your events back. Turn buffering off (`X-Accel-Buffering: no` for nginx, `proxy_buffering off`), and send `Cache-Control: no-cache`.
- **Send a heartbeat** comment (`: ping`) every 15 to 30 seconds, so idle connections are not closed.
- **Use event IDs** and handle `Last-Event-ID`, so a client that reconnects can **resume** without losing events.
- **Browser limits:** over HTTP/1.1 a browser allows only about six connections to one host, and each `EventSource` uses one. HTTP/2 raises the limit.
- **Authentication:** `EventSource` cannot set custom headers. Use cookies, or use `fetch` with a stream reader if you need an `Authorization` header.
- **Each client holds a connection open.** Plan memory, descriptors and a way to fan out events to many servers.

| Symptom | Likely cause | First action |
|---|---|---|
| Events arrive in bursts, not live | A proxy or server buffers the response | Disable buffering, flush after each event |
| The client reconnects in a loop | The server closes the stream at once | Keep the response open, or send a `retry:` delay |
| Missed events after a reconnect | No event IDs | Add `id:` and replay from `Last-Event-ID` |

{{< part "impact" "What you can do now" >}}

- Explain SSE, and choose between SSE and WebSockets.
- Write a stream of events in the correct format, and parse one.
- Configure proxies, heartbeats and resume support for a reliable event stream.

{{< callout type="exercise" title="Exercise: Parse an SSE stream with a Last-Event-ID" >}}
Write `parse_sse(text)` that returns a list of `(event_name, data, event_id)` tuples. It must handle multi-line data, comments, the default event name `"message"`, and **ignore an unfinished last event** (one without the closing empty line). Then write `events_after(events, last_id)` that returns only the events that come after the one with `last_id`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def parse_sse(text: str) -> list[tuple[str, str, str | None]]:
    events = []
    name, data, event_id = "message", [], None
    for line in text.split("\n"):
        if line == "":
            if data:
                events.append((name, "\n".join(data), event_id))
            name, data = "message", []
        elif line.startswith(":"):
            continue
        else:
            field, _, value = line.partition(":")
            value = value.removeprefix(" ")
            if field == "data":
                data.append(value)
            elif field == "event":
                name = value
            elif field == "id":
                event_id = value
    return events                                         # an unfinished event is never appended

def events_after(events, last_id: str):
    for index, (_, _, event_id) in enumerate(events):
        if event_id == last_id:
            return events[index + 1:]
    return events

stream = ": hello\nid: 1\nevent: tick\ndata: a\n\nid: 2\ndata: b1\ndata: b2\n\nid: 3\ndata: unfinished"
events = parse_sse(stream)
assert events == [("tick", "a", "1"), ("message", "b1\nb2", "2")]
assert events_after(events, "1") == [("message", "b1\nb2", "2")]
assert events_after(events, "2") == []
```

</details>

{{< quiz id="sse1" q="Which header value marks an SSE response?" options="Content-Type: text/event-stream|Upgrade: websocket|Content-Type: application/json" answer="1" explain="The text/event-stream type tells the client to read a stream of events." >}}

**Further reading**

- [WHATWG HTML Standard: Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)
- [MDN: Using server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)
- [MDN: EventSource](https://developer.mozilla.org/en-US/docs/Web/API/EventSource)
