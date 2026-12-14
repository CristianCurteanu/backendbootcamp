---
title: "Streaming Responses and Time-outs"
linkTitle: "Streaming Responses and Time-outs"
description: "Stream server-sent events and downloads over HTTP, detect client disconnects, and apply time-outs and cancellation so slow work cannot pile up."
weight: 5
---

{{< part "concept" "Why long responses are different" >}}

Most responses are short: compute, send, done. Some are long: a download of a big file, a progress feed, a live stream of events, a long computation. A long response holds a **connection**, a **socket**, buffers and often a **database cursor or file handle**, for as long as it lasts. A thousand clients that start long responses and then disappear, or read very slowly, can consume the memory and descriptors of a healthy server.

Three tools make long responses safe:
1. **Streaming with backpressure**: write the body through `pipeline`, so the data moves at the speed of the client, and memory stays flat.
2. **Disconnect detection**: when the client goes away, the response emits **`close`** before it finished. Stop the work and release resources at that point, using an `AbortController`.
3. **Time-outs and limits**: an overall deadline, an idle limit between chunks, and a cap on concurrent streams.

**Server-sent events (SSE)** are a simple standard for a one-way live feed over plain HTTP: the response has `content-type: text/event-stream` and stays open, and each event is a few lines of text ending in a blank line. Browsers reconnect automatically.

A response streams chunk by chunk, an AbortSignal cancels a slow call, and server timeouts protect against stalled clients.

```mermaid
flowchart LR
  A["fetch(url, { signal: AbortSignal.timeout(2000) })"] --> B{"Answer within 2 s?"}
  B -->|yes| C["Read the body as a stream"]
  B -->|no| D["Aborted: TimeoutError"]
```

{{< part "code" "An event stream that notices disconnects" >}}

### A streaming server with a limit

The server writes events, notices disconnects, and refuses new streams past a limit.

```js {output=auto}
import http from "node:http";
import { once } from "node:events";
import { setTimeout as sleep } from "node:timers/promises";

const stats = { opened: 0, closedEarly: 0, finished: 0, active: 0, maxActive: 0 };
const MAX_STREAMS = 2;

const server = http.createServer(async (request, response) => {
  if (request.url !== "/events") { response.writeHead(404).end(); return; }
  if (stats.active >= MAX_STREAMS) { response.writeHead(503, { "retry-after": "1" }).end("too many streams"); return; }

  stats.opened += 1;
  stats.active += 1;
  stats.maxActive = Math.max(stats.maxActive, stats.active);
  const controller = new AbortController();
  let completed = false;
  response.on("close", () => {                      // fires when the client leaves, or after the response ends
    stats.active -= 1;
    if (!completed) { stats.closedEarly += 1; controller.abort(); }
  });

  response.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-cache", connection: "keep-alive" });
  try {
    for (let id = 1; id <= 5; id += 1) {
      await sleep(15, undefined, { signal: controller.signal });
      const ok = response.write(`id: ${id}\nevent: tick\ndata: ${JSON.stringify({ n: id })}\n\n`);
      if (!ok) await once(response, "drain");        // respect backpressure
    }
    completed = true;
    stats.finished += 1;
    response.end("event: end\ndata: bye\n\n");
  } catch (error) {
    if (error.name !== "AbortError") throw error;      // an abort here means the client left: stop quietly
  }
});
server.listen(0, "127.0.0.1");
await once(server, "listening");
const url = `http://127.0.0.1:${server.address().port}/events`;

```

### Clients that read, leave and compete

One client reads everything, one leaves early, and a third is turned away.

```js {cont=true}
// A client that reads the whole stream.
async function readEvents(signal) {
  const response = await fetch(url, { signal });
  const decoder = new TextDecoder();
  const events = [];
  for await (const chunk of response.body) {
    for (const block of decoder.decode(chunk, { stream: true }).split("\n\n").filter(Boolean)) events.push(block.split("\n").find((line) => line.startsWith("event:")).slice(7));
  }
  return events;
}
console.log("a full stream:", await readEvents());

// A client that leaves after the first event.
const leaving = new AbortController();
const response = await fetch(url, { signal: leaving.signal });
const reader = response.body.getReader();
await reader.read();
leaving.abort();
await reader.read().catch(() => {});
await sleep(60);
console.log("after a client left early:", { closedEarly: stats.closedEarly, active: stats.active });

// Two clients fill the limit; a third is turned away with 503 instead of queueing without bound.
const first = fetch(url).then((r) => r.text());
const second = fetch(url).then((r) => r.text());
await sleep(10);
const third = await fetch(url);
console.log("third client while two streams are open:", third.status, third.headers.get("retry-after") && "(retry-after set)");
await Promise.all([first, second]);
await sleep(20);
console.log("final counters:", { opened: stats.opened, finished: stats.finished, closedEarly: stats.closedEarly, active: stats.active, maxActive: stats.maxActive });

server.close();
server.closeAllConnections();
await once(server, "close");
```

```text {filename="Output"}
a full stream: [ 'tick', 'tick', 'tick', 'tick', 'tick', 'end' ]
after a client left early: { closedEarly: 1, active: 0 }
third client while two streams are open: 503 (retry-after set)
final counters: { opened: 4, finished: 3, closedEarly: 1, active: 0, maxActive: 2 }
```

Read the results:
- The full stream delivered `tick` events and an `end` event. The client read it **incrementally**, chunk by chunk.
- When a client left, the server noticed through `response.on("close")` **before the stream had finished**, aborted its timer, and decreased the active count. Without this the loop would run on for a client that is gone.
- Beyond the limit of two streams, the server answered `503` with `Retry-After` instead of accepting unbounded work.

{{< part "ops" "Keeping long connections under control" >}}

- **Detect disconnects, always.** For every long response, listen for `close`, check `response.writableEnded` or `request.destroyed`, and **cancel the work** (database queries, file reads, upstream requests) through an `AbortController`. This is the difference between a server that survives a traffic spike and one that does not.
- **Cap concurrent streams** (per process, and per user). Return `503` with `Retry-After` or `429` when full. A bound is a design decision, not an error.
- **Send heartbeats on idle SSE connections.** A comment line (`: ping\n\n`) every 15 to 30 seconds keeps proxies from closing the connection for idleness, and it makes dead clients visible, because writes to a dead socket fail.
- **Proxies buffer.** Nginx and some CDNs buffer responses by default, which breaks live streams. Send `x-accel-buffering: no` (nginx), disable compression for event streams, and test the real path.
- **Set an idle time-out and a maximum lifetime.** A stream should not live forever. End it after a maximum time, and let the client reconnect (SSE does it by itself and can resume with `Last-Event-ID`).
- **Use `pipeline` for file downloads** (`pipeline(createReadStream(file), response)`), set `content-length` and `content-type`, and support `Range` requests if clients need resume. The pipeline destroys the file stream when the client leaves.
- **Do not hold memory per slow client.** With backpressure (`write()` returning `false`, `drain`, or `pipeline`), the buffer per client stays bounded. Without it, a slow reader costs you the whole response in memory.
- **Authenticate the stream once, and re-check on a schedule.** A long-lived connection can outlive a revoked token. Close it when the session ends.
- **Release resources in `finally`.** Database cursors, file handles and subscriptions must be closed whether the stream ended, failed or was abandoned.
- **For two-way real-time communication, use WebSockets** (with a library such as `ws`), which has the same concerns: heartbeats, limits and backpressure. Node.js `fetch` and `undici` also include a WebSocket client.
- **Shutdown takes streams into account.** `server.close()` waits for open streams. On `SIGTERM`, tell clients to reconnect (end the streams, or send a final event) after a grace period, then close the rest. The next module explains the sequence.

| Symptom | Likely cause | First action |
|---|---|---|
| Memory and sockets grow, work continues for gone clients | No disconnect handling | Listen for `close` and abort the work |
| Events arrive in bursts, not live | A proxy or compression buffers the response | Disable buffering, and send `x-accel-buffering: no` |
| Streams drop every minute | An idle time-out in a proxy or load balancer | Send heartbeats |
| The server is slow to shut down | Open streams keep it alive | End streams with a deadline, then `closeAllConnections()` |
| One user opens hundreds of streams | No per-user limit | Count and limit streams per user |

{{< part "impact" "What you can do now" >}}

- Stream responses with backpressure, and serve server-sent events.
- Detect disconnected clients and cancel their work, so that resources are released.
- Bound concurrency and lifetime of long connections, and plan for proxies and shutdown.

{{< callout type="exercise" title="Exercise: A heartbeat helper" >}}
Write `startHeartbeat(response, { intervalMs })` that writes the SSE comment line `: ping\n\n` to `response` every `intervalMs`, **stops itself** when the response closes (event `close`), and returns a function `stop()`. Test with a local server: connect with `fetch`, read for a short time, check that **at least two pings** were received, then abort the client, and check on the server side that the interval was **cleared** (the server must record that no more writes happen after `close`).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import http from "node:http";
import { once } from "node:events";
import { setTimeout as sleep } from "node:timers/promises";

function startHeartbeat(response, { intervalMs }) {
  const timer = setInterval(() => response.write(": ping\n\n"), intervalMs);
  const stop = () => clearInterval(timer);
  response.once("close", stop);
  return stop;
}

let writesAfterClose = 0;
let closedAt = null;
const server = http.createServer((request, response) => {
  response.writeHead(200, { "content-type": "text/event-stream" });
  const originalWrite = response.write.bind(response);
  response.write = (chunk, ...rest) => { if (closedAt) writesAfterClose += 1; return originalWrite(chunk, ...rest); };
  response.once("close", () => { closedAt = Date.now(); });
  startHeartbeat(response, { intervalMs: 10 });
});
server.listen(0, "127.0.0.1");
await once(server, "listening");

const controller = new AbortController();
const response = await fetch(`http://127.0.0.1:${server.address().port}/`, { signal: controller.signal });
const decoder = new TextDecoder();
let text = "";
const reader = response.body.getReader();
while ((text.match(/: ping/g) ?? []).length < 2) {
  const { value } = await reader.read();
  text += decoder.decode(value, { stream: true });
}
controller.abort();
await reader.read().catch(() => {});
await sleep(60);

assert.ok((text.match(/: ping/g) ?? []).length >= 2);
assert.ok(closedAt !== null, "the server noticed the disconnect");
assert.equal(writesAfterClose, 0, "no writes after the connection closed");
server.close();
server.closeAllConnections();
await once(server, "close");
console.log("the heartbeat runs while the client listens, and stops when it leaves");
```

</details>

{{< quiz id="sse1" q="How does a server notice that a client left a long response?" options="The response emits close before it has finished|The server receives a SIGTERM|fetch throws on the server" answer="0" explain="When the connection ends early, the response emits close. Use it to abort work and release resources." >}}

**Further reading**

- [MDN: Server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events)
- [Node.js documentation: http.Server request and header time-outs](https://nodejs.org/api/http.html#serverrequesttimeout)
- [Node.js documentation: Class Agent, keepAlive](https://nodejs.org/api/http.html#class-httpagent)
