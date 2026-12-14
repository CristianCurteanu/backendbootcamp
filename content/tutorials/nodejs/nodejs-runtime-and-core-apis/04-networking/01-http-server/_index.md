---
title: "The HTTP Server"
linkTitle: "The HTTP Server"
description: "Understand how node:http turns bytes into request and response objects, read bodies safely, stream responses, and set protective time-outs."
weight: 1
---

{{< part "concept" "Why know the layer under the framework" >}}

Express, Fastify and every other Node.js web framework are built on **`node:http`**. When something strange happens (a hanging request, a truncated upload, a missing header), the explanation is in this layer, so it is worth knowing.

A Node.js HTTP server works like this:
1. `http.createServer(handler)` creates a server. It listens on a **TCP** socket, and an HTTP parser turns incoming bytes into messages.
2. For each request, it calls `handler(request, response)`.
3. **`request`** (an `IncomingMessage`) is a **Readable stream** of the body, with `method`, `url` and **`headers`** (names are lower-cased).
4. **`response`** (a `ServerResponse`) is a **Writable stream**. You set the status and headers (`writeHead`), write the body, and call **`end()`**. If you never call `end()`, the client waits forever.

Three facts that surprise newcomers: header names are lower-case in Node.js, the **body is a stream** that you must read (or the connection can stall), and the server keeps a **connection alive** for several requests unless you tell it otherwise.

The server accepts a connection, parses the request, runs your handler, and writes the response.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as http.createServer
  C->>S: TCP connect and HTTP request
  S->>S: parse headers, call handler(req, res)
  S-->>C: res.writeHead and res.end(body)
```

{{< part "code" "A server that shows what it received" >}}

### The server and its routes

One handler routes echo, headers and stream requests, and answers 404 for the rest.

```js {output=auto}
import http from "node:http";
import { once } from "node:events";
import { pipeline } from "node:stream/promises";
import { Readable } from "node:stream";

const server = http.createServer(async (request, response) => {
  const url = new URL(request.url, `http://${request.headers.host}`);

  if (url.pathname === "/echo" && request.method === "POST") {
    let size = 0;
    const chunks = [];
    for await (const chunk of request) {
      size += chunk.length;
      if (size > 64) {                                            // refuse bodies that are too large, and stop reading
        response.writeHead(413, { connection: "close" });
        response.end();
        request.destroy();
        return;
      }
      chunks.push(chunk);
    }
    response.writeHead(200, { "content-type": "application/json" });
    response.end(JSON.stringify({ method: request.method, type: request.headers["content-type"], bytes: size, text: Buffer.concat(chunks).toString() }));
    return;
  }

  if (url.pathname === "/headers") {
    response.setHeader("x-served-by", "demo");
    response.setHeader("set-cookie", ["a=1; HttpOnly", "b=2; HttpOnly"]);       // an array sends two headers
    response.writeHead(200, { "content-type": "text/plain; charset=utf-8" });
    response.end(`host header seen: ${request.headers.host === `127.0.0.1:${server.address().port}`}\nuser-agent seen: ${typeof request.headers["user-agent"]}\nquery: ${url.searchParams.get("q")}`);
    return;
  }

  if (url.pathname === "/stream") {                                          // a streamed response: chunked transfer encoding
    response.writeHead(200, { "content-type": "text/plain" });
    await pipeline(Readable.from(["one\n", "two\n", "three\n"]), response);
    return;
  }

  response.writeHead(404, { "content-type": "text/plain" });
  response.end("not found");
});

server.listen(0, "127.0.0.1");
await once(server, "listening");
```

### Call every route

fetch calls each route and prints what came back.

```js {cont=true}
const base = `http://127.0.0.1:${server.address().port}`;

const echo = await fetch(`${base}/echo`, { method: "POST", headers: { "content-type": "text/plain" }, body: "hello server" });
console.log("echo:", echo.status, await echo.json());

const big = await fetch(`${base}/echo`, { method: "POST", body: "x".repeat(500) }).then((r) => r.status, (error) => `connection error: ${error.cause?.code ?? error.message}`);
console.log("a body over the limit:", big);

const headers = await fetch(`${base}/headers?q=a%20b`);
console.log("headers route:", headers.status, "| x-served-by:", headers.headers.get("x-served-by"), "| cookies:", headers.headers.getSetCookie().length, "|", (await headers.text()).split("\n").join(" | "));

const streamed = await fetch(`${base}/stream`);
console.log("streamed response:", streamed.headers.get("transfer-encoding"), JSON.stringify(await streamed.text()));

console.log("unknown route:", (await fetch(`${base}/nope`)).status);

console.log("server timeouts (ms):", { requestTimeout: server.requestTimeout, headersTimeout: server.headersTimeout, keepAliveTimeout: server.keepAliveTimeout });
server.close();
server.closeAllConnections();
await once(server, "close");
console.log("closed");
```

```text {filename="Output"}
echo: 200 { method: 'POST', type: 'text/plain', bytes: 12, text: 'hello server' }
a body over the limit: 413
headers route: 200 | x-served-by: demo | cookies: 2 | host header seen: true | user-agent seen: string | query: a b
streamed response: chunked "one\ntwo\nthree\n"
unknown route: 404
server timeouts (ms): {
  requestTimeout: 300000,
  headersTimeout: 60000,
  keepAliveTimeout: 5000
}
closed
```

Read the results:
- Node.js lower-cased the header names, and the handler read the body with `for await`, because the request is a stream.
- A body over the limit was refused with `413`, and the connection was destroyed so that the rest of the body is not read.
- The streamed answer had no `content-length`. Node.js used **chunked transfer encoding**, so it could send data before it knew the full size.
- The server has default **time-outs**, which protect it from slow clients.

{{< part "ops" "Running `node:http` in production" >}}

- **Set the time-outs on purpose.** `requestTimeout` (the whole request must arrive in time), `headersTimeout` (a client that sends headers very slowly, a "slowloris" attack), and `keepAliveTimeout` (idle connections). Put a reverse proxy or load balancer in front, and make the Node.js `keepAliveTimeout` **longer** than the proxy's idle time-out, or the proxy reuses a connection that Node.js just closed and clients see random `502` errors.
- **Limit the body size** before you read it: check `content-length`, and **count bytes** while reading (clients can lie or use chunked bodies). Reject with `413`, and destroy the request.
- **Always end the response.** A code path that returns without `end()` leaves a hanging connection that holds memory and a socket. Use one place for the final response, and test every branch.
- **Never send a response twice.** Writing after `end()` throws `ERR_STREAM_WRITE_AFTER_END`, and setting headers after sending them throws `ERR_HTTP_HEADERS_SENT`. Return after you respond.
- **Handle `error` on the request and the response.** A client that disconnects mid-request produces `aborted`/`error`/`close` events. Stop work when `request.destroyed` or when the response closes (`response.on("close")`), and cancel downstream work with an `AbortController`.
- **Do not trust headers.** `host`, `x-forwarded-for` and `x-forwarded-proto` are set by the client unless a trusted proxy overwrites them. Decide which proxy you trust before you use them for security decisions.
- **Set security headers and the right content type.** Use `content-type` with a charset, `x-content-type-options: nosniff`, and the headers that fit your app. Never reflect user input into headers without validation (header injection).
- **Use `server.close()` for graceful stop,** and `closeIdleConnections()` or `closeAllConnections()` to end keep-alive connections that would otherwise delay the shutdown (the signals lesson explains the full sequence).
- **Compress carefully.** Compress text responses with `zlib` streams if no proxy does it, with a level suited to your CPU budget, and not for already compressed formats.
- **Know the limits of `node:http`.** It handles HTTP/1.1. For HTTP/2 use `node:http2`, and for TLS use `node:https`. In most deployments TLS and HTTP/2 end at the proxy.

| Symptom | Likely cause | First action |
|---|---|---|
| Random `502` from the load balancer after idle periods | Node.js closes keep-alive connections before the proxy does | Set `keepAliveTimeout` above the proxy's idle time-out |
| Requests hang forever | A code path never calls `response.end()` | Add a final `end()`, and a server-side time-out |
| `ERR_HTTP_HEADERS_SENT` | Responding twice, or setting headers after writing | Return after responding |
| Memory grows with large uploads | The body is collected into memory | Stream to disk or storage, enforce a size limit |
| Slow clients exhaust connections | No header or request time-outs | Set `headersTimeout` and `requestTimeout`, use a proxy |

{{< part "impact" "What you can do now" >}}

- Explain how `node:http` maps sockets to request and response streams.
- Read bodies and headers safely, stream responses, and enforce limits.
- Choose the time-outs and shutdown behaviour that protect a server.

{{< callout type="exercise" title="Exercise: A request logger with timing" >}}
Write `createLoggedServer(handler, log)` that returns an `http.Server` which calls `log(entry)` once per request, **after the response has finished**, with `{ method, path, status, bytes, ms }`. The `bytes` value is the number of body bytes written (count them by wrapping `response.write` and `response.end`), and `ms` must be a non-negative number. Test with `fetch` against a handler that returns `200` with a body, `404` with another body, and a streamed response, and check the logged entries.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import http from "node:http";
import { once } from "node:events";

function createLoggedServer(handler, log) {
  return http.createServer((request, response) => {
    const start = performance.now();
    let bytes = 0;
    const originalWrite = response.write.bind(response);
    const originalEnd = response.end.bind(response);
    const count = (chunk) => { if (chunk && typeof chunk !== "function") bytes += Buffer.byteLength(chunk); };
    response.write = (chunk, ...rest) => { count(chunk); return originalWrite(chunk, ...rest); };
    response.end = (chunk, ...rest) => { count(chunk); return originalEnd(chunk, ...rest); };
    response.on("finish", () => {
      log({ method: request.method, path: new URL(request.url, "http://x").pathname, status: response.statusCode, bytes, ms: performance.now() - start });
    });
    handler(request, response);
  });
}

const entries = [];
const server = createLoggedServer((request, response) => {
  if (request.url === "/ok") { response.writeHead(200); response.end("hello"); }
  else if (request.url === "/stream") { response.writeHead(200); response.write("abc"); response.write("de"); response.end("f"); }
  else { response.writeHead(404); response.end("nope!"); }
}, (entry) => entries.push(entry));

server.listen(0, "127.0.0.1");
await once(server, "listening");
const base = `http://127.0.0.1:${server.address().port}`;
for (const path of ["/ok", "/stream", "/missing"]) await (await fetch(base + path)).text();
await new Promise((resolve) => setTimeout(resolve, 20));

assert.deepEqual(entries.map(({ method, path, status, bytes }) => ({ method, path, status, bytes })), [
  { method: "GET", path: "/ok", status: 200, bytes: 5 },
  { method: "GET", path: "/stream", status: 200, bytes: 6 },
  { method: "GET", path: "/missing", status: 404, bytes: 5 },
]);
assert.ok(entries.every((entry) => entry.ms >= 0));
server.close();
server.closeAllConnections();
await once(server, "close");
console.log("one log entry per finished request");
```

</details>

{{< quiz id="http1" q="What must a request handler always do with the response?" options="End it exactly once|Write at least two chunks|Close the server" answer="0" explain="If the response is never ended, the client waits forever. Ending or setting headers twice throws an error." >}}

**Further reading**

- [Node.js documentation: http](https://nodejs.org/api/http.html)
- [RFC 9112: HTTP/1.1](https://www.rfc-editor.org/rfc/rfc9112)
- [Node.js documentation: Anatomy of an HTTP transaction](https://nodejs.org/en/learn/http/anatomy-of-an-http-transaction)
