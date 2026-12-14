---
title: "A JSON HTTP API"
linkTitle: "A JSON HTTP API"
description: "Build a small JSON API with the built-in http module: routing, body parsing, validation, status codes, error handling and tests with fetch."
weight: 2
---

{{< part "concept" "Why build it without a framework first" >}}

Frameworks such as Express, Fastify and Hono hide the work of a web service. Before you use one, build a small API with only `node:http`, so you know what the framework does for you: it **routes** a request to a handler, **parses** and **validates** input, chooses a **status code**, **serialises** the answer, and turns errors into responses.

An HTTP service has a small number of rules that matter:
- A request has a **method** (`GET`, `POST`), a **path**, **headers** and an optional **body**. The response has a **status code**, headers and a body.
- Use the right **status**: `200` OK, `201` Created, `204` No Content, `400` Bad Request (invalid input), `404` Not Found, `405` Method Not Allowed, `413` Payload Too Large, `415` Unsupported Media Type, `500` Internal Server Error.
- **Never trust the body.** Limit its size, check the content type, parse it inside a `try`, and validate each field.
- Return errors in **one consistent JSON shape**, such as `{ "error": { "code": "invalid_title", "message": "..." } }`.

The project is a small **notes API**: create a note, list notes, read, update and delete one, stored in memory. The server is built as a function (`createServer`) that returns an unstarted server, so that a test can start it on a random port.

A request goes through routing and validation to a handler and the store, and the server closes cleanly on SIGTERM.

```mermaid
flowchart LR
  C["Client"] --> R["Router: method and path"] --> V["Parse and validate JSON"] --> H["Handler and store"] --> J["JSON response with status"] --> C
```

{{< part "code" "The server, and a test that talks to it" >}}

### Errors, body reading and validation

A typed HTTP error, a body reader with a size limit, and strict validation of a note.

```js {output=auto}
import { createServer as createHttpServer } from "node:http";
import { once } from "node:events";
import { randomUUID } from "node:crypto";
import assert from "node:assert/strict";

const MAX_BODY = 1024;

class HttpError extends Error {
  constructor(status, code, message) { super(message); this.status = status; this.code = code; }
}

async function readJson(request) {
  if (!/^application\/json\b/.test(request.headers["content-type"] ?? "")) throw new HttpError(415, "unsupported_media_type", "send application/json");
  let size = 0;
  const chunks = [];
  for await (const chunk of request) {
    size += chunk.length;
    if (size > MAX_BODY) throw new HttpError(413, "payload_too_large", `body is limited to ${MAX_BODY} bytes`);
    chunks.push(chunk);
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8"));
  } catch {
    throw new HttpError(400, "invalid_json", "the body is not valid JSON");
  }
}

function validateNote(body, { partial = false } = {}) {
  if (typeof body !== "object" || body === null || Array.isArray(body)) throw new HttpError(400, "invalid_body", "the body must be a JSON object");
  const note = {};
  if ("title" in body || !partial) {
    if (typeof body.title !== "string" || body.title.trim() === "" || body.title.length > 80) throw new HttpError(400, "invalid_title", "title must be 1 to 80 characters");
    note.title = body.title.trim();
  }
  if ("done" in body) {
    if (typeof body.done !== "boolean") throw new HttpError(400, "invalid_done", "done must be true or false");
    note.done = body.done;
  }
  return note;                                    // only whitelisted fields: no mass assignment
}

```

### The request handler and routes

createServer returns an HTTP server whose handler routes by method and path, with one place for errors.

```js {cont=true}
export function createServer() {
  const notes = new Map();
  const send = (response, status, body) => {
    const text = body === undefined ? "" : JSON.stringify(body);
    response.writeHead(status, { "content-type": "application/json; charset=utf-8", "content-length": Buffer.byteLength(text) });
    response.end(text);
  };

  const handle = async (request, response) => {
    const url = new URL(request.url, "http://localhost");
    const [, collection, id, extra] = url.pathname.split("/");
    if (collection !== "notes" || extra !== undefined) throw new HttpError(404, "not_found", "no such route");

    if (id === undefined) {
      if (request.method === "GET") return send(response, 200, { notes: [...notes.values()] });
      if (request.method === "POST") {
        const note = { id: randomUUID(), done: false, ...validateNote(await readJson(request)) };
        notes.set(note.id, note);
        response.setHeader("location", `/notes/${note.id}`);
        return send(response, 201, note);
      }
      throw new HttpError(405, "method_not_allowed", "use GET or POST");
    }

    const note = notes.get(id);
    if (!note) throw new HttpError(404, "note_not_found", `no note ${id}`);
    if (request.method === "GET") return send(response, 200, note);
    if (request.method === "PATCH") {
      Object.assign(note, validateNote(await readJson(request), { partial: true }));
      return send(response, 200, note);
    }
    if (request.method === "DELETE") { notes.delete(id); return send(response, 204); }
    throw new HttpError(405, "method_not_allowed", "use GET, PATCH or DELETE");
  };

  return createHttpServer((request, response) => {
    handle(request, response).catch((error) => {
      if (error instanceof HttpError) return send(response, error.status, { error: { code: error.code, message: error.message } });
      console.error("unexpected error:", error);                         // log the details, never send them
      send(response, 500, { error: { code: "internal_error", message: "something went wrong" } });
    });
  });
}

```

### Start it and test with fetch

The test starts the server on a free port and calls it with fetch.

```js {cont=true}
// ---- A test that starts the server on a random port and uses fetch ----
const server = createServer();
server.listen(0, "127.0.0.1");
await once(server, "listening");
const base = `http://127.0.0.1:${server.address().port}`;
const call = async (method, path, body, headers = { "content-type": "application/json" }) => {
  const response = await fetch(base + path, { method, headers, body: body === undefined ? undefined : typeof body === "string" ? body : JSON.stringify(body) });
  const text = await response.text();
  return { status: response.status, body: text ? JSON.parse(text) : null, location: response.headers.get("location") };
};

const created = await call("POST", "/notes", { title: "  Buy milk  ", isAdmin: true });
console.log("create:", created.status, created.body.title, "| unknown field ignored:", "isAdmin" in created.body, "| location set:", created.location === `/notes/${created.body.id}`);
const id = created.body.id;
console.log("read:", (await call("GET", `/notes/${id}`)).body.title);
console.log("patch:", (await call("PATCH", `/notes/${id}`, { done: true })).body.done);
console.log("list:", (await call("GET", "/notes")).body.notes.length, "note(s)");
console.log("delete:", (await call("DELETE", `/notes/${id}`)).status, "| again:", (await call("GET", `/notes/${id}`)).status);

const errors = [
  ["empty title", () => call("POST", "/notes", { title: " " })],
  ["not JSON", () => call("POST", "/notes", "{oops")],
  ["wrong content type", () => call("POST", "/notes", "title=x", { "content-type": "text/plain" })],
  ["too large", () => call("POST", "/notes", { title: "x".repeat(2000) })],
  ["array body", () => call("POST", "/notes", [])],
  ["wrong method", () => call("PUT", "/notes")],
  ["unknown route", () => call("GET", "/users")],
];
for (const [name, send] of errors) {
  const { status, body } = await send();
  console.log(`${name}: ${status} ${body.error.code}`);
}

server.close();
await once(server, "close");
console.log("server closed");
```

```text {filename="Output"}
create: 201 Buy milk | unknown field ignored: false | location set: true
read: Buy milk
patch: true
list: 1 note(s)
delete: 204 | again: 404
empty title: 400 invalid_title
not JSON: 400 invalid_json
wrong content type: 415 unsupported_media_type
too large: 413 payload_too_large
array body: 400 invalid_body
wrong method: 405 method_not_allowed
unknown route: 404 not_found
server closed
```

Read the results:
- The server returned `201` with a `Location` header on create, and `204` with no body on delete.
- The field `isAdmin` was **ignored**, because `validateNote` copies only the fields it knows.
- Every error has the same JSON shape and the right status, and the unexpected-error branch hides details from the client.
- The test used port `0`, so the operating system chose a free port, and the server was closed at the end.

{{< part "ops" "What this service still needs for production" >}}

- **Limits and time-outs.** Besides the body limit, set `server.requestTimeout`, `server.headersTimeout` and `server.keepAliveTimeout`, so that slow or silent clients cannot hold connections forever.
- **Authentication and authorisation.** This API has none. Anyone who can reach it can read and delete notes. Add authentication, and check that the caller **owns** the note on each request.
- **Real storage.** The `Map` is lost on restart and is not shared between processes. Use a database, and make writes safe against concurrent updates.
- **Validation with a schema.** Hand-written checks are fine for three fields. For many routes, use a schema library (Zod, Ajv, TypeBox) that also produces documentation.
- **Structured logging with a request ID.** Log one JSON line per request (method, path, status, duration, request ID) and return the ID in a header, so you can follow a request through the system.
- **CORS and security headers** matter when a browser calls the API. Set them deliberately (no `*` for credentials).
- **Do not leak internals.** The `500` answer is generic, and the details go to the log. Keep stack traces out of responses.
- **Graceful shutdown.** On `SIGTERM`, stop accepting connections with `server.close()`, finish the requests in flight, then exit. The next module explains the details.
- **Use a framework when the route table grows.** Frameworks add routing, middleware, schema validation and a plugin ecosystem. You now know what they are doing.
- **Write the API contract down.** Describe the routes, bodies and errors in an OpenAPI file, so that clients and tests share one source of truth.

| Symptom | Likely cause | First action |
|---|---|---|
| Clients get `404` for valid routes | Trailing slash or wrong base path | Normalise the path, and log the request URL |
| `413` for normal bodies | The body limit is too small | Raise it deliberately, per route |
| The process crashes on a bad request | An error thrown outside the handler's `catch` | Wrap the handler, and handle `error` events |
| The test fails with `EADDRINUSE` | A fixed port in tests | Listen on port `0` |

{{< part "impact" "What you can do now" >}}

- Build a JSON API with `node:http`: routing, parsing, validation, status codes and consistent errors.
- Test a server end to end with `fetch` on a random port.
- List what a production service still needs: authentication, limits, storage, logging and shutdown.

{{< callout type="exercise" title="Exercise: Add a search route and a rate limit" >}}
Extend the idea with a small, separate handler factory `createHandler()` (no server needed) for `GET /search?q=<text>&limit=<n>`. It searches an in-memory array of note titles (case-insensitive substring), returns `{ results: [...] }` with at most `limit` items (default `5`, maximum `20`), answers `400` with `error.code` `invalid_limit` for a bad limit, and `400` `missing_query` when `q` is empty. Test it by starting it as a real server on port `0` and calling it with `fetch`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";

function createHandler(titles) {
  return (request, response) => {
    const url = new URL(request.url, "http://localhost");
    const reply = (status, body) => {
      const text = JSON.stringify(body);
      response.writeHead(status, { "content-type": "application/json", "content-length": Buffer.byteLength(text) });
      response.end(text);
    };
    if (request.method !== "GET" || url.pathname !== "/search") return reply(404, { error: { code: "not_found" } });
    const q = (url.searchParams.get("q") ?? "").trim().toLowerCase();
    if (!q) return reply(400, { error: { code: "missing_query" } });
    const rawLimit = url.searchParams.get("limit") ?? "5";
    const limit = Number(rawLimit);
    if (!/^\d+$/.test(rawLimit) || limit < 1 || limit > 20) return reply(400, { error: { code: "invalid_limit" } });
    reply(200, { results: titles.filter((title) => title.toLowerCase().includes(q)).slice(0, limit) });
  };
}

const server = createServer(createHandler(["Buy milk", "Milk the cow", "Write tests", "Milkshake recipe"]));
server.listen(0, "127.0.0.1");
await once(server, "listening");
const base = `http://127.0.0.1:${server.address().port}`;
const get = async (path) => { const r = await fetch(base + path); return { status: r.status, body: await r.json() }; };

assert.deepEqual(await get("/search?q=MILK"), { status: 200, body: { results: ["Buy milk", "Milk the cow", "Milkshake recipe"] } });
assert.deepEqual((await get("/search?q=milk&limit=2")).body.results, ["Buy milk", "Milk the cow"]);
assert.equal((await get("/search?q=")).body.error.code, "missing_query");
assert.equal((await get("/search")).status, 400);
for (const limit of ["0", "21", "abc", "-1"]) assert.equal((await get(`/search?q=a&limit=${limit}`)).body.error.code, "invalid_limit");
assert.equal((await get("/other")).status, 404);

server.close();
await once(server, "close");
console.log("search route behaves");
```

</details>

{{< quiz id="api1" q="Which status code fits a request body that is not valid JSON?" options="400|404|500" answer="0" explain="400 Bad Request tells the client that its input is wrong. 500 would claim that the server failed, which is not true." >}}

**Further reading**

- [Node.js documentation: http](https://nodejs.org/api/http.html)
- [MDN: HTTP response status codes](https://developer.mozilla.org/en-US/docs/Web/HTTP/Status)
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110)
