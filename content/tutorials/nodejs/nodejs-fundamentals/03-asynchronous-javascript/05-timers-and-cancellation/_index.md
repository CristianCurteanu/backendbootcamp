---
title: "Timers and Cancellation"
linkTitle: "Timers and Cancellation"
description: "Schedule work with setTimeout, setInterval and timers/promises, and cancel operations cleanly with AbortController and AbortSignal, including timeouts."
weight: 5
---

{{< part "concept" "Why cancellation is part of the design" >}}

Asynchronous work has a start, and it needs a way to **stop**. A user closes the browser, a request times out, a server shuts down: work that nobody waits for still uses memory, connections and CPU. Without cancellation, a slow dependency makes your own service pile up work that no one will read.

Two sets of tools matter:
- **Timers.** `setTimeout(fn, ms)` runs once later, `setInterval(fn, ms)` runs repeatedly, and `setImmediate(fn)` runs after the current I/O phase. Each returns a handle that you pass to `clearTimeout`, `clearInterval` or `clearImmediate`. The module `node:timers/promises` offers `setTimeout` and `setInterval` that return promises. A delay is a **minimum**: the callback runs when the delay has passed **and** the event loop is free.
- **`AbortController` and `AbortSignal`.** A controller has a `signal` and an `abort()` method. You pass the signal to an operation (`fetch`, `fs`, `timers/promises`, `events.once`, your own functions). When someone calls `abort()`, the operation stops and rejects with an `AbortError`. `AbortSignal.timeout(ms)` creates a signal that aborts by itself.

{{< part "code" "Timers, abort signals and a cancellable function" >}}

```js {output=auto}
import { setTimeout as sleep } from "node:timers/promises";
import { once } from "node:events";

const order = [];
setTimeout(() => order.push("timer (5 ms)"), 5);
process.nextTick(() => order.push("nextTick"));
Promise.resolve().then(() => order.push("promise"));
order.push("sync");
await sleep(15);
console.log("order:", order);

const handle = setTimeout(() => console.log("never printed"), 5);
clearTimeout(handle);
console.log("cleared timer is silent");

const controller = new AbortController();
const pending = sleep(1000, "done", { signal: controller.signal });
setTimeout(() => controller.abort(), 5);
try {
  await pending;
} catch (error) {
  console.log("aborted sleep:", error.name, error.code);
}

try {
  await sleep(1000, null, { signal: AbortSignal.timeout(10) });
} catch (error) {
  console.log("AbortSignal.timeout:", error.name);
}

async function pollUntil(check, { signal, intervalMs = 5 }) {
  let attempts = 0;
  while (!(await check(++attempts))) {
    await sleep(intervalMs, undefined, { signal });
  }
  return attempts;
}
const polling = new AbortController();
console.log("poll finished after", await pollUntil(async (n) => n >= 3, { signal: polling.signal }), "checks");
const never = pollUntil(async () => false, { signal: polling.signal });
setTimeout(() => polling.abort(new Error("shutting down")), 12);
console.log("poll cancelled:", await never.catch((error) => `${error.name}, reason: ${error.cause?.message}`));

const ticks = [];
for await (const _ of (await import("node:timers/promises")).setInterval(3)) {
  ticks.push(ticks.length + 1);
  if (ticks.length === 3) break;
}
console.log("interval as an async iterator:", ticks);

const emitter = new (await import("node:events")).EventEmitter();
setTimeout(() => emitter.emit("ready", 42), 2);
console.log("wait for an event:", (await once(emitter, "ready"))[0]);

const keeper = setInterval(() => {}, 1000);
keeper.unref();
console.log("unref'd timers do not keep the process alive:", keeper.hasRef());
```

```text {filename="Output"}
order: [ 'sync', 'promise', 'nextTick', 'timer (5 ms)' ]
cleared timer is silent
aborted sleep: AbortError ABORT_ERR
AbortSignal.timeout: AbortError
poll finished after 3 checks
poll cancelled: AbortError, reason: shutting down
interval as an async iterator: [ 1, 2, 3 ]
wait for an event: 42
unref'd timers do not keep the process alive: false
```

Read the results:
- Synchronous code ran first. The `promise` and `nextTick` callbacks ran next, before any timer. Their relative order depends on the module system: in an ES module, the promise callback runs first because the module itself runs inside a promise job, and in CommonJS `nextTick` runs first. The timer ran last. The lesson on the event loop explains the phases, and shows why `setTimeout(fn, 0)` and `setImmediate(fn)` have no fixed order when you call them from the main module.
- `abort()` made `sleep` reject with an `AbortError` (`code` is `ABORT_ERR`), and `AbortSignal.timeout` did the same by itself.
- The polling function passed the signal on, so a single `abort()` stopped the whole loop.
- A timer with `unref()` does not keep the process running.

{{< part "ops" "Cleanup and cancellation in services" >}}

- **Give every external call a deadline.** Use `AbortSignal.timeout(ms)` with `fetch`, and with database and queue clients that accept a signal. A hang with no deadline occupies a connection forever.
- **Pass the signal down.** A function that accepts `{ signal }` should pass it to everything it calls, and check `signal.throwIfAborted()` between long steps.
- **Combine signals.** `AbortSignal.any([userSignal, AbortSignal.timeout(5000)])` aborts on whichever comes first (Node.js 20.3 and later).
- **Treat `AbortError` as normal.** It is not a failure to report. Filter it in your error handler (`error.name === "AbortError"`), so that cancelled requests do not fill your error logs.
- **Clear timers you create.** A forgotten `setInterval` keeps the process alive and runs forever. Clear it on shutdown. Use `unref()` for background timers that must not block exit.
- **Do not rely on exact timing.** Timers can fire late when the event loop is busy. For a periodic job that must not overlap, schedule the next run **after** the previous run ends (a loop with `await sleep`), not with `setInterval`.
- **Remove event listeners.** Pass `{ signal }` to `addEventListener` or `events.on/once`, so that an abort removes them. Otherwise listeners leak, and Node.js warns about `MaxListenersExceededWarning`.
- **Stop work when the client leaves.** On an HTTP server, abort downstream work when the request is closed. It saves resources during traffic spikes.
- **Make cancellation testable.** Inject the clock and the sleep function, as in the previous exercise, so tests do not have to wait.

| Symptom | Likely cause | First action |
|---|---|---|
| Process never exits | An active timer, interval or socket | Clear it, or `unref()` it; list handles with `process.getActiveResourcesInfo()` |
| Requests pile up when a dependency is slow | No timeouts or cancellation | Add `AbortSignal.timeout` and pass the signal down |
| `MaxListenersExceededWarning` | Listeners added repeatedly and never removed | Remove them, or use a signal |
| A job runs twice at once | `setInterval` with work longer than the interval | Schedule the next run after the work finishes |

{{< part "impact" "What you can do now" >}}

- Schedule and clear timers, and use the promise versions of timers.
- Cancel operations with `AbortController`, `AbortSignal.timeout` and combined signals.
- Design functions that accept a signal and clean up after themselves.

{{< callout type="exercise" title="Exercise: A cancellable ticker" >}}
Write `async function collectTicks({ intervalMs, signal })` that returns the **number of ticks** produced by `timers/promises` `setInterval(intervalMs)` until `signal` aborts. It must **not throw** when the abort happens, it must return the count. Test it by aborting after about 35 ms with an interval of 10 ms, and check that the count is at least 2 and at most 4. Also check that with a signal that is already aborted it returns `0`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { setInterval as every } from "node:timers/promises";

async function collectTicks({ intervalMs, signal }) {
  let ticks = 0;
  try {
    for await (const _ of every(intervalMs, undefined, { signal })) ticks += 1;
  } catch (error) {
    if (error.name !== "AbortError") throw error;
  }
  return ticks;
}

const controller = new AbortController();
setTimeout(() => controller.abort(), 35);
const count = await collectTicks({ intervalMs: 10, signal: controller.signal });
assert.ok(count >= 2 && count <= 4, `unexpected tick count ${count}`);
assert.equal(await collectTicks({ intervalMs: 10, signal: AbortSignal.abort() }), 0);
console.log("ticks are between 2 and 4:", count >= 2 && count <= 4);
```

</details>

{{< quiz id="abort1" q="What does AbortSignal.timeout(ms) create?" options="A signal that aborts by itself after ms milliseconds|A timer that returns a promise|A controller that must be aborted by hand" answer="0" explain="AbortSignal.timeout gives a signal that aborts automatically, so you can pass it to any operation that accepts a signal." >}}

**Further reading**

- [Node.js documentation: Timers](https://nodejs.org/api/timers.html)
- [Node.js documentation: AbortController](https://nodejs.org/api/globals.html#class-abortcontroller)
- [MDN: AbortSignal](https://developer.mozilla.org/en-US/docs/Web/API/AbortSignal)
