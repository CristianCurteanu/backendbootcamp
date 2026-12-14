---
title: "V8 and libuv"
linkTitle: "V8 and libuv"
description: "See how Node.js divides work between V8, which runs JavaScript, and libuv, which handles I/O and a thread pool, and why this explains its performance."
weight: 1
---

{{< part "concept" "Why you need a model of the runtime" >}}

Most performance and reliability problems in Node.js come from a wrong picture of what runs where. If you think that "async" means "in parallel on other cores", you will block the main thread by accident. If you think that all I/O uses threads, you will misjudge how many connections one process can hold. A correct model is small:

- **V8** compiles and runs your JavaScript, manages the **heap** (your objects) and the **call stack**, and collects garbage. It runs on **one main thread**. It knows nothing about files or sockets.
- **libuv** is a C library that connects Node.js to the operating system. It owns the **event loop** and provides two ways to do work without blocking JavaScript:
  1. **Operating-system asynchronous I/O** (epoll on Linux, kqueue on macOS, IOCP on Windows) for **network sockets**, pipes and timers. No thread is needed per connection: the kernel tells libuv which sockets are ready.
  2. A **thread pool** (4 threads by default) for work that has no good asynchronous system call: most **file system** operations, `dns.lookup`, and CPU-heavy built-in work such as `crypto.pbkdf2`, `crypto.scrypt` and `zlib`.
- **The Node.js core** is the glue: C++ bindings and the JavaScript modules (`node:fs`, `node:http`) that translate your calls into libuv requests, and turn the results back into callbacks and promises.

So "non-blocking" means **your JavaScript does not wait**. The waiting is done by the kernel or by pool threads, and your callback runs on the main thread when the result is ready. Your own JavaScript is never parallel (except in worker threads, covered later).

V8 runs your JavaScript on one thread, and libuv does the waiting for files, sockets and timers.

```mermaid
flowchart TD
  J["JavaScript call stack (V8, one thread)"] -->|"fs.readFile, fetch, setTimeout"| L["libuv"]
  L --> P["Thread pool: files, DNS, crypto"]
  L --> E["Kernel async I/O: sockets"]
  P -->|"callback queued"| Q["Event loop"]
  E -->|"callback queued"| Q
  Q --> J
```

{{< part "code" "Look at the parts, and measure the thread pool" >}}

The first block reads facts from the runtime. The second block shows that the **thread pool** is a real limit: four `pbkdf2` jobs run side by side with a pool of four threads, and one after the other with a pool of one.

```js {output=auto}
import v8 from "node:v8";
import os from "node:os";

const parts = ["node", "v8", "uv", "modules"];
console.log("components present:", parts.map((name) => `${name}=${name in process.versions}`).join(" "));

const heap = v8.getHeapStatistics();
console.log("V8 heap numbers available:", ["total_heap_size", "used_heap_size", "heap_size_limit"].every((key) => typeof heap[key] === "number"));
console.log("heap limit is larger than what is used now:", heap.heap_size_limit > heap.used_heap_size);
console.log("cores visible to Node.js (a positive number):", os.availableParallelism() > 0);
console.log("active resources right now:", process.getActiveResourcesInfo().length >= 0 ? "listed by process.getActiveResourcesInfo()" : "");
```

```text {filename="Output"}
components present: node=true v8=true uv=true modules=true
V8 heap numbers available: true
heap limit is larger than what is used now: true
cores visible to Node.js (a positive number): true
active resources right now: listed by process.getActiveResourcesInfo()
```

```js {output=auto}
import { spawnSync } from "node:child_process";
import os from "node:os";

const job = `
import { pbkdf2 } from "node:crypto";
const started = performance.now();
let finished = 0;
for (let i = 0; i < 4; i += 1) {
  pbkdf2("password", "salt", 300000, 32, "sha256", () => {
    if (++finished === 4) console.log(performance.now() - started);
  });
}
`;
const time = (poolSize) => Number(spawnSync(process.execPath, ["--input-type=module", "--eval", job], {
  encoding: "utf8",
  env: { PATH: process.env.PATH, UV_THREADPOOL_SIZE: String(poolSize) },
}).stdout);

if (os.availableParallelism() < 4) {
  console.log("this machine exposes fewer than 4 cores, so the pool comparison is skipped");
} else {
  const one = time(1);
  const four = time(4);
  console.log("four jobs, pool of 1 thread is at least 1.5x slower than a pool of 4:", one > four * 1.5);
}
```

```text {filename="Output"}
four jobs, pool of 1 thread is at least 1.5x slower than a pool of 4: true
```

Read the results:
- The runtime exposes the versions of its parts (`v8`, `uv`) and gives numbers about the V8 heap, and a default **heap limit** (usually a few gigabytes; a process that exceeds it is stopped).
- With one pool thread, the four hashes ran one after another. With four threads, they ran at the same time on different cores. The **main thread stayed free** in both cases, but the **pool** was the bottleneck.

{{< part "ops" "What this model predicts in production" >}}

- **One slow synchronous function slows everything.** There is one main thread. Heavy parsing, big `JSON.parse`, a regular expression with catastrophic backtracking, or a synchronous `crypto` call blocks all connections. Measure event loop delay (a later lesson), and move heavy work to worker threads or another service.
- **The thread pool is shared.** File reads, DNS lookups with `dns.lookup`, compression and password hashing queue up behind the same four threads. If you hash many passwords at once, file reads and DNS lookups wait. Raise `UV_THREADPOOL_SIZE` (up to 1024, **set before the first pool use**, so in the environment, not in code) when you measure queueing, and not before.
- **Sockets scale, files do not scale the same way.** One process can hold tens of thousands of idle connections, because no thread is used per connection. A pool of four threads limits how many **file operations** run at once.
- **Memory has a ceiling.** V8's old-space limit is derived from the machine memory, and you can set it with `--max-old-space-size=<MB>`. In containers, set it **below** the container limit (leave room for buffers and native memory), or the kernel kills the process (out of memory) before V8 can throw its own error.
- **Buffers live outside the V8 heap.** `Buffer` memory is allocated by the runtime. `process.memoryUsage().rss` (the real memory of the process) can be much bigger than `heapUsed`.
- **Native modules run in your process.** A crash or a leak in a C++ addon is a crash or a leak of the whole service. Prefer pure JavaScript packages when they are fast enough, and pin versions of native ones.
- **A new Node.js release changes V8.** Performance characteristics, language features and some behaviours change with the V8 version. Test upgrades, and read the release notes.
- **Do not guess, profile.** Use `node --cpu-prof` for CPU, and `--heap-prof` or snapshots for memory (a later lesson).

| Symptom | Likely cause | First action |
|---|---|---|
| All requests stall for a while, CPU at 100% on one core | Synchronous CPU work on the main thread | Profile with `--cpu-prof`, move the work out |
| Password hashing makes file reads slow | Shared thread pool is saturated | Limit concurrency of hashing, or raise `UV_THREADPOOL_SIZE` |
| Container is killed with exit code 137 | Memory limit exceeded (kernel OOM) | Set `--max-old-space-size` below the limit, and find the growth |
| `rss` is far above `heapUsed` | Buffers and native memory | Inspect `process.memoryUsage()` fields (`external`, `arrayBuffers`) |

{{< part "impact" "What you can do now" >}}

- Say what V8, libuv and the Node.js core each do, and where your JavaScript runs.
- Explain the difference between OS-level async I/O and the thread pool, and what limits each.
- Predict which workloads block the main thread, and where to look first.

{{< callout type="exercise" title="Exercise: Measure the pool and the loop together" >}}
Write `async function poolDemo()` that starts **four** `crypto.pbkdf2` jobs (with `pbkdf2` from `node:crypto`, 100,000 iterations) and, at the same time, a `setInterval` of 10 ms that counts ticks. It returns `{ ticksDuringHashing, hashes }`. Check that `hashes` is 4 and that `ticksDuringHashing` is **greater than 0**, which proves that the main thread kept running while the pool worked. Then add a variant that uses `pbkdf2Sync` for the same four hashes, and check that the interval got **no ticks** during the synchronous work (it was blocked).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { pbkdf2, pbkdf2Sync } from "node:crypto";
import { promisify } from "node:util";

const pbkdf2Async = promisify(pbkdf2);
const ITERATIONS = 400_000;

async function poolDemo() {
  let ticks = 0;
  const timer = setInterval(() => { ticks += 1; }, 5);
  const hashes = await Promise.all(Array.from({ length: 4 }, (_, i) => pbkdf2Async(`pw${i}`, "salt", ITERATIONS, 32, "sha256")));
  clearInterval(timer);
  return { ticksDuringHashing: ticks, hashes: hashes.length };
}

async function blockingDemo() {
  let ticks = 0;
  const timer = setInterval(() => { ticks += 1; }, 5);
  for (let i = 0; i < 4; i += 1) pbkdf2Sync(`pw${i}`, "salt", ITERATIONS, 32, "sha256");
  clearInterval(timer);                 // the timer could not run while the loop was busy
  return ticks;
}

const asyncResult = await poolDemo();
assert.equal(asyncResult.hashes, 4);
assert.ok(asyncResult.ticksDuringHashing > 0, "the event loop kept running");
assert.equal(await blockingDemo(), 0);
console.log("async: the loop ticked", asyncResult.ticksDuringHashing > 0, "| sync: the loop was blocked");
```

</details>

{{< quiz id="v81" q="Which part of Node.js runs your JavaScript?" options="V8, on the main thread|libuv threads|The operating system kernel" answer="0" explain="V8 runs JavaScript on one main thread. libuv and the kernel do the waiting for I/O and run pool work." >}}

**Further reading**

- [Node.js documentation: Overview of blocking vs non-blocking](https://nodejs.org/en/learn/asynchronous-work/overview-of-blocking-vs-non-blocking)
- [libuv documentation: Design overview](https://docs.libuv.org/en/v1.x/design.html)
- [V8 documentation](https://v8.dev/docs)
