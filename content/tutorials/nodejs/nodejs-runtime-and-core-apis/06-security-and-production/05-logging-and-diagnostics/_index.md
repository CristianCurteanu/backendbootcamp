---
title: "Logging and Diagnostics"
linkTitle: "Logging and Diagnostics"
description: "Write structured JSON logs with levels, request-scoped fields through AsyncLocalStorage and redacted secrets, and learn the built-in diagnostics for production."
weight: 5
---

{{< part "concept" "Logs that machines can read" >}}

`console.log("user 42 failed to log in")` is easy for people, and hard for a log system to filter. **Structured logging** writes one **JSON object per line** with a message and fields: `{"level":"warn","msg":"login failed","userId":42}`. Tools can then search, count and alert on fields.

What a good logger provides:
- **Levels** (`debug`, `info`, `warn`, `error`) and a minimum level, so production is quiet and an investigation can turn on `debug`.
- **Bindings**: a **child logger** with fixed fields (`service`, `requestId`) added to every line.
- **Redaction**: secrets such as passwords, tokens and authorization headers are replaced before they reach the output.
- **Errors serialized properly**: the message, the stack and the `cause` chain, since `JSON.stringify(error)` gives `{}`.
- **A request ID** on every line of one request. In Node.js, **`AsyncLocalStorage`** carries a value through all the `await`s of one request, so deep code can log with the right ID without passing it around.

Write logs to **standard output** and let the platform collect them (Docker, Kubernetes, systemd). In production use a proven logger such as **pino**, which is fast and has these features. This lesson builds a small one so you see how it works, and the same ideas apply.

AsyncLocalStorage carries the request ID through every await, so each log line can include it.

```mermaid
flowchart LR
  R["Request arrives"] --> A["als.run({ requestId })"] --> H["handler"] --> D["await deep function"] --> L["logger.info reads the store: requestId added"]
```

{{< part "code" "A small structured logger with context and redaction" >}}

### The logger

Levels, redaction, error serialization and child loggers in about thirty lines.

```js {output=auto}
import { AsyncLocalStorage } from "node:async_hooks";

const LEVELS = { debug: 10, info: 20, warn: 30, error: 40 };
const SECRET_KEYS = new Set(["password", "token", "authorization", "apikey"]);
const context = new AsyncLocalStorage();

function serializeError(error) {
  return { type: error.name, message: error.message, ...(error.cause ? { cause: serializeError(error.cause) } : {}) };
}

function redact(value) {
  if (value instanceof Error) return serializeError(value);
  if (Array.isArray(value)) return value.map(redact);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value).map(([key, inner]) => [key, SECRET_KEYS.has(key.toLowerCase()) ? "[REDACTED]" : redact(inner)]));
  }
  return value;
}

function createLogger({ level = "info", bindings = {}, write }) {
  const log = (name, message, fields = {}) => {
    if (LEVELS[name] < LEVELS[level]) return;
    const line = { level: name, msg: message, ...bindings, ...context.getStore(), ...redact(fields) };
    write(JSON.stringify(line));
  };
  return {
    debug: (message, fields) => log("debug", message, fields),
    info: (message, fields) => log("info", message, fields),
    warn: (message, fields) => log("warn", message, fields),
    error: (message, fields) => log("error", message, fields),
    child: (more) => createLogger({ level, bindings: { ...bindings, ...more }, write }),
  };
}

```

### Use it

Log at several levels and see redaction and child fields.

```js {cont=true}
const lines = [];
const logger = createLogger({ level: "info", bindings: { service: "billing" }, write: (line) => lines.push(line) });
const show = () => { for (const line of lines.splice(0)) console.log(line); };

logger.info("server started", { port: 8080 });
logger.debug("this debug line is below the minimum level");
logger.warn("disk almost full", { percent: 91 });
logger.info("login", { user: "ada", password: "hunter2", headers: { Authorization: "Bearer abc", accept: "json" } });
logger.error("query failed", { err: new Error("connection reset", { cause: new Error("ECONNRESET") }) });
show();

// A child logger adds fixed fields.
const payments = logger.child({ component: "payments" });
payments.info("charge created", { amountCents: 4200 });
show();

```

### Request IDs with AsyncLocalStorage

The request ID follows each request through its awaits.

```js {cont=true}
// AsyncLocalStorage carries the request ID through awaits, with no parameter passing.
async function deepInTheCode() {
  await new Promise((resolve) => setTimeout(resolve, 5));
  logger.info("deep in the call stack");
}
async function handleRequest(requestId) {
  await context.run({ requestId }, async () => {
    logger.info("request started");
    await deepInTheCode();
    logger.info("request finished");
  });
}
await Promise.all([handleRequest("req-1"), handleRequest("req-2")]);
const byRequest = Object.groupBy(lines.map((line) => JSON.parse(line)), (entry) => entry.requestId);
for (const id of Object.keys(byRequest).sort()) console.log(id, "->", byRequest[id].map((entry) => entry.msg).join(" | "));
lines.length = 0;
logger.info("outside any request");
console.log("outside a request there is no requestId:", !("requestId" in JSON.parse(lines[0])));
```

```text {filename="Output"}
{"level":"info","msg":"server started","service":"billing","port":8080}
{"level":"warn","msg":"disk almost full","service":"billing","percent":91}
{"level":"info","msg":"login","service":"billing","user":"ada","password":"[REDACTED]","headers":{"Authorization":"[REDACTED]","accept":"json"}}
{"level":"error","msg":"query failed","service":"billing","err":{"type":"Error","message":"connection reset","cause":{"type":"Error","message":"ECONNRESET"}}}
{"level":"info","msg":"charge created","service":"billing","component":"payments","amountCents":4200}
req-1 -> request started | deep in the call stack | request finished
req-2 -> request started | deep in the call stack | request finished
outside a request there is no requestId: true
```

Read the results:
- Each line is one JSON object, with the `service` binding on all of them. The debug line was dropped by the minimum level.
- `password` and `Authorization` were replaced by `[REDACTED]`, even inside a nested `headers` object. Redaction matched the key names, so the lowercase `authorization` set covers `Authorization`.
- The error was serialized with its message and the **cause chain**.
- The child logger added `component`, and the original logger is unchanged.
- Two concurrent requests logged interleaved, yet each line carries **its own** `requestId`, because `AsyncLocalStorage` follows the async flow. Outside a request there is no ID.

{{< part "ops" "Logging in production" >}}

- **Log to standard output as JSON,** not to files that you rotate yourself. The platform ships and stores the lines.
- **Use pino (or an equivalent) in real services.** It formats off the main thread, supports redaction paths, serializers and transports, and is much faster than a hand-written logger. Keep this lesson's ideas: levels, child loggers, redaction, request IDs.
- **Pick levels with intent.** `error` means a human should look, `warn` is unexpected but handled, `info` tells the normal story, `debug` is off in production unless investigating.
- **Never log secrets or personal data.** Passwords, tokens, API keys, authorization headers, card numbers and full request bodies stay out. Redaction by key is a safety net, and not passing them is the real defense.
- **Do not log and rethrow at every layer.** Log an error where you handle it, or one failure produces ten lines.
- **Keep field names stable** (`userId`, `requestId`, `durationMs`), so queries and alerts survive refactoring.
- **Log synchronously only if you must.** Writing to a pipe or a file is asynchronous in some cases, and a process that exits right after logging can lose the last lines. Flush before `process.exit`.
- **Built-in diagnostics help when logs are not enough:** `node --inspect` (attach DevTools), `--cpu-prof` and `--heap-prof` (profiles on exit), `process.report` (a diagnostic report with stacks and handles), `NODE_DEBUG=http,net` (internal debug output) and `util.debuglog("mylib")` for your own library. The next lesson uses some of these.

{{< part "impact" "What you can do now" >}}

- Write structured, leveled JSON logs with child loggers, and redact secrets.
- Attach request IDs to every line with `AsyncLocalStorage`, and serialize errors with their causes.
- Name the built-in tools to reach for when logs do not explain a problem.

{{< callout type="exercise" title="Exercise: A level-aware logger with sampling" >}}
Write `createLogger({ level, write, sampleRate = 1, random = Math.random })`. It writes JSON lines like the lesson's logger, and for `debug` messages only it applies `sampleRate` (a number from 0 to 1): a debug line is written when `random() < sampleRate`. Higher levels are never sampled. Also add a `withLevel(name)` method that returns a new logger with a different minimum level. Test with an injected `random`: debug lines with `sampleRate` 0.5 are written for `random()` returning 0.2 and not for 0.7; warn is always written; `withLevel("debug")` sees debug while the parent does not; and every written line parses as JSON with `level` and `msg`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

const LEVELS = { debug: 10, info: 20, warn: 30, error: 40 };

function createLogger({ level = "info", write, sampleRate = 1, random = Math.random }) {
  const log = (name, msg, fields = {}) => {
    if (LEVELS[name] < LEVELS[level]) return;
    if (name === "debug" && !(random() < sampleRate)) return;
    write(JSON.stringify({ level: name, msg, ...fields }));
  };
  return {
    debug: (msg, fields) => log("debug", msg, fields),
    info: (msg, fields) => log("info", msg, fields),
    warn: (msg, fields) => log("warn", msg, fields),
    error: (msg, fields) => log("error", msg, fields),
    withLevel: (name) => createLogger({ level: name, write, sampleRate, random }),
  };
}

const lines = [];
let dice = 0.2;
const logger = createLogger({ level: "debug", write: (line) => lines.push(line), sampleRate: 0.5, random: () => dice });

logger.debug("sampled in");
dice = 0.7;
logger.debug("sampled out");
logger.warn("always written");
assert.deepEqual(lines.map((line) => JSON.parse(line).msg), ["sampled in", "always written"]);

lines.length = 0;
const quiet = createLogger({ level: "info", write: (line) => lines.push(line) });
quiet.debug("hidden");
quiet.withLevel("debug").debug("visible");
assert.deepEqual(lines.map((line) => JSON.parse(line).msg), ["visible"]);

for (const line of lines) {
  const entry = JSON.parse(line);
  assert.ok(entry.level && entry.msg);
}
console.log("levels filter, debug lines are sampled, and warnings are never dropped");
```

</details>

{{< quiz id="log1" q="What does AsyncLocalStorage give a logger?" options="A value such as a request ID that follows one request through all its awaits|A faster way to write to a file|Shared memory between worker threads" answer="0" explain="It stores context for the current asynchronous flow, so concurrent requests each see their own ID without passing it through every function." >}}

**Further reading**

- [Node.js documentation: AsyncLocalStorage](https://nodejs.org/api/async_context.html#class-asynclocalstorage)
- [Node.js documentation: Diagnostics guide](https://nodejs.org/en/learn/diagnostics/user-journey)
- [Twelve-Factor App: Logs](https://12factor.net/logs)
