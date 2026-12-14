---
title: "Measuring Performance"
linkTitle: "Measuring Performance"
description: "Measure Node.js code correctly with performance.now, warm-up and medians, watch event loop delay and memory, and capture a CPU profile before you optimize."
weight: 6
---

{{< part "concept" "Measure, then change" >}}

Guessing where Node.js code is slow is usually wrong. Measure first.

**Timing a piece of code** with `performance.now()` (a high-resolution monotonic clock, in milliseconds) is easy, and easy to get wrong:
- **The first runs are slow.** V8 compiles hot functions as it learns about them, so run a **warm-up** before measuring.
- **One run is noise.** Take many runs and report the **median** (and a high percentile), not the minimum or the average, which outliers distort.
- **Dead code gets removed.** If a result is never used, the engine may skip the work. Use the result.
- **Measure the real thing.** Real input sizes, real data shapes, and a similar machine.

**The event loop** is the other metric that matters in a server. If any callback runs for 200 ms, **every other request waits** 200 ms. **`monitorEventLoopDelay`** records how late the loop's timer fires, as a histogram. Watch its p99 and max.

**Memory**: `process.memoryUsage()` reports `rss` (the whole process), `heapTotal` and `heapUsed` (V8's heap), and `external` (Buffers and native memory). A heap that only grows is a leak.

**Profiling** shows where time goes. `node --cpu-prof app.js` writes a `.cpuprofile` file when the process exits, which Chrome DevTools or VS Code opens as a flame graph. `--heap-prof` does the same for allocations.

Measure first, find whether the limit is CPU, event loop or memory, change one thing, and measure again.

```mermaid
flowchart LR
  M["Measure: benchmark, event loop delay, memory"] --> F["Find the bottleneck: CPU profile or heap snapshot"] --> C["Change one thing"] --> V{"Faster than before?"}
  V -->|yes| K["Keep it and the benchmark"]
  V -->|no| M
```

{{< part "code" "Benchmark carefully, watch the loop, capture a profile" >}}

### A benchmark helper

Warm up, repeat, and report the median.

```js {output=auto}
import { performance, monitorEventLoopDelay } from "node:perf_hooks";
import { spawnSync } from "node:child_process";
import { mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

// 1. A small benchmark helper: warm-up, many runs, median.
function benchmark(fn, { warmup = 5, runs = 15 } = {}) {
  for (let i = 0; i < warmup; i += 1) fn();
  const samples = [];
  for (let i = 0; i < runs; i += 1) {
    const start = performance.now();
    fn();
    samples.push(performance.now() - start);
  }
  samples.sort((a, b) => a - b);
  return { median: samples[Math.floor(samples.length / 2)], max: samples.at(-1) };
}

const items = Array.from({ length: 2000 }, (_, i) => `item-${i}`);

const slow = () => {                                                 // scans the whole array for every lookup
  let seen = [];
  for (const item of items) if (!seen.includes(item)) seen.push(item);
  return seen.length;
};
const fast = () => {
  const seen = new Set();
  for (const item of items) seen.add(item);
  return seen.size;
};

const slowResult = benchmark(slow);
const fastResult = benchmark(fast);
console.log("both versions give the same answer:", slow() === fast());
console.log("the Set version is at least 5 times faster by median:", fastResult.median * 5 < slowResult.median);

```

### Event loop delay and memory

A histogram records how late the loop runs, and memoryUsage shows what data costs.

```js {cont=true}
// 2. Event loop delay: a blocking callback delays everything else.
const histogram = monitorEventLoopDelay({ resolution: 10 });
histogram.enable();
await new Promise((resolve) => setTimeout(resolve, 50));              // a healthy loop
const healthy = histogram.max / 1e6;                                   // nanoseconds to milliseconds
histogram.reset();
setTimeout(() => { const end = performance.now() + 120; while (performance.now() < end); }, 0);   // 120 ms of blocking work
await new Promise((resolve) => setTimeout(resolve, 200));
histogram.disable();
console.log("healthy loop max delay is under 100 ms:", healthy < 100);
console.log("a 120 ms blocking callback shows up as a delay over 80 ms:", histogram.max / 1e6 > 80);

// 3. Memory numbers.
const before = process.memoryUsage().heapUsed;
const hold = Array.from({ length: 200_000 }, (_, i) => ({ id: i, name: `user-${i}` }));
const after = process.memoryUsage().heapUsed;
console.log("holding 200,000 objects grew the heap by more than 5 MB:", after - before > 5 * 1024 * 1024, "| objects:", hold.length);

```

### A CPU profile of a child process

The child runs with --cpu-prof, and the profile file is read back.

```js {cont=true}
// 4. A CPU profile of a child process, written when it exits.
const directory = await mkdtemp(join(tmpdir(), "prof-"));
const child = spawnSync(process.execPath, ["--cpu-prof", "--cpu-prof-dir", directory, "-e", "let x = 0; for (let i = 0; i < 5e7; i++) x += i % 3; console.log('child done')"], { encoding: "utf8", env: { PATH: process.env.PATH } });
const files = (await readdir(directory)).filter((name) => name.endsWith(".cpuprofile"));
const profile = JSON.parse(await readFile(join(directory, files[0]), "utf8"));
console.log("child output:", child.stdout.trim(), "| profile files:", files.length, "| has call tree nodes:", profile.nodes.length > 0);
await rm(directory, { recursive: true });
```

```text {filename="Output"}
both versions give the same answer: true
the Set version is at least 5 times faster by median: true
healthy loop max delay is under 100 ms: true
a 120 ms blocking callback shows up as a delay over 80 ms: true
holding 200,000 objects grew the heap by more than 5 MB: true | objects: 200000
child output: child done | profile files: 1 | has call tree nodes: true
```

Read the results:
- The benchmark runs a warm-up, takes 15 samples and reports the **median**. The `Set` version does the same job much faster, because `Array.prototype.includes` scans the whole array each time, which is quadratic, while a `Set` lookup takes constant time.
- The event loop histogram stayed small while the loop was idle, and a **120 ms blocking callback** showed up as a delay of about that size. During those 120 ms no other callback or request could run.
- Holding 200,000 small objects grew `heapUsed` by megabytes, a quick way to see what a data structure costs.
- `--cpu-prof` produced a `.cpuprofile` file with the call tree. Open it in Chrome DevTools (Performance, then load profile) or VS Code to see which functions took the time.

{{< part "ops" "Performance work in production" >}}

- **Find the bottleneck before changing code.** CPU-bound, event-loop-blocked, waiting on a database, or memory-bound problems have different fixes. A flame graph from `--cpu-prof` or `0x`/`clinic` shows CPU, and database slow-query logs show the rest.
- **Never block the event loop.** Move CPU-heavy work to worker threads, avoid synchronous APIs (`readFileSync`, `crypto.pbkdf2Sync`) in request handlers, and split long loops. Alert on event loop delay p99.
- **Measure under load,** with a load generator such as `autocannon`, against a production-like build (`NODE_ENV=production`). An idle service has an uninteresting profile.
- **Compare before and after with the same method,** and keep the benchmark in the repository, so the improvement is proven and cannot regress silently. Report medians and spread, and run on a quiet machine.
- **Heap growth that never levels off is a leak.** Take two heap snapshots a few minutes apart (`--heapsnapshot-signal=SIGUSR2`, or `v8.writeHeapSnapshot()`), and compare in DevTools to see what grows. Typical causes are unbounded caches, listeners that are never removed, and closures holding large objects.
- **Know the V8 knobs.** `--max-old-space-size=<MB>` sets the heap limit (set it below the container limit), and in containers a process killed with `exit code 137` was usually OOM-killed.
- **Prefer simple fixes:** a better algorithm or data structure (the `Set` above), fewer round trips (batching), caching, streaming instead of buffering, and compression. Micro-optimizations rarely matter next to those.
- **Production-safe observability:** metrics (Prometheus), traces (OpenTelemetry) and continuous profiling give the history that a local benchmark cannot.

{{< part "impact" "What you can do now" >}}

- Benchmark with a warm-up and a median, and avoid the usual measurement mistakes.
- Detect a blocked event loop with `monitorEventLoopDelay`, and read memory numbers.
- Capture a CPU profile with `--cpu-prof` and pick the right tool for the kind of problem.

{{< callout type="exercise" title="Exercise: A benchmark helper that is testable" >}}
Write `benchmark(fn, { warmup, runs, now })` that calls `fn` `warmup` times without timing, then `runs` times with timing from the injected `now()` (milliseconds), and returns `{ median, p95, min, max, runs }`. For an even number of samples, the median is the mean of the two middle values. `p95` is the sample at index `Math.ceil(0.95 * n) - 1` of the sorted samples. Reject `runs < 1`. Test with a fake clock where `fn` advances the clock by a scripted list of durations: check the warm-up calls are not measured, the median for odd and even counts, p95, min and max, and the error.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function benchmark(fn, { warmup = 3, runs = 10, now = () => performance.now() } = {}) {
  if (!Number.isInteger(runs) || runs < 1) throw new RangeError("runs must be a positive integer");
  for (let i = 0; i < warmup; i += 1) fn();
  const samples = [];
  for (let i = 0; i < runs; i += 1) {
    const start = now();
    fn();
    samples.push(now() - start);
  }
  samples.sort((a, b) => a - b);
  const middle = Math.floor(samples.length / 2);
  const median = samples.length % 2 === 1 ? samples[middle] : (samples[middle - 1] + samples[middle]) / 2;
  return {
    median,
    p95: samples[Math.ceil(0.95 * samples.length) - 1],
    min: samples[0],
    max: samples.at(-1),
    runs: samples.length,
  };
}

function scripted(durations) {
  let clock = 0;
  let call = 0;
  return {
    now: () => clock,
    fn: () => { clock += durations[call % durations.length]; call += 1; },
    calls: () => call,
  };
}

// Warm-up calls use the first durations but are not measured; use a constant clock step to prove it.
const odd = scripted([100, 100, 5, 1, 3]);
const resultOdd = benchmark(odd.fn, { warmup: 2, runs: 3, now: odd.now });
assert.deepEqual(resultOdd, { median: 3, p95: 5, min: 1, max: 5, runs: 3 });
assert.equal(odd.calls(), 5);

const even = scripted([10, 20, 30, 40]);
const resultEven = benchmark(even.fn, { warmup: 0, runs: 4, now: even.now });
assert.equal(resultEven.median, 25);
assert.equal(resultEven.p95, 40);
assert.equal(resultEven.min, 10);

assert.throws(() => benchmark(() => {}, { runs: 0 }), RangeError);
console.log("the benchmark skips warm-up, and reports median, p95, min and max");
```

</details>

{{< quiz id="perf1" q="Why report the median of many runs instead of one measurement?" options="One run is noisy and early runs are slow, while the median ignores outliers|The median is always the fastest time|Node.js can only time a function once" answer="0" explain="Warm-up effects, garbage collection and other processes make single timings unreliable. Repeating after a warm-up and using the median gives a stable figure." >}}

**Further reading**

- [Node.js documentation: Performance measurement APIs](https://nodejs.org/api/perf_hooks.html)
- [Node.js documentation: Profiling Node.js applications](https://nodejs.org/en/learn/getting-started/profiling)
- [Node.js documentation: monitorEventLoopDelay](https://nodejs.org/api/perf_hooks.html#perf_hooksmonitoreventloopdelayoptions)
