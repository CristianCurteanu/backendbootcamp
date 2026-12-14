---
title: "Worker Threads"
linkTitle: "Worker Threads"
description: "Keep the event loop responsive by moving CPU-bound work to worker threads, exchange data with postMessage, share memory with Atomics, and handle failures."
weight: 2
---

{{< part "concept" "Parallel JavaScript, with a price" >}}

Node.js runs your JavaScript on **one thread**. That is fine for I/O, because waiting costs nothing. It is a problem for **CPU-bound** work (hashing a large file, resizing an image, parsing megabytes of JSON, a heavy loop), because while that code runs, **no other request can be served**. The event loop lesson showed this stall.

**Worker threads** (`node:worker_threads`) fix it. A `Worker` is a **separate JavaScript thread** with its **own V8 isolate, event loop and memory**. The main thread and the worker do not share variables. They talk by **messages**:
- `worker.postMessage(value)` sends a value, which is **copied** with the structured clone algorithm (objects, arrays, Maps, typed arrays, but not functions),
- a large `ArrayBuffer` can be **transferred** instead of copied: the sender loses it, and the receiver gets it at no cost,
- a **`SharedArrayBuffer`** is memory that **both threads see**. Reading and writing it safely needs **`Atomics`**, because two threads can touch the same bytes at the same time.

Choose by workload:
- **I/O-bound** (network, disk, databases): stay on one thread, use async code. Workers do not make I/O faster.
- **CPU-bound** and long enough to hurt (tens of milliseconds or more): use a worker.
- **Different program**, or isolation from crashes needed: use a child process.

A worker thread runs CPU-heavy code on its own thread with its own heap, and talks to the main thread by messages.

```mermaid
flowchart LR
  M["Main thread: event loop stays responsive"] -->|"postMessage(task)"| W["Worker thread: CPU-heavy work"]
  W -->|"postMessage(result)"| M
```

{{< part "code" "Offload work, share memory, handle errors" >}}

### Busy work and the worker side

The same file is the main program and the worker, chosen by isMainThread.

```js {output=auto}
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";

function busyFor(ms) {
  const end = performance.now() + ms;
  let spins = 0;
  while (performance.now() < end) spins += 1;
  return spins;
}

if (!isMainThread) {
  // ----- worker side -----
  if (workerData.task === "busy") {
    busyFor(workerData.ms);
    parentPort.postMessage({ finished: true });
  } else if (workerData.task === "count") {
    const counter = new Int32Array(workerData.shared);
    for (let i = 0; i < workerData.times; i += 1) Atomics.add(counter, 0, 1);
    parentPort.postMessage("counted");
  } else if (workerData.task === "transfer") {
    parentPort.once("message", (buffer) => parentPort.postMessage(buffer.byteLength));
  } else if (workerData.task === "throw") {
    throw new RangeError("worker failed on purpose");
  }
} else {
  // ----- main thread -----
  const url = new URL(import.meta.url);
  const run = (data, options = {}) => new Worker(url, { workerData: data, ...options });
  const done = (worker) => new Promise((resolve, reject) => {
    worker.once("message", resolve);
    worker.once("error", reject);
  });

```

### Keep the main thread free, and share memory

A ticker keeps running while the worker computes, and a shared buffer needs no copy.

```js {cont=true}
  let ticks = 0;
  const heartbeat = setInterval(() => { ticks += 1; }, 10);
  await done(run({ task: "busy", ms: 200 }));
  clearInterval(heartbeat);
  console.log("main thread kept ticking during 200ms of worker CPU work:", ticks >= 8);

  let blockedTicks = 0;
  const blockedHeartbeat = setInterval(() => { blockedTicks += 1; }, 10);
  await new Promise((resolve) => setTimeout(resolve, 0));
  busyFor(200);                                                      // the same work on the main thread
  clearInterval(blockedHeartbeat);
  console.log("the same work on the main thread blocked the timer:", blockedTicks <= 1);

  const sharedBuffer = new SharedArrayBuffer(4);
  const counter = new Int32Array(sharedBuffer);
  await Promise.all(
    Array.from({ length: 4 }, () => done(run({ task: "count", shared: sharedBuffer, times: 25_000 }))),
  );
  console.log("4 workers x 25000 atomic increments =", Atomics.load(counter, 0));

```

### Transfer data and handle errors

Transferring a buffer moves ownership, and a worker error reaches the main thread.

```js {cont=true}
  const transferWorker = run({ task: "transfer" });
  const buffer = new ArrayBuffer(1024);
  transferWorker.postMessage(buffer, [buffer]);
  const seenByWorker = await done(transferWorker);
  console.log("transferred:", { workerSaw: seenByWorker, senderNowHas: buffer.byteLength });

  try {
    await done(run({ task: "throw" }));
  } catch (error) {
    console.log("an error in the worker rejects here:", error.name, "-", error.message);
  }
}
```

```text {filename="Output"}
main thread kept ticking during 200ms of worker CPU work: true
the same work on the main thread blocked the timer: true
4 workers x 25000 atomic increments = 100000
transferred: { workerSaw: 1024, senderNowHas: 0 }
an error in the worker rejects here: RangeError - worker failed on purpose
```

Read the results:
- The same 200 ms of CPU work **blocked the main thread's timer** when it ran there, and did not when it ran in a worker.
- Four workers added to **one shared counter**, and the total is exact, because `Atomics.add` is an **atomic read-modify-write**. A plain `counter[0] += 1` from several threads can lose updates.
- After the transfer, the sender's buffer has length `0`: the memory moved to the worker.
- An uncaught exception in a worker becomes an **`error` event** on the `Worker` object in the main thread, with the same error type.
- One file is both the main program and the worker. `isMainThread` tells the two roles apart.

{{< part "ops" "Workers in production" >}}

- **Measure first.** A worker costs tens of milliseconds to start and some megabytes of memory. For work shorter than a few milliseconds, messaging overhead can be greater than the gain.
- **Use a pool, not one worker per task.** Create a fixed number of workers (at most `os.availableParallelism()`), queue the tasks, and reuse the threads. Libraries such as `piscina` implement this. Starting a worker per request lets a burst of traffic exhaust memory.
- **Always listen for `error` and `exit`.** A worker that throws, or that is killed for running out of memory, must not leave a promise unresolved forever. Reject pending tasks and replace the worker.
- **Limit worker memory with `resourceLimits`** (`maxOldGenerationSizeMb` and others), so a runaway task ends one worker and not the whole process.
- **Prefer messages over shared memory.** `SharedArrayBuffer` is fast, but it brings the problems of threaded programming: data races, ordering and deadlocks. Use it for counters, flags and large numeric arrays, and use `Atomics` for every shared read and write.
- **Transfer large buffers; copy small values.** Structured cloning a 100 MB array costs time and doubles memory.
- **Workers do not speed up I/O, and they do not isolate secrets.** They share the process, its environment and its permissions.
- **Terminate cleanly.** `await worker.terminate()` stops a worker and returns after it has exited. Do this during shutdown, so the process can exit.

{{< part "impact" "What you can do now" >}}

- Recognize CPU-bound work, and move it to a worker so the event loop stays responsive.
- Exchange data with `postMessage`, `workerData`, transfer lists and `SharedArrayBuffer` with `Atomics`.
- Handle worker errors, and explain why a pool is better than one worker per request.

{{< callout type="exercise" title="Exercise: A parallel sum" >}}
Write `async function parallelSum(numbers, workers = 4)` that splits the array into at most `workers` slices, sums each slice in its **own worker thread**, and returns the total. It must work for an empty array and for fewer numbers than workers, and it must **reject** if a worker fails. Put the worker code in the same file, selected with `isMainThread`. Test it against a plain `reduce`, and with a failing worker.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";

if (!isMainThread) {
  if (workerData.fail) throw new Error("worker asked to fail");
  parentPort.postMessage(workerData.slice.reduce((sum, value) => sum + value, 0));
} else {
  const runWorker = (data) => new Promise((resolve, reject) => {
    const worker = new Worker(new URL(import.meta.url), { workerData: data });
    worker.once("message", resolve);
    worker.once("error", reject);
    worker.once("exit", (code) => {
      if (code !== 0) reject(new Error(`worker stopped with exit code ${code}`));
    });
  });

  async function parallelSum(numbers, workers = 4, { fail = false } = {}) {
    if (numbers.length === 0) return 0;
    const sliceSize = Math.ceil(numbers.length / workers);
    const slices = [];
    for (let start = 0; start < numbers.length; start += sliceSize) {
      slices.push(numbers.slice(start, start + sliceSize));
    }
    const partials = await Promise.all(slices.map((slice) => runWorker({ slice, fail })));
    return partials.reduce((sum, value) => sum + value, 0);
  }

  const numbers = Array.from({ length: 1000 }, (_, index) => index + 1);
  assert.equal(await parallelSum(numbers), numbers.reduce((a, b) => a + b, 0));
  assert.equal(await parallelSum([]), 0);
  assert.equal(await parallelSum([5, 6], 8), 11);
  await assert.rejects(parallelSum([1, 2, 3], 2, { fail: true }), /worker asked to fail/);
  console.log("parallelSum matches reduce and reports worker failures");
}
```

</details>

{{< quiz id="wt1" q="When is a worker thread the right tool?" options="For CPU-bound work that would block the event loop|To make database queries faster|To read many files at the same time" answer="0" explain="Workers add parallel CPU time. I/O is already concurrent on one thread, so workers do not speed it up, and the cost of starting them is only worth it for heavy computation." >}}

**Further reading**

- [Node.js documentation: Worker threads](https://nodejs.org/api/worker_threads.html)
- [Node.js documentation: Don't block the event loop](https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop)
- [MDN: Atomics](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Atomics)
