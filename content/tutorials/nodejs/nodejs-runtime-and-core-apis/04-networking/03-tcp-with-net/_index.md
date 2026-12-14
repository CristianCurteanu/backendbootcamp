---
title: "TCP with the net Module"
linkTitle: "TCP with the net Module"
description: "Build TCP servers and clients with node:net, frame messages on a byte stream, handle errors and idle time-outs, and see what HTTP adds on top."
weight: 3
---

{{< part "concept" "Why TCP, and why framing is your job" >}}

**TCP** gives two programs a reliable, ordered **stream of bytes**. It does not give them **messages**. If a client sends `"hello"` and then `"world"`, the server may receive `"helloworld"` in one chunk, or `"hel"` and `"loworld"`, because TCP is free to merge and split data. Every protocol on top of TCP (HTTP, Redis, SMTP, PostgreSQL) therefore defines **framing**: how to find where one message ends. The common choices are a **delimiter** (a newline), a **length prefix** (as in the buffer lesson), or a structure that implies the end.

`node:net` is the TCP layer of Node.js:
- `net.createServer(onConnection)` listens. Each connection is a **`net.Socket`**, which is a **Duplex stream**.
- `net.createConnection({ host, port })` connects as a client.
- A socket has `error`, `close`, `end` and `timeout` events, and all the stream behaviour you know: backpressure (`write()` returning `false`), `pipeline`, and `for await`.

TCP connections can be **half-closed**: one side calls `end()` (it has nothing more to send) and can still read. A socket that dies without a proper close (a crashed host, a dropped network) produces no event at all for a long time, unless you use **time-outs** or **keep-alive** probes.

{{< part "code" "A line-based protocol server and client" >}}

### A line-based protocol server

A tiny store server answers SET, GET and QUIT, one reply per line.

```js {output=auto}
import net from "node:net";
import { once } from "node:events";
import { createInterface } from "node:readline";

// A tiny line protocol: "SET key value", "GET key", "QUIT". One reply line per command.
function createStoreServer() {
  const store = new Map();
  const server = net.createServer((socket) => {
    socket.setEncoding("utf8");
    socket.setTimeout(500, () => socket.end("-ERR idle time-out\n"));            // close idle clients
    socket.on("error", () => {});                                                 // a reset must not crash the server
    const lines = createInterface({ input: socket, crlfDelay: Infinity, });       // framing: lines, even when split across packets
    lines.on("line", (line) => {
      if (line.length > 200) { socket.end("-ERR line too long\n"); return; }
      const [command, key, ...rest] = line.split(" ");
      if (command === "SET" && key) { store.set(key, rest.join(" ")); socket.write("+OK\n"); }
      else if (command === "GET" && key) socket.write(store.has(key) ? `$${store.get(key)}\n` : "$-1\n");
      else if (command === "QUIT") socket.end("+BYE\n");
      else socket.write("-ERR unknown command\n");
    });
  });
  return server;
}

const server = createStoreServer();
server.listen(0, "127.0.0.1");
await once(server, "listening");
const { port } = server.address();

```

### Talk to it, in pieces

Commands in one write, and commands split across writes, still give the same answers.

```js {cont=true}
async function talk(input, { split = false } = {}) {
  const socket = net.createConnection({ host: "127.0.0.1", port });
  socket.setEncoding("utf8");
  await once(socket, "connect");
  if (split) for (const piece of input.match(/.{1,3}/gs)) { socket.write(piece); await new Promise((r) => setTimeout(r, 1)); }
  else socket.write(input);
  let received = "";
  for await (const chunk of socket) received += chunk;                            // ends when the server closes
  return received.trimEnd().split("\n");
}

console.log("commands in one write:", await talk("SET color blue\nGET color\nGET nothing\nQUIT\n"));
console.log("the same bytes in 3-byte pieces:", await talk("SET shape round\nGET shape\nQUIT\n", { split: true }));
console.log("pipelined state is shared between connections:", await talk("GET color\nBAD\nQUIT\n"));
console.log("an over-long line:", await talk("x".repeat(300) + "\n"));

```

### Timeouts, refusals and clean closing

Idle connections, a refused connection and a clean QUIT.

```js {cont=true}
const idle = net.createConnection({ host: "127.0.0.1", port });
idle.setEncoding("utf8");
await once(idle, "connect");
let message = "";
for await (const chunk of idle) message += chunk;
console.log("an idle client is closed by the server:", message.trim());

const refused = net.createConnection({ host: "127.0.0.1", port: 1 });
const [error] = await once(refused, "error");
console.log("connecting to a closed port:", error.code);

const socket = net.createConnection({ host: "127.0.0.1", port });
await once(socket, "connect");
console.log("socket info:", { remoteIsLocal: socket.remoteAddress === "127.0.0.1", family: socket.remoteFamily, hasLocalPort: socket.localPort > 0, bytesWrittenBefore: socket.bytesWritten });
socket.end();
await once(socket, "close");

server.close();
await once(server, "close");
console.log("server closed");
```

```text {filename="Output"}
commands in one write: [ '+OK', '$blue', '$-1', '+BYE' ]
the same bytes in 3-byte pieces: [ '+OK', '$round', '+BYE' ]
pipelined state is shared between connections: [ '$blue', '-ERR unknown command', '+BYE' ]
an over-long line: [ '-ERR line too long' ]
an idle client is closed by the server: -ERR idle time-out
connecting to a closed port: ECONNREFUSED
socket info: {
  remoteIsLocal: true,
  family: 'IPv4',
  hasLocalPort: true,
  bytesWrittenBefore: 0
}
server closed
```

Read the results:
- The protocol worked the same whether the commands arrived in one packet or in 3-byte pieces. `readline` did the **framing**: it joined pieces and split on newlines.
- The server closes idle clients with a time-out, and rejects a line that is too long, so one client cannot hold memory forever.
- A closed port gives `ECONNREFUSED` immediately. This is the error that a client sees when a service is down.

{{< part "ops" "TCP in production" >}}

- **Never assume message boundaries.** Always frame: delimiter, length prefix or a protocol that defines it. Test with data split into single bytes and with many messages in one chunk.
- **Limit message and buffer sizes.** A client that sends data without ever sending a newline, or a length field that says 4 GB, must not be able to exhaust your memory. Enforce a maximum.
- **Set time-outs.** `socket.setTimeout` for idleness, and connect time-outs in clients (`AbortSignal.timeout` with `net.connect` in recent versions, or your own timer). Without them, half-dead connections accumulate.
- **Use keep-alive probes** (`socket.setKeepAlive(true, delay)`) to detect peers that disappeared without closing. Application-level pings are better when the protocol allows them.
- **Handle `error` on every socket.** Resets (`ECONNRESET`), broken pipes (`EPIPE`) and time-outs are **normal** on networks. An unhandled socket `error` crashes the process. Log at a low level, and clean up.
- **Respect backpressure.** `socket.write()` returning `false` means the peer reads slowly. Pause the source, or use `pipeline`. Otherwise one slow reader fills your memory.
- **Limit connections.** `server.maxConnections` caps the number, and a process-level limit on file descriptors (`ulimit -n`) is a hard ceiling. Each connection is a file descriptor.
- **Close properly.** `socket.end()` sends a clean close after the buffered data. `socket.destroy()` drops it at once. On shutdown, stop accepting (`server.close()`), end existing connections after a grace period, and then destroy the rest.
- **Bind deliberately.** Listen on `127.0.0.1` for local-only services, and on `0.0.0.0` only when you intend to accept outside traffic. A development service bound to all interfaces is a frequent incident.
- **Encrypt traffic that leaves the host.** Plain TCP is readable and modifiable on the network. Use `node:tls` (the same API with certificates), or terminate TLS in a proxy or mesh.
- **Prefer an existing protocol and library.** Writing a custom protocol is good for learning and for rare needs. Otherwise use HTTP, gRPC, a message broker or a database driver, which have solved framing, versioning and security.
- **Test with `nc` and `tcpdump`/Wireshark.** `nc 127.0.0.1 PORT` lets you type commands. A packet capture shows what really crosses the wire.

| Symptom | Likely cause | First action |
|---|---|---|
| Messages arrive merged or cut | No framing | Add a delimiter or length prefix, and reassemble |
| `ECONNRESET` / `EPIPE` in logs | The peer closed or crashed | Handle `error`, treat as normal, clean up |
| Connections never go away | No idle time-out or keep-alive | Add `setTimeout`/`setKeepAlive` |
| `EMFILE` / `accept` fails | File descriptor limit reached | Limit connections, raise `ulimit -n` with care |
| `ECONNREFUSED` | Nothing listens on that address and port | Check the service, the address and the firewall |

{{< part "impact" "What you can do now" >}}

- Build TCP servers and clients with `node:net`, and frame messages on a byte stream.
- Handle idle time-outs, resets, half-close, oversized input and backpressure.
- Explain what HTTP and other protocols add on top of TCP.

{{< callout type="exercise" title="Exercise: A length-prefixed echo with a limit" >}}
Write `createEchoServer({ maxFrame })` using `net`, where each message is a 2-byte big-endian length plus a UTF-8 payload (use the `FrameParser` idea from the buffer lesson inline). The server replies with the same payload **upper-cased**, framed the same way. A frame longer than `maxFrame` makes the server **close the connection** without a reply. Test with a client that sends two frames in one write, a frame split into single bytes, and an oversized frame.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import net from "node:net";
import { once } from "node:events";
import { setTimeout as sleep } from "node:timers/promises";

const frame = (text) => { const body = Buffer.from(text); const head = Buffer.alloc(2); head.writeUInt16BE(body.length); return Buffer.concat([head, body]); };

function createEchoServer({ maxFrame = 100 } = {}) {
  return net.createServer((socket) => {
    let pending = Buffer.alloc(0);
    socket.on("error", () => {});
    socket.on("data", (chunk) => {
      pending = Buffer.concat([pending, chunk]);
      while (pending.length >= 2) {
        const length = pending.readUInt16BE(0);
        if (length > maxFrame) { socket.destroy(); return; }
        if (pending.length < 2 + length) return;
        socket.write(frame(pending.toString("utf8", 2, 2 + length).toUpperCase()));
        pending = pending.subarray(2 + length);
      }
    });
  });
}

async function exchange(port, writer, expectedReplies) {
  const socket = net.createConnection({ host: "127.0.0.1", port });
  await once(socket, "connect");
  const replies = [];
  let buffer = Buffer.alloc(0);
  let enough;
  const gotAll = new Promise((resolve) => { enough = resolve; });
  const closed = once(socket, "close");
  socket.on("error", () => {});
  socket.on("data", (chunk) => {
    buffer = Buffer.concat([buffer, chunk]);
    while (buffer.length >= 2 && buffer.length >= 2 + buffer.readUInt16BE(0)) {
      const length = buffer.readUInt16BE(0);
      replies.push(buffer.toString("utf8", 2, 2 + length));
      buffer = buffer.subarray(2 + length);
    }
    if (replies.length >= expectedReplies) enough();
  });
  await writer(socket);
  await Promise.race([gotAll, sleep(100)]);            // for an expected 0 replies, wait a moment to see whether any arrive
  socket.destroy();
  await closed;
  return replies;
}

const server = createEchoServer({ maxFrame: 20 });
server.listen(0, "127.0.0.1");
await once(server, "listening");
const { port } = server.address();

assert.deepEqual(await exchange(port, (s) => s.write(Buffer.concat([frame("ab"), frame("héllo")])), 2), ["AB", "HÉLLO"]);
assert.deepEqual(await exchange(port, async (s) => { for (const byte of frame("slow")) { s.write(Buffer.from([byte])); await new Promise((r) => setTimeout(r, 1)); } }, 1), ["SLOW"]);
assert.deepEqual(await exchange(port, (s) => s.write(frame("x".repeat(21))), 0), []);
server.close();
await once(server, "close");
console.log("framed messages are echoed, and an oversized frame closes the connection");
```

</details>

{{< quiz id="tcp1" q="Why must a TCP protocol define message framing?" options="TCP delivers a byte stream and may merge or split writes|TCP drops messages|TCP encrypts messages" answer="0" explain="TCP guarantees order and delivery of bytes, not message boundaries, so the protocol must say where a message ends." >}}

**Further reading**

- [Node.js documentation: net](https://nodejs.org/api/net.html)
- [RFC 9293: Transmission Control Protocol](https://www.rfc-editor.org/rfc/rfc9293)
- [Node.js documentation: net.Socket](https://nodejs.org/api/net.html#class-netsocket)
