---
title: "HTTP Clients and fetch"
linkTitle: "HTTP Clients and fetch"
description: "Call other services with the built-in fetch, set time-outs, handle status codes and network errors, stream response bodies, and reuse connections."
weight: 2
---

{{< part "concept" "Why a service must be a careful client" >}}

Most backends call other services: a payment provider, an internal API, an identity server. Every call can be **slow**, **fail**, return **unexpected data**, or **never answer**. How your service behaves then decides whether one broken dependency becomes your outage.

Node.js has the standard **`fetch`** built in (powered by the `undici` library). Things to know about it:
- `fetch` **rejects only on network failures** (DNS, refused connection, time-out, abort). A `404` or `500` is a **resolved** response, with `response.ok === false`. You must check `response.status` or `ok` yourself.
- The body is a **stream** and is consumed **once**: `await response.json()` or `.text()` reads it, and a second read throws. You must also **consume or cancel** an unused body, or the connection is not released.
- There is **no default time-out** for the whole request, so add one with `AbortSignal.timeout(ms)`.
- Connections are **pooled and reused** (keep-alive) automatically by the global dispatcher.

A good client call has a **deadline**, checks the **status**, validates the **body**, and decides what to **retry**.

{{< part "code" "A careful client against a misbehaving service" >}}

### A server with temporary failures

A local server plays an endpoint that works, one that redirects, and one that fails twice.

```js {output=auto}
import http from "node:http";
import { once } from "node:events";
import { setTimeout as sleep } from "node:timers/promises";

let flakyCalls = 0;
const server = http.createServer(async (request, response) => {
  const { pathname } = new URL(request.url, "http://x");
  if (pathname === "/ok") { response.writeHead(200, { "content-type": "application/json" }); response.end('{"id":1,"name":"Ada"}'); }
  else if (pathname === "/missing") { response.writeHead(404, { "content-type": "application/json" }); response.end('{"error":"no such user"}'); }
  else if (pathname === "/slow") { await sleep(500); response.end("late"); }
  else if (pathname === "/flaky") { flakyCalls += 1; response.writeHead(flakyCalls < 3 ? 503 : 200, { "retry-after": "0", "content-type": flakyCalls < 3 ? "text/plain" : "application/json" }); response.end(flakyCalls < 3 ? "busy" : '{"ok":true}'); }
  else if (pathname === "/redirect") { response.writeHead(302, { location: "/ok" }); response.end(); }
  else if (pathname === "/html") { response.writeHead(200, { "content-type": "text/html" }); response.end("<p>not json</p>"); }
  else if (pathname === "/echo-header") { response.end(request.headers["x-request-id"] ?? "none"); }
  else { response.writeHead(204); response.end(); }
});
server.listen(0, "127.0.0.1");
await once(server, "listening");
const base = `http://127.0.0.1:${server.address().port}`;

```

### A client with a timeout and status errors

getJson adds a timeout, checks the status, and throws a typed error.

```js {cont=true}
class HttpStatusError extends Error {
  constructor(response, body) { super(`HTTP ${response.status}`); this.status = response.status; this.body = body; }
}

async function getJson(path, { timeoutMs = 200, headers } = {}) {
  const response = await fetch(base + path, { signal: AbortSignal.timeout(timeoutMs), headers });
  if (!response.ok) throw new HttpStatusError(response, await response.text());           // consume the body: releases the connection
  if (!/^application\/json\b/.test(response.headers.get("content-type") ?? "")) {
    await response.body?.cancel();
    throw new TypeError(`expected JSON but got ${response.headers.get("content-type")}`);
  }
  return response.json();
}

console.log("success:", await getJson("/ok"));
console.log("404 resolves, it does not reject:", (await fetch(base + "/missing")).status);
for (const path of ["/missing", "/html", "/slow"]) {
  try { await getJson(path); } catch (error) { console.log(`${path} ->`, error.name, "|", error.status ?? error.message.slice(0, 40)); }
}
console.log("a refused connection:", await fetch("http://127.0.0.1:1/").catch((error) => `${error.name}: ${error.cause?.code}`));

console.log("redirects are followed:", (await fetch(base + "/redirect")).url.endsWith("/ok"), "| manual mode:", (await fetch(base + "/redirect", { redirect: "manual" })).status);
console.log("request headers:", await (await fetch(base + "/echo-header", { headers: { "x-request-id": "abc-123" } })).text());

const once1 = await fetch(base + "/ok");
await once1.text();
console.log("a body can be read only once:", await once1.text().catch((error) => error.name + ": " + error.message.slice(0, 20)));

```

### Retries and POST

Only temporary failures are retried, and a POST sends a JSON body.

```js {cont=true}
// Retry only temporary failures, with a short pause.
async function getWithRetry(path, attempts = 4) {
  for (let attempt = 1; ; attempt += 1) {
    try { return await getJson(path); } catch (error) {
      const temporary = error.status >= 500 || error.name === "TimeoutError" || error.cause?.code === "ECONNREFUSED";
      if (!temporary || attempt === attempts) throw error;
      await sleep(5 * attempt);
    }
  }
}
console.log("retried a 503 twice, then:", await getWithRetry("/flaky"), "| calls made:", flakyCalls);

const post = await fetch(base + "/anything", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ a: 1 }) });
console.log("POST with a JSON body:", post.status);

server.close();
server.closeAllConnections();
await once(server, "close");
```

```text {filename="Output"}
success: { id: 1, name: 'Ada' }
404 resolves, it does not reject: 404
/missing -> Error | 404
/html -> TypeError | expected JSON but got text/html
/slow -> TimeoutError | The operation was aborted due to timeout
a refused connection: TypeError: undefined
redirects are followed: true | manual mode: 302
request headers: abc-123
a body can be read only once: TypeError: Body is unusable: Bo
retried a 503 twice, then: { ok: true } | calls made: 3
POST with a JSON body: 204
```

Read the results:
- `404` **resolved** with `ok === false`. Only the refused connection and the time-out rejected, with `error.cause.code` or the `TimeoutError` name.
- `getJson` checks the status and the content type, and **consumes or cancels** the body in each failure branch.
- A second read of the same body failed, because a body is a one-shot stream.
- The retry helper retried only temporary failures (the `503`s), and gave up on others at once.

{{< part "ops" "Calling other services without surprises" >}}

- **Every call needs a deadline.** `AbortSignal.timeout(ms)` is one line. A call without it can hang for minutes and hold a request, a connection and memory. Make the time-out **shorter than your own caller's time-out**, so that you can still answer.
- **Check status and content type before parsing.** An error page in HTML breaks `response.json()` with a confusing error. Handle `4xx` (your mistake, do not retry) and `5xx` (their problem, retry carefully) differently.
- **Always consume or cancel the body.** An ignored body keeps the connection busy, and under load you run out of connections. `await response.text()` or `response.body.cancel()`.
- **Retry with care.** Retry only idempotent requests (`GET`, `PUT`, `DELETE`, or a `POST` with an idempotency key) and only temporary failures, with backoff, jitter and a limit, as in the concurrency lesson of the first tutorial. Respect `Retry-After`.
- **Limit concurrency per dependency.** Many parallel calls overwhelm the other service and your pool. Use a limit, and a circuit breaker for repeated failures.
- **Validate responses.** Data from another service is untrusted input: check types, ranges and required fields, and handle missing fields. Do not forward it unchanged to your own clients without thinking.
- **Beware of SSRF.** If a user can supply a URL that your server fetches (webhooks, image proxies, link previews), they can make your server call internal addresses such as `http://169.254.169.254/` (cloud metadata) or `http://localhost:5432`. Allow-list hosts, resolve the address and **reject private ranges** after DNS resolution, disable redirects or re-check them, and set size and time limits.
- **Do not log secrets.** Authorization headers, tokens in query strings and bodies with personal data must not appear in logs. Redact them.
- **Reuse connections.** The default dispatcher keeps connections alive. For fine control (pool size, pipelining, proxies, mock servers in tests), use `undici` directly (`Agent`, `request`, `MockAgent`).
- **Send a clear `User-Agent` and a request ID** header so that the other team can trace your calls, and propagate trace headers in a distributed system.
- **Test with a local server,** as this lesson does, or with `undici`'s `MockAgent`. Do not hit real services from tests.
- **Mind the proxy and TLS configuration.** Corporate proxies and custom certificate authorities need environment configuration (`NODE_EXTRA_CA_CERTS`, proxy settings), and **never** disable certificate validation (`NODE_TLS_REJECT_UNAUTHORIZED=0`) in production.

| Symptom | Likely cause | First action |
|---|---|---|
| `TimeoutError` / `AbortError` | The dependency is slow, or the deadline is too short | Look at the dependency's latency, add retries only if safe |
| `fetch failed` with `cause: ECONNREFUSED` / `ENOTFOUND` | Service down or DNS problem | Read `error.cause.code`, check the address and DNS |
| `Unexpected token '<'` from `json()` | An HTML error page was parsed | Check status and content type first |
| Connections pile up under load | Response bodies are never consumed | Always read or cancel the body |
| Your server fetches internal URLs for users | SSRF | Allow-list targets, block private addresses |

{{< part "impact" "What you can do now" >}}

- Use `fetch` with deadlines, status checks, validated bodies and safe retries.
- Handle the difference between network failures and HTTP error statuses.
- Recognise and prevent SSRF, leaked connections and unbounded retries.

{{< callout type="exercise" title="Exercise: A resilient JSON client" >}}
Write `createClient({ baseUrl, timeoutMs, retries })` returning `get(path)`. It must: send `accept: application/json`; reject with an error that has a `status` for non-2xx answers (reading the body, so the connection is released); retry **only** `GET` failures with status 502, 503, 504, a `TimeoutError`, or a connection error, up to `retries` extra attempts; and reject with `TypeError` for a non-JSON content type. Test with a local server that fails twice with `503`, then succeeds, one that always returns `404` (must make exactly one call), and one that returns HTML.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import http from "node:http";
import { once } from "node:events";
import { setTimeout as sleep } from "node:timers/promises";

function createClient({ baseUrl, timeoutMs = 500, retries = 2 }) {
  async function attempt(path) {
    const response = await fetch(baseUrl + path, { headers: { accept: "application/json" }, signal: AbortSignal.timeout(timeoutMs) });
    if (!response.ok) {
      const body = await response.text();
      throw Object.assign(new Error(`HTTP ${response.status}`), { status: response.status, body });
    }
    if (!/^application\/json\b/.test(response.headers.get("content-type") ?? "")) {
      await response.body?.cancel();
      throw new TypeError("expected a JSON response");
    }
    return response.json();
  }
  const temporary = (error) => [502, 503, 504].includes(error.status) || error.name === "TimeoutError" || ["ECONNREFUSED", "ECONNRESET"].includes(error.cause?.code);
  return {
    async get(path) {
      for (let tries = 0; ; tries += 1) {
        try { return await attempt(path); } catch (error) {
          if (tries >= retries || !temporary(error)) throw error;
          await sleep(5);
        }
      }
    },
  };
}

const calls = { flaky: 0, missing: 0 };
const server = http.createServer((request, response) => {
  if (request.url === "/flaky") { calls.flaky += 1; if (calls.flaky < 3) { response.writeHead(503); return response.end("busy"); } response.writeHead(200, { "content-type": "application/json" }); return response.end('{"ok":true}'); }
  if (request.url === "/missing") { calls.missing += 1; response.writeHead(404); return response.end("gone"); }
  response.writeHead(200, { "content-type": "text/html" });
  response.end("<p>hi</p>");
});
server.listen(0, "127.0.0.1");
await once(server, "listening");
const client = createClient({ baseUrl: `http://127.0.0.1:${server.address().port}`, retries: 2 });

assert.deepEqual(await client.get("/flaky"), { ok: true });
assert.equal(calls.flaky, 3);
await assert.rejects(client.get("/missing"), { status: 404, body: "gone" });
assert.equal(calls.missing, 1);
await assert.rejects(client.get("/html"), TypeError);
server.close();
server.closeAllConnections();
await once(server, "close");
console.log("the client retries temporary failures only");
```

</details>

{{< quiz id="fetch1" q="What does fetch do when the server answers 500?" options="It resolves, and you must check response.ok|It rejects with an error|It retries automatically" answer="0" explain="fetch rejects only for network failures. An HTTP error status is a normal response with ok set to false." >}}

**Further reading**

- [Node.js documentation: Fetch API](https://nodejs.org/api/globals.html#fetch)
- [MDN: Using the Fetch API](https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch)
- [Undici documentation](https://undici.nodejs.org/)
