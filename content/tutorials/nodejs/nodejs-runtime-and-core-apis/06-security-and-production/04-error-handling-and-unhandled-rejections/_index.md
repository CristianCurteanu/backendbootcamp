---
title: "Error Handling and Unhandled Rejections"
linkTitle: "Error Handling and Unhandled Rejections"
description: "Separate operational errors from bugs, build error classes with cause, handle unhandled rejections and uncaught exceptions, and decide when a process must exit."
weight: 4
---

{{< part "concept" "Two kinds of failure, two responses" >}}

**Operational errors** are failures of the environment that a correct program must expect: a file is missing, a connection is refused, a request times out, input is invalid. You **handle** them: retry, return a `4xx`/`5xx`, use a fallback, log and continue.

**Programmer errors** are bugs: reading a property of `undefined`, passing the wrong argument type, a broken invariant. The program is now in a state its author did not plan for. You cannot repair it from inside, so the right response is to **log it and restart** (let the supervisor start a fresh process), not to carry on.

Tools for good errors:
- **Error classes** with a stable `name` or `code` that callers can test, instead of matching message text: `class NotFoundError extends Error`.
- **`cause`**: `new Error("could not load the profile", { cause: error })` keeps the original error and its stack, so each layer adds context without losing the root.
- **`async`/`await` with `try`/`catch`** for rejections. A rejected promise that nobody handles is an **unhandled rejection**.

The process-level safety nets:
- **`unhandledRejection`**: since Node.js 15 the default is to **throw**, which ends the process with a non-zero exit code. You may register a handler to log and then exit.
- **`uncaughtException`**: fires for an exception that nothing caught. After it, the process state is **undefined**. Log, flush, and exit. Do not try to continue.
- These handlers are for **reporting before dying**, not for hiding errors.

Operational errors are handled where possible, and bugs are reported and the process restarts.

```mermaid
flowchart TD
  E["An error happens"] --> Q{"Expected failure of the environment?"}
  Q -->|"yes: network, input, missing file"| H["Handle: retry, fallback, 4xx or 5xx, log"]
  Q -->|"no: a bug"| R["Log with cause, flush, exit non-zero"] --> S["Supervisor starts a fresh process"]
```

{{< part "code" "Error types, causes, and what an unhandled rejection does" >}}

### Error classes with causes

Classes carry a code and a status, and cause keeps the original error.

```js {output=auto}
import { spawnSync } from "node:child_process";

// 1. Error classes with a code, and a cause chain that keeps the root error.
class AppError extends Error {
  constructor(message, options) {
    super(message, options);
    this.name = this.constructor.name;
  }
}
class NotFoundError extends AppError {
  code = "NOT_FOUND";
  status = 404;
}
class UpstreamError extends AppError {
  code = "UPSTREAM";
  status = 502;
}

async function readUser(id) {
  try {
    await Promise.reject(new TypeError("fetch failed"));            // pretend a network call failed
  } catch (error) {
    throw new UpstreamError(`could not load user ${id}`, { cause: error });
  }
}

try {
  await readUser(7);
} catch (error) {
  console.log(`${error.name} (${error.code}, ${error.status}): ${error.message}`);
  console.log("cause:", error.cause.name, "-", error.cause.message);
  console.log("instanceof checks work:", error instanceof UpstreamError, error instanceof AppError, error instanceof NotFoundError);
}

```

### Promise combinators and unhandled rejections

allSettled and any, then child processes show what an unhandled rejection does.

```js {cont=true}
// 2. Promise.allSettled reports every outcome, and Promise.all stops at the first failure.
const results = await Promise.allSettled([Promise.resolve("a"), Promise.reject(new Error("b failed")), Promise.resolve("c")]);
console.log("allSettled:", results.map((r) => r.status).join(", "));
try {
  await Promise.any([Promise.reject(new Error("x")), Promise.reject(new Error("y"))]);
} catch (error) {
  console.log("Promise.any rejected with", error.constructor.name, "holding", error.errors.length, "errors");
}

// 3. What really happens with an unhandled rejection: run small programs as child processes.
const run = (source) => spawnSync(process.execPath, ["--input-type=module", "-e", source], { encoding: "utf8" });

const unhandled = run(`
  Promise.reject(new Error("nobody handles this"));
  setTimeout(() => console.log("this line is never reached"), 100);
`);
console.log("unhandled rejection: exit code", unhandled.status, "| stdout empty:", unhandled.stdout === "", "| stderr names the error:", unhandled.stderr.includes("nobody handles this"));

const reported = run(`
  process.on("unhandledRejection", (reason) => {
    console.log("reporting:", reason.message);
    process.exit(1);                                                // report, then exit: do not carry on
  });
  Promise.reject(new Error("nobody handles this"));
`);
console.log("with a handler: stdout =", JSON.stringify(reported.stdout.trim()), "| exit code", reported.status);

```

### Handled rejections and uncaught exceptions

A rejection handled in time is fine, and an uncaught exception is reported before the process exits.

```js {cont=true}
const handled = run(`
  const promise = Promise.reject(new Error("late"));
  promise.catch(() => console.log("handled in time"));
`);
console.log("handled rejection: exit code", handled.status, "| stdout:", JSON.stringify(handled.stdout.trim()));

const uncaught = run(`
  process.on("uncaughtException", (error, origin) => {
    console.log("fatal:", error.message, "| origin:", origin);
    process.exitCode = 1;                                           // set the code, let the process end
  });
  setTimeout(() => { throw new Error("bug in a callback"); }, 10);
`);
console.log("uncaught exception handler: stdout =", JSON.stringify(uncaught.stdout.trim()), "| exit code", uncaught.status);
```

```text {filename="Output"}
UpstreamError (UPSTREAM, 502): could not load user 7
cause: TypeError - fetch failed
instanceof checks work: true true false
allSettled: fulfilled, rejected, fulfilled
Promise.any rejected with AggregateError holding 2 errors
unhandled rejection: exit code 1 | stdout empty: true | stderr names the error: true
with a handler: stdout = "reporting: nobody handles this" | exit code 1
handled rejection: exit code 0 | stdout: "handled in time"
uncaught exception handler: stdout = "fatal: bug in a callback | origin: uncaughtException" | exit code 1
```

Read the results:
- Each class carries a `code` and a `status` that callers can test. The `cause` chain keeps the original `TypeError`, so logs show both the context ("could not load user 7") and the root.
- `Promise.allSettled` gave all three outcomes, and `Promise.any` failed with an `AggregateError` that holds every reason.
- A rejection that nobody handles ended the process with **exit code 1** before the timer could run. With an `unhandledRejection` handler, we could report it first, but we still exit.
- A rejection that is handled in the same turn is fine. An exception thrown from a timer callback reached the `uncaughtException` handler, and the process reported it and exited with code 1.

{{< part "ops" "Error handling in production" >}}

- **Let the process die on bugs, and let the supervisor restart it.** Kubernetes, systemd, Docker restart policies and PM2 all do this. Run several instances so a restart does not cause an outage.
- **Before exiting, report and flush.** Log the error with its `cause` chain and a request ID, send it to your error tracker (Sentry and similar), then exit. Give the exit a **timeout**, since flushing may hang.
- **Handle the operational errors close to where you can act on them.** Retry at the call that failed, map to a status at the HTTP layer, and let everything else propagate.
- **Never swallow errors.** An empty `catch {}` hides the bug that will cost you a night. If you decide to ignore one, say why in a comment.
- **Always `await` or `.catch()` promises.** A `void` fire-and-forget promise needs its own `.catch(log)`. A lint rule (`@typescript-eslint/no-floating-promises`) finds missing ones.
- **Throw `Error` objects, not strings,** so there is a stack and a `cause`. Do not rely on `error.message` text for logic. Use `code` or classes.
- **Do not leak internals to clients.** Return a generic message with an error ID, and log the details on the server.
- **Event emitters need an `error` listener.** An `error` event with no listener throws. Streams and sockets emit `error`, so attach handlers, or use `pipeline` from `node:stream/promises`.
- **Do not keep serving after `uncaughtException`.** The documented use of the event is to clean up synchronously and exit.

{{< part "impact" "What you can do now" >}}

- Distinguish operational errors from bugs, and choose handling or restarting accordingly.
- Write error classes with codes, preserve root causes with `cause`, and gather results with `allSettled` and `any`.
- Configure the process-level handlers to report and exit, and know what Node.js does without them.

{{< callout type="exercise" title="Exercise: A retry helper that keeps causes" >}}
Write `retry(operation, { attempts, shouldRetry, delay })` where `operation(attempt)` returns a promise. It retries when `shouldRetry(error)` is true, up to `attempts` times, awaiting `delay(attempt)` (an injected async function, so tests do not wait) between attempts. When it gives up it throws an `Error` with the message `failed after N attempts` and the last error as `cause`. Errors that `shouldRetry` rejects are thrown unchanged and immediately. Test success after two failures, giving up with the cause, an error that is not retried, and that the delay was called with attempts 1 and 2 only.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

async function retry(operation, { attempts, shouldRetry = () => true, delay = async () => {} }) {
  let lastError;
  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    try {
      return await operation(attempt);
    } catch (error) {
      if (!shouldRetry(error)) throw error;
      lastError = error;
      if (attempt < attempts) await delay(attempt);
    }
  }
  throw new Error(`failed after ${attempts} attempts`, { cause: lastError });
}

const transient = (message) => Object.assign(new Error(message), { transient: true });
const isTransient = (error) => error.transient === true;

// Success after two failures
const delays = [];
let calls = 0;
const value = await retry(async (attempt) => {
  calls += 1;
  if (attempt < 3) throw transient(`try ${attempt} failed`);
  return "ok";
}, { attempts: 5, shouldRetry: isTransient, delay: async (attempt) => { delays.push(attempt); } });
assert.equal(value, "ok");
assert.equal(calls, 3);
assert.deepEqual(delays, [1, 2]);

// Giving up keeps the last error as the cause
await assert.rejects(
  retry(async () => { throw transient("always down"); }, { attempts: 3, shouldRetry: isTransient }),
  (error) => error.message === "failed after 3 attempts" && error.cause.message === "always down",
);

// A non-retryable error is thrown at once, unchanged
let tries = 0;
const fatal = new TypeError("a bug");
await assert.rejects(
  retry(async () => { tries += 1; throw fatal; }, { attempts: 5, shouldRetry: isTransient }),
  (error) => error === fatal,
);
assert.equal(tries, 1);
console.log("retry succeeds, gives up with a cause, and does not retry bugs");
```

</details>

{{< quiz id="err1" q="What should a process do after an uncaughtException?" options="Log and flush, then exit so a supervisor can restart it|Continue serving, since the error was caught|Ignore it and retry the failed line" answer="0" explain="After an uncaught exception the process state is undefined. The safe response is to report the error and exit, and let the supervisor start a clean process." >}}

**Further reading**

- [Node.js documentation: process events unhandledRejection and uncaughtException](https://nodejs.org/api/process.html#event-unhandledrejection)
- [Node.js documentation: Errors](https://nodejs.org/api/errors.html)
- [MDN: Error cause](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Error/cause)
