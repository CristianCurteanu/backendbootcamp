---
title: "The Event Loop"
linkTitle: "The Event Loop"
description: "Follow the phases of the Node.js event loop, see where timers, I/O callbacks and setImmediate run, and learn why a blocked loop makes everything wait."
weight: 2
---

{{< part "concept" "Why the loop has phases" >}}

The **event loop** is a loop that keeps running while there is work to wait for. In each turn (a **tick** or **iteration**) it goes through fixed **phases**. In each phase it runs the callbacks that are queued for that phase, and then moves on.

The phases of one turn, in order:
1. **timers**: callbacks of `setTimeout` and `setInterval` whose time has come.
2. **pending callbacks**: some deferred system callbacks (rare).
3. **idle, prepare**: internal use.
4. **poll**: the loop **waits for I/O** (sockets, files, pipes), and runs the I/O callbacks. If nothing is ready and nothing is scheduled, it sleeps here, which is why an idle server uses no CPU.
5. **check**: callbacks of **`setImmediate`**.
6. **close callbacks**: for example a socket's `close` event.

Between callbacks (and after each phase's callback in modern Node.js), Node.js drains two **microtask** queues: first `process.nextTick` callbacks, then **promise** callbacks (`.then`, `await`). The next lesson covers them in detail.

Two consequences matter most. First, a timer is only a **minimum** delay. It runs in the next timers phase **after** the delay has passed, and only when the loop is free. Second, **one long callback stops the whole loop**: no other timer, request or promise continuation can run until it returns.

The event loop cycles through phases, running the callbacks that are ready in each one.

```mermaid
flowchart LR
  T["timers"] --> P["pending callbacks"] --> I["idle and prepare"] --> PO["poll: I/O events"] --> C["check: setImmediate"] --> CL["close callbacks"] --> T
```

{{< part "code" "Order of phases, and a blocked loop" >}}

The order of `setTimeout(fn, 0)` and `setImmediate(fn)` depends on where you call them. From the main module, the order is not fixed. **Inside an I/O callback, `setImmediate` always runs first**, because the loop is in the poll phase and the check phase comes next.

```js {output=auto}
import { readFile } from "node:fs";
import { fileURLToPath } from "node:url";

const events = [];
readFile(fileURLToPath(import.meta.url), () => {
  setTimeout(() => events.push("timeout 0"), 0);
  setImmediate(() => events.push("immediate"));
  process.nextTick(() => events.push("nextTick"));
  Promise.resolve().then(() => events.push("promise"));
  events.push("I/O callback");
  setTimeout(() => console.log("inside an I/O callback:", events), 10);
});
```

```text {filename="Output"}
inside an I/O callback: [ 'I/O callback', 'nextTick', 'promise', 'immediate', 'timeout 0' ]
```

Now the cost of a blocked loop. A 20 ms timer is created, and then a callback keeps the thread busy for 150 ms. Event loop delay is measured with `perf_hooks`, and utilisation with `performance.eventLoopUtilization()`:

```js {output=auto}
import { monitorEventLoopDelay } from "node:perf_hooks";
import { setTimeout as sleep } from "node:timers/promises";

const histogram = monitorEventLoopDelay({ resolution: 10 });
histogram.enable();
await sleep(100);                                   // an idle loop: small delay
const idleMax = histogram.max / 1e6;                // nanoseconds to milliseconds

const utilisationStart = performance.eventLoopUtilization();
let firedAfter = null;
const asked = performance.now();
setTimeout(() => { firedAfter = performance.now() - asked; }, 20);
setTimeout(() => {                                  // a callback that blocks the loop for 150 ms
  const until = performance.now() + 150;
  while (performance.now() < until) { /* busy: nothing else can run */ }
}, 0);

await sleep(300);
histogram.disable();
const busy = performance.eventLoopUtilization(utilisationStart);
console.log("idle loop delay stays small (under 50 ms):", idleMax < 50);
console.log("the 20 ms timer fired after at least 140 ms:", firedAfter >= 140);
console.log("the histogram saw a stall of at least 120 ms:", histogram.max / 1e6 >= 120);
console.log("utilisation rose well above idle (over 30%):", busy.utilization > 0.3);
```

```text {filename="Output"}
idle loop delay stays small (under 50 ms): true
the 20 ms timer fired after at least 140 ms: true
the histogram saw a stall of at least 120 ms: true
utilisation rose well above idle (over 30%): true
```

Read the results:
- In the I/O callback, the order was `I/O callback`, then `nextTick` and `promise` (microtasks), then `immediate` (check phase), then `timeout 0` (next timers phase).
- The 20 ms timer fired **after about 150 ms**, because the loop was blocked by another callback. The histogram from `monitorEventLoopDelay` recorded the stall, and `eventLoopUtilization()` showed that the loop was busy for a large part of the period. These are the metrics to put on a dashboard.

{{< part "ops" "Keeping the loop healthy" >}}

- **Watch event loop delay.** Export `monitorEventLoopDelay` percentiles (p50, p99, max) as a metric, and alert when p99 stays above a threshold such as 100 ms. It is the most direct signal of "the main thread is overloaded".
- **Keep every callback short.** If a task takes more than a few milliseconds of CPU, split it: process a chunk, then yield to the loop with `await setImmediate()` (from `node:timers/promises`), and continue. This is called **cooperative scheduling**.
- **Prefer `setImmediate` to `nextTick` for yielding.** `process.nextTick` runs **before** the loop continues, so a recursive `nextTick` starves I/O completely. `setImmediate` lets pending I/O run first.
- **Do not trust timer accuracy.** Timers have about one millisecond resolution and fire late under load. Use them for time-outs and scheduling, not for precise measurements. Use `performance.now()` to measure.
- **Never use synchronous APIs in request paths:** `readFileSync`, `execSync`, `pbkdf2Sync` and `JSON.parse` of huge input block all connections. They are fine in start-up code.
- **Beware of catastrophic regular expressions.** A pattern such as `(a+)+$` can take exponential time on crafted input, and one request blocks the loop. This is a known denial-of-service attack (ReDoS). Avoid nested quantifiers, limit input length, and consider a safe engine such as RE2 for untrusted patterns.
- **Large JSON blocks the loop.** Parsing 50 MB of JSON takes tens of milliseconds to seconds. Limit request body sizes, and stream or chunk big payloads.
- **Health checks should measure the loop.** A health endpoint that only returns `200` stays green while the loop is blocked for long periods between requests. Include the loop delay in the check.
- **An active handle keeps the loop alive.** A running server, an interval or an open socket stops the process from exiting. `process.getActiveResourcesInfo()` lists them, and `unref()` marks a handle that should not count.

| Symptom | Likely cause | First action |
|---|---|---|
| p99 latency spikes for every endpoint at once | A blocked loop | Look at event loop delay, then profile |
| Timers fire much later than their delay | A long synchronous task | Split the task, move it to a worker |
| I/O never completes, CPU is at 100% | Recursive `process.nextTick` or a microtask loop | Use `setImmediate` to yield |
| The process does not exit | An active timer, server or socket | `process.getActiveResourcesInfo()`, close or `unref` |

{{< part "impact" "What you can do now" >}}

- Name the phases of the event loop, and say where timers, I/O, `setImmediate` and microtasks run.
- Predict the order of callbacks in simple cases, and know why the main-module order of `setTimeout(0)` and `setImmediate` is not fixed.
- Measure event loop delay, and keep callbacks short.

{{< callout type="exercise" title="Exercise: Yield to the loop during long work" >}}
Write `async function sumInChunks(numbers, chunkSize)` that adds up a big array (for example one million numbers) in chunks, and **yields to the event loop after each chunk** using `setImmediate` from `node:timers/promises`. While it runs, a `setInterval` counter at 1 ms should be able to tick. Check that the sum is correct, and that the interval ticked **at least once** during the work, then check that a version without yielding (a plain loop) lets the interval tick **zero** times.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { setImmediate as yieldToLoop, setTimeout as sleep } from "node:timers/promises";

async function sumInChunks(numbers, chunkSize) {
  let total = 0;
  for (let start = 0; start < numbers.length; start += chunkSize) {
    const end = Math.min(start + chunkSize, numbers.length);
    for (let i = start; i < end; i += 1) total += numbers[i];
    await yieldToLoop();                                    // let timers and I/O run
  }
  return total;
}

function sumBlocking(numbers) {
  let total = 0;
  for (let i = 0; i < numbers.length; i += 1) total += numbers[i];
  return total;
}

const numbers = Array.from({ length: 3_000_000 }, (_, i) => i % 10);
const expected = sumBlocking(numbers);

async function countTicksDuring(work) {
  let ticks = 0;
  const timer = setInterval(() => { ticks += 1; }, 1);
  await sleep(5);                                           // let the interval start
  ticks = 0;
  const result = await work();
  clearInterval(timer);
  return { ticks, result };
}

const chunked = await countTicksDuring(() => sumInChunks(numbers, 50_000));
assert.equal(chunked.result, expected);
assert.ok(chunked.ticks >= 1, `expected ticks, got ${chunked.ticks}`);

const blocking = await countTicksDuring(async () => sumBlocking(numbers));
assert.equal(blocking.result, expected);
assert.equal(blocking.ticks, 0);
console.log("chunked work lets timers run:", chunked.ticks > 0, "| blocking work does not:", blocking.ticks === 0);
```

</details>

{{< quiz id="loop1" q="Which callback runs first inside an I/O callback?" options="setImmediate, before setTimeout 0|setTimeout 0, before setImmediate|They run at random" answer="0" explain="After the poll phase comes the check phase (setImmediate), and the timers phase only comes on the next turn." >}}

**Further reading**

- [Node.js documentation: The Node.js Event Loop](https://nodejs.org/en/learn/asynchronous-work/event-loop-timers-and-nexttick)
- [libuv documentation: Design overview, the I/O loop](https://docs.libuv.org/en/v1.x/design.html#the-i-o-loop)
- [Node.js documentation: perf_hooks monitorEventLoopDelay](https://nodejs.org/api/perf_hooks.html#perf_hooksmonitoreventloopdelayoptions)
