---
title: "Memory and Garbage Collection"
linkTitle: "Memory and Garbage Collection"
description: "Understand the V8 heap and generational garbage collection, recognise common memory leaks in services, and measure and limit memory use."
weight: 5
---

{{< part "concept" "Why memory needs attention in a long-running process" >}}

A script runs for a second and exits, so memory hardly matters. A service runs for weeks. A leak of one kilobyte per request is invisible in a test and fills a gigabyte in a day. **Garbage collection (GC)** frees objects that nothing can reach any more, so you do not call `free`. But GC only frees what is **unreachable**. If your code still holds a reference by mistake, the object stays, and that is a **leak**.

V8 splits its heap by object age (**generational** collection), because most objects die young:
- **New space** (young generation): small, collected often and quickly (a **scavenge**). Objects that survive two scavenges move to old space.
- **Old space**: large, collected less often with a **mark-and-sweep/compact** algorithm that runs mostly in parallel and incrementally, so pauses stay short.

An object is **reachable** if you can get to it from a **root**: global variables, the call stack, active timers, event listeners, and module-level variables. Common leaks are all "something reachable keeps growing":
- a `Map`, array or object used as a **cache** with no limit,
- **event listeners** added on each request and never removed,
- **closures** that capture big objects, stored in a long-lived place,
- **timers** that are never cleared,
- a global list of "all connections" that forgets to remove closed ones.

Objects start in the young generation, survivors are promoted to the old generation, and each is collected differently.

```mermaid
flowchart LR
  N["New object"] --> Y["Young generation: fast, frequent scavenge"]
  Y -->|"survives twice"| O["Old generation: mark and sweep, less often"]
  Y -->|"unreachable"| F["Freed"]
  O -->|"unreachable"| F
```

{{< part "code" "Watch memory grow, leak, and recover" >}}

This program runs in a child process with `--expose-gc`, so it can force collections and compare numbers fairly. It compares **relative** growth, not absolute megabytes.

```js {output=auto}
import { spawnSync } from "node:child_process";

const experiment = `
import { EventEmitter } from "node:events";
const used = () => { global.gc(); global.gc(); return process.memoryUsage().heapUsed; };
const mb = (bytes) => bytes / 1048576;
const report = (label, grown) => console.log(label.padEnd(44), grown);

// 1. Temporary garbage is collected.
let base = used();
(() => { const temp = Array.from({ length: 300_000 }, (_, i) => ({ i, text: "row " + i })); return temp.length; })();
report("temporary objects are freed:", mb(used() - base) < 2);

// 2. A reference keeps the data alive.
base = used();
let held = Array.from({ length: 300_000 }, (_, i) => ({ i, text: "row " + i }));
report("a variable keeps its data alive:", mb(used() - base) > 10);
held = null;
report("after dropping the reference it is freed:", mb(used() - base) < 2);

// 3. An unbounded cache is a leak.
base = used();
const cache = new Map();
for (let i = 0; i < 200_000; i += 1) cache.set("key" + i, { payload: "x".repeat(20) });
report("an unbounded Map keeps growing:", mb(used() - base) > 10);
cache.clear();

// 4. A listener that is never removed keeps its closure (and data) alive.
base = used();
const bus = new EventEmitter();
bus.setMaxListeners(0);
for (let i = 0; i < 20_000; i += 1) {
  const bigData = new Array(100).fill(i);
  bus.on("tick", () => bigData.length);
}
report("20,000 forgotten listeners keep their closures:", mb(used() - base) > 5);
bus.removeAllListeners();
report("removing the listeners frees them:", mb(used() - base) < 2);

// 5. WeakMap lets the key's lifetime decide.
base = used();
const meta = new WeakMap();
(() => { for (let i = 0; i < 100_000; i += 1) meta.set({ id: i }, { note: "x".repeat(20) }); })();
report("WeakMap entries die with their keys:", mb(used() - base) < 3);
`;
const result = spawnSync(process.execPath, ["--expose-gc", "--input-type=module", "--eval", experiment], { encoding: "utf8" });
console.log(result.stdout.trim() || result.stderr.trim());
```

```text {filename="Output"}
temporary objects are freed:                 true
a variable keeps its data alive:             true
after dropping the reference it is freed:    true
an unbounded Map keeps growing:              true
20,000 forgotten listeners keep their closures: true
removing the listeners frees them:           true
WeakMap entries die with their keys:         true
```

Read the results:
- Temporary objects disappear at the next collection. A variable that still points at the data keeps it, and setting it to `null` releases it.
- The unbounded `Map` and the forgotten listeners are **reachable**, so GC cannot free them, until the references are removed (`clear`, `removeAllListeners`).
- A `WeakMap` holds its keys **weakly**: when a key object has no other reference, the entry disappears with it.

{{< part "ops" "Finding and limiting memory problems" >}}

- **Chart memory in production:** `rss`, `heapUsed`, `external` and `arrayBuffers` from `process.memoryUsage()`, plus GC pause time (`perf_hooks` `PerformanceObserver` with `gc` entries). A **sawtooth** pattern (grows, then drops) is healthy. A rising baseline after each drop is a leak.
- **Find the leak with heap snapshots.** Take a snapshot, run load, force GC, take another, and compare in Chrome DevTools: look at the objects whose count grows. `node --heapsnapshot-signal=SIGUSR2` writes a snapshot when you send the signal, and `v8.writeHeapSnapshot()` does it from code. A snapshot **pauses the process and needs about twice the heap in memory**, so be careful in production.
- **Set limits deliberately.** `--max-old-space-size=<MB>` sets the V8 old-space limit. In a container, choose a value **below** the container limit (about 75% is a common start), because Buffers and native memory live outside the V8 heap. Test what happens at the limit: a clean `FATAL ERROR: ... heap out of memory` and restart is better than a silent kernel kill.
- **Bound every cache.** Use a maximum size and eviction (an LRU, as in the earlier exercise), or a time-to-live. Prefer a tested library, or move the cache to Redis.
- **Remove listeners and clear timers.** Match each `on` with an `off`, use `once` where it fits, and pass `{ signal }` to cancel. Node.js prints `MaxListenersExceededWarning` after 11 listeners on one event, which is often the first sign of a leak. Do not silence it with `setMaxListeners(0)` before you understand the reason.
- **Do not hold request data in module scope.** A module-level array of "recent requests" that is never trimmed is a leak. Keep request data in the handler and let it go out of scope.
- **Stream large data.** Reading a 1 GB file or a large query result into one array creates a huge, long-lived object. Stream or paginate instead.
- **Be careful with `Buffer.slice` and `subarray`.** A small view into a big Buffer keeps the whole big Buffer alive. Copy (`Buffer.from(view)`) when you keep it for long.
- **`WeakRef` and `FinalizationRegistry` are tools of last resort.** GC timing is not deterministic, so never rely on a finaliser for correctness (for example to close files).
- **Set `NODE_OPTIONS` in one place** (the container or process manager), so that every Node.js process, including tools you start, uses the same limits.

```bash {norun=true}
node --max-old-space-size=1536 server.js
node --heapsnapshot-signal=SIGUSR2 server.js   # then: kill -USR2 <pid>
node --heap-prof server.js                     # sampling heap profile on exit
node --trace-gc server.js                      # print every collection
```

| Symptom | Likely cause | First action |
|---|---|---|
| `rss` grows steadily over days | A leak: cache, listeners, closures, timers | Compare two heap snapshots |
| `MaxListenersExceededWarning` | Listeners added per request and not removed | Remove them, or restructure |
| `FATAL ERROR: Reached heap limit` | Heap limit hit | Find the growth first; raise the limit only with a reason |
| Killed with exit code 137, but no V8 error | Container memory limit, native or Buffer memory | Lower `--max-old-space-size`, check `external` and `arrayBuffers` |

{{< part "impact" "What you can do now" >}}

- Describe generational garbage collection, and what makes an object reachable.
- Recognise the common leaks (caches, listeners, closures, timers) and fix them.
- Measure, chart and limit memory in a service, and collect heap snapshots safely.

{{< callout type="exercise" title="Exercise: Fix a leaking registry" >}}
The class `Registry` below keeps a handler for every connection id in a plain `Map`, and never removes it. Write a **fixed** version `BoundedRegistry` with `add(id, handler)`, `remove(id)`, `size`, and a **maximum number of entries**: when the maximum is exceeded, the **oldest** entry is removed. Then write a test that adds 10,000 ids with a maximum of 100 and checks that `size` stays at most 100, that the newest 100 are present, and that `remove` frees an entry.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

class BoundedRegistry {
  #max;
  #entries = new Map();

  constructor(max) {
    if (!Number.isInteger(max) || max < 1) throw new RangeError("max must be a positive integer");
    this.#max = max;
  }

  add(id, handler) {
    this.#entries.delete(id);                       // re-adding moves the id to the newest position
    this.#entries.set(id, handler);
    if (this.#entries.size > this.#max) {
      const oldest = this.#entries.keys().next().value;
      this.#entries.delete(oldest);
    }
  }

  remove(id) {
    return this.#entries.delete(id);
  }

  has(id) {
    return this.#entries.has(id);
  }

  get size() {
    return this.#entries.size;
  }
}

const registry = new BoundedRegistry(100);
for (let id = 0; id < 10_000; id += 1) registry.add(id, () => id);
assert.equal(registry.size, 100);
assert.equal(registry.has(9_999), true);
assert.equal(registry.has(9_900), true);
assert.equal(registry.has(9_899), false);
assert.equal(registry.remove(9_999), true);
assert.equal(registry.size, 99);
assert.equal(registry.remove(9_999), false);
assert.throws(() => new BoundedRegistry(0), RangeError);
console.log("size stays bounded:", registry.size);
```

</details>

{{< quiz id="mem1" q="Why can garbage collection not free an object in an unbounded cache?" options="The cache still references it, so it is reachable|The cache is stored in new space|Garbage collection only runs at exit" answer="0" explain="GC frees only unreachable objects. An entry in a Map that is still referenced stays alive, which is a leak." >}}

**Further reading**

- [Node.js documentation: Understanding and tuning memory](https://nodejs.org/en/learn/diagnostics/memory/understanding-and-tuning-memory)
- [V8 blog: Trash talk, the Orinoco garbage collector](https://v8.dev/blog/trash-talk)
- [Node.js documentation: v8 module](https://nodejs.org/api/v8.html)
