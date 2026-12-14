---
title: "Microtasks and nextTick"
linkTitle: "Microtasks and nextTick"
description: "Understand the microtask queue, process.nextTick and queueMicrotask, predict the order of promise and await code, and avoid starving the event loop."
weight: 3
---

{{< part "concept" "Why there are queues inside a turn" >}}

Promise callbacks must run **soon**, but never in the middle of the code that created them. JavaScript therefore has a **microtask queue**: when the current piece of code finishes, and before anything else happens, all queued microtasks run. A `.then` handler, the continuation after an `await`, and `queueMicrotask(fn)` all use this queue.

Node.js has a second, older queue: **`process.nextTick`**. Its callbacks run **before the promise microtasks**, as soon as the current operation completes. In CommonJS modules, `nextTick` callbacks therefore run before promise callbacks. In ES modules the module itself is evaluated inside a promise job, so promise callbacks queued from the top level run first, then the `nextTick` queue.

The rule that matters in practice: **both queues are drained completely before the event loop moves on**. If a microtask schedules another microtask, forever, the loop never reaches the poll phase, and **no I/O, no timers and no requests are served**. This is called **starvation**.

Use cases:
- `process.nextTick`: make a callback-style API **always asynchronous**, or emit an event after the caller had the chance to attach a listener (core modules do this).
- `queueMicrotask` and promises: ordinary continuation code.
- `setImmediate`: yield to the loop so that I/O can run.

After each callback Node drains process.nextTick first, then promise microtasks, before the loop moves on.

```mermaid
flowchart TD
  A["A callback finishes"] --> B["Run all process.nextTick callbacks"] --> C["Run all promise microtasks"] --> D{"More queued?"}
  D -->|yes| B
  D -->|no| E["Event loop continues to the next callback or phase"]
```

{{< part "code" "The order of everything, and starvation" >}}

```js {output=auto}
const out = [];
const log = (label) => out.push(label);

setTimeout(() => log("timer"), 0);
setImmediate(() => log("immediate"));
queueMicrotask(() => log("queueMicrotask"));
process.nextTick(() => log("nextTick"));
Promise.resolve().then(() => log("promise.then"));
(async () => {
  log("async function starts (synchronous part)");
  await null;
  log("after the first await");
})();
log("main code ends");

await new Promise((resolve) => setTimeout(resolve, 20));
console.log(out);
```

```text {filename="Output"}
[
  'async function starts (synchronous part)',
  'main code ends',
  'queueMicrotask',
  'promise.then',
  'after the first await',
  'nextTick',
  'immediate',
  'timer'
]
```

An `async` function runs **synchronously until its first `await`**. Each `await` then costs one microtask turn, even for a value that is not a promise. The puzzle below tests this understanding:

```js {output=auto}
const order = [];
async function a() { order.push("a1"); await b(); order.push("a2"); }
async function b() { order.push("b1"); }

a();
Promise.resolve().then(() => order.push("p1")).then(() => order.push("p2"));
order.push("main");

await new Promise((resolve) => setTimeout(resolve, 5));
console.log(order.join(" "));
```

```text {filename="Output"}
a1 b1 main a2 p1 p2
```

Now starvation, with a safe limit. A microtask that keeps scheduling itself blocks a timer, until the limit is reached:

```js {output=auto}
let microtaskRuns = 0;
let timerRanAt = null;
setTimeout(() => { timerRanAt = microtaskRuns; }, 0);

function loopForever() {
  microtaskRuns += 1;
  if (microtaskRuns < 100_000) queueMicrotask(loopForever);   // a real bug would have no limit
}
queueMicrotask(loopForever);

await new Promise((resolve) => setTimeout(resolve, 20));
console.log("the 0 ms timer waited for all microtasks:", timerRanAt === 100_000);

let chunks = 0;
let timerSawChunks = null;
setTimeout(() => { timerSawChunks = chunks; }, 0);
function chunked() {
  chunks += 1;
  if (chunks < 1000) setImmediate(chunked);                    // yields: the timer can run in between
}
setImmediate(chunked);
await new Promise((resolve) => setTimeout(resolve, 50));
console.log("with setImmediate the timer ran in between:", timerSawChunks < 1000);
```

```text {filename="Output"}
the 0 ms timer waited for all microtasks: true
with setImmediate the timer ran in between: true
```

Read the results:
- Synchronous code first. Then the microtasks: `nextTick` before the promise callbacks in CommonJS. In this ES module, the promise-related callbacks ran first because the module is itself running inside a promise job. Then the event loop continued with the timer and the immediate callback. Their relative order here is not guaranteed.
- In the puzzle, `a1`, `b1` and `main` ran synchronously. `p1` ran before `a2`, because `await b()` needs extra microtask turns to resume.
- The recursive microtask kept the loop from reaching the timers phase until it finished. Chunking with `setImmediate` let the timer run in between.

{{< part "ops" "Rules for queues in real code" >}}

- **Do not write unbounded recursion on `nextTick` or microtasks.** A bug here freezes the process while the CPU is at 100%, and no log line or health check can run. If you need to repeat work, use `setImmediate`.
- **Keep callback APIs consistently asynchronous.** A function that calls its callback synchronously on a cache hit, and asynchronously on a miss, produces ordering bugs ("Zalgo"). Use `process.nextTick` or `queueMicrotask` to defer the cache-hit case.
- **Emit events after the caller can listen.** A constructor that emits `"ready"` immediately cannot be heard. Defer with `process.nextTick(() => this.emit("ready"))`.
- **Prefer promises and `queueMicrotask` in application code.** `process.nextTick` is a Node.js-specific tool for library authors. Its ordering against promises differs between CommonJS and ES modules, which is a source of confusion.
- **Errors in microtasks.** An exception in a `queueMicrotask` callback is an **uncaught exception** (the process ends unless you handle it). In a promise handler, it becomes a rejection. Choose on purpose.
- **Do not depend on ordering between queues** in production logic. Write code that is correct for any order. Use ordering knowledge to **read** code and tests, not to design clever behaviour.
- **`await` in a loop is fair, but not free.** Each `await` yields to the microtask queue, not to the event loop. A loop over a million items with `await` on values that are already available still starves I/O. Insert `await setImmediate()` in long loops.
- **Profile before you optimise ordering.** Reordering microtasks rarely helps. Reducing work or moving it off the main thread does.

| Symptom | Likely cause | First action |
|---|---|---|
| CPU 100%, no requests are served, timers never fire | A microtask or `nextTick` loop without end | Break the recursion, yield with `setImmediate` |
| `emit("ready")` is never received | The event is emitted before listeners are attached | Defer the emit with `process.nextTick` |
| Output order differs between `.cjs` and `.mjs` files | `nextTick` vs promise ordering at module start | Do not rely on that order |
| An uncaught exception from a tiny callback | `queueMicrotask` or `nextTick` threw | Catch inside the callback |

{{< part "impact" "What you can do now" >}}

- Explain microtasks, `process.nextTick` and `setImmediate`, and when each runs.
- Predict the order of output in mixed promise, `await` and timer code.
- Prevent starvation and ordering bugs in libraries and applications.

{{< callout type="exercise" title="Exercise: Predict, then verify" >}}
Write `orderOf(setup)` that runs the function `setup(log)`, waits until all pending work is finished (use a 10 ms timer after it), and returns the array of logged labels. Use it to verify these three claims about an ES module: (1) code after `await` runs after already-queued promise callbacks, (2) all `queueMicrotask` callbacks run before a `setImmediate` callback, and (3) the callbacks of two `setImmediate` calls keep their call order.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

async function orderOf(setup) {
  const labels = [];
  setup((label) => labels.push(label));
  await new Promise((resolve) => setTimeout(resolve, 10));
  return labels;
}

// (1) The continuation after `await` runs after promise callbacks that were queued earlier.
const first = await orderOf((log) => {
  Promise.resolve().then(() => log("then 1"));
  (async () => { await null; log("after await"); })();
  Promise.resolve().then(() => log("then 2"));
});
assert.deepEqual(first, ["then 1", "after await", "then 2"]);

// (2) Every queued microtask runs before the event loop gets to setImmediate.
const second = await orderOf((log) => {
  setImmediate(() => log("immediate"));
  queueMicrotask(() => log("microtask A"));
  queueMicrotask(() => { log("microtask B"); queueMicrotask(() => log("microtask C")); });
});
assert.deepEqual(second, ["microtask A", "microtask B", "microtask C", "immediate"]);

// (3) setImmediate callbacks run in the order in which they were scheduled.
const third = await orderOf((log) => {
  setImmediate(() => log("one"));
  setImmediate(() => log("two"));
});
assert.deepEqual(third, ["one", "two"]);
console.log("all three claims hold:", first.length + second.length + third.length === 9);
```

</details>

{{< quiz id="micro1" q="What happens if a microtask keeps scheduling another microtask without end?" options="The event loop never reaches timers or I/O|Node.js stops it after 1000 runs|It runs in a separate thread" answer="0" explain="Microtask queues are drained completely before the loop continues, so an endless chain starves everything else." >}}

**Further reading**

- [Node.js documentation: process.nextTick](https://nodejs.org/api/process.html#processnexttickcallback-args)
- [MDN: Using microtasks in JavaScript](https://developer.mozilla.org/en-US/docs/Web/API/HTML_DOM_API/Microtask_guide)
- [Node.js documentation: Understanding process.nextTick](https://nodejs.org/en/learn/asynchronous-work/event-loop-timers-and-nexttick#processnexttick)
