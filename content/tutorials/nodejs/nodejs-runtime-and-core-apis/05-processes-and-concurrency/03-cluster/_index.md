---
title: "Cluster and Multi-Process Servers"
linkTitle: "Cluster and Multi-Process Servers"
description: "Use more than one CPU core by running several Node.js processes that share a port with the cluster module, and restart crashed workers with a supervisor."
weight: 3
---

{{< part "concept" "One process, many cores" >}}

A Node.js process runs your JavaScript on one thread, so a single HTTP server uses **one core** for your code, even on a machine with 32. Worker threads help with CPU-bound functions inside a request. To serve **more requests in parallel**, the common answer is **several identical processes**.

The **`cluster`** module does this inside one program:
- The **primary** process (`cluster.isPrimary`) calls `cluster.fork()` to start **workers**. Each worker is a **new Node.js process** that runs the same file.
- Workers that call `server.listen(port)` do **not** each open the port. The primary owns the listening socket and **hands connections to workers**, round-robin by default on Linux and macOS.
- The primary and each worker can exchange messages and see each other's `exit` events.
- Memory is **not shared**. Each worker has its own copy of caches, sessions in memory, counters and connection pools.

Where it fits in the real world:
- On a **single machine** with no orchestrator, `cluster` (or a process manager such as PM2 or systemd running several copies) uses all cores.
- In **containers and Kubernetes**, the usual approach is **one process per container** and many containers, and the platform does the load balancing and restarts. Then `cluster` adds little.

The primary process owns the port and hands connections to worker processes, and replaces any that crash.

```mermaid
flowchart TD
  C["Clients"] --> P["Primary: owns the listening socket"]
  P --> W1["Worker 1"]
  P --> W2["Worker 2"]
  P --> W3["Worker 3"]
  W2 -.->|"crash"| P
  P -.->|"fork replacement"| W2
```

{{< part "code" "Fork workers and replace a crashed one" >}}

```js {output=auto}
import cluster from "node:cluster";
import http from "node:http";
import { once } from "node:events";

if (cluster.isPrimary) {
  const WORKERS = 2;
  const alive = new Set();
  let respawns = 0;
  let stopping = false;

  const start = () => {
    const worker = cluster.fork();
    alive.add(worker.id);
    return worker;
  };

  // The supervisor: replace any worker that dies unexpectedly
  cluster.on("exit", (worker) => {
    alive.delete(worker.id);
    if (!stopping) {
      respawns += 1;
      start();
    }
  });

  const listening = [];
  for (let i = 0; i < WORKERS; i += 1) listening.push(once(start(), "listening"));
  const [[firstAddress]] = await Promise.all(listening);
  const port = firstAddress.port;

  const pids = new Set();
  for (let i = 0; i < 8; i += 1) {
    const response = await fetch(`http://127.0.0.1:${port}/`, { headers: { connection: "close" } });
    pids.add((await response.json()).pid);
  }
  console.log("8 requests were answered by", pids.size, "different worker processes");
  console.log("none of them is the primary:", !pids.has(process.pid));

  const victim = Object.values(cluster.workers)[0];
  const exited = once(cluster, "exit");
  process.kill(victim.process.pid, "SIGKILL");                       // simulate a crash
  await exited;
  const [replacement] = await once(cluster, "listening");
  console.log("worker killed; supervisor started a replacement:", respawns === 1, "| workers alive:", Object.keys(cluster.workers).length);

  stopping = true;
  for (const worker of Object.values(cluster.workers)) worker.kill();
  await Promise.all(Object.values(cluster.workers).map((worker) => once(worker, "exit")));
  console.log("all workers stopped:", Object.keys(cluster.workers).length === 0);
} else {
  const server = http.createServer((request, response) => {
    response.setHeader("content-type", "application/json");
    response.end(JSON.stringify({ pid: process.pid }));
  });
  server.listen(0);                                                   // every worker listens on the same shared port
}
```

```text {filename="Output"}
8 requests were answered by 2 different worker processes
none of them is the primary: true
worker killed; supervisor started a replacement: true | workers alive: 2
all workers stopped: true
```

Read the results:
- The requests were answered by **more than one worker process**, none of them the primary. The primary distributed the connections.
- When a worker was killed with `SIGKILL`, the primary saw the `exit` event and **forked a replacement**. That is a supervisor in six lines.
- The demo asks for `connection: close` on every request. Without it, one **keep-alive connection** would stay attached to one worker and all requests on it would go there.

{{< part "ops" "Running a cluster safely" >}}

- **Keep workers stateless.** Anything held in a worker's memory (sessions, rate-limit counters, caches) differs between workers. Move shared state to Redis, a database or another external store.
- **Replace crashed workers, but not in a tight loop.** A worker that crashes at startup will crash again. Add a delay or a retry limit before forking a replacement, or you create a fork bomb that burns CPU and fills the logs.
- **Pick the worker count deliberately.** Start with `os.availableParallelism()` for CPU-bound services and measure. For I/O-bound services, fewer workers can be enough. More workers than cores adds context switching and memory use without more throughput.
- **Handle signals in the primary**, and tell workers to finish current requests before exiting. The next lesson shows graceful shutdown.
- **Deploy with zero downtime** by restarting workers one at a time (a rolling restart): start the new worker, wait until it listens, then disconnect the old one with `worker.disconnect()`.
- **Do not rely on balance being perfect.** Round-robin balances **connections**, not work. A few long-lived connections, such as WebSockets, can leave workers unevenly loaded.
- **Know the alternatives.** A reverse proxy (nginx, a cloud load balancer) in front of several single-process servers, or an orchestrator that runs many containers, gives the same scaling plus health checks and independent deploys, and it works across machines.
- **Log the worker id or pid** in every log line. Without it, you cannot tell which process produced an error.

{{< part "impact" "What you can do now" >}}

- Explain how the cluster primary shares one port among worker processes.
- Start workers, observe that requests reach several of them, and restart a worker that crashes.
- Decide between `cluster`, a process manager and one process per container.

{{< callout type="exercise" title="Exercise: A rate-limited restart policy" >}}
A supervisor that restarts crashing workers forever can create a **crash loop**. Write `createRestartPolicy({ maxRestarts, windowMs, now = Date.now })` that returns an object with `shouldRestart()`, which records a crash and returns `{ restart: true, delayMs }` or `{ restart: false }`. Allow at most `maxRestarts` crashes inside a sliding window of `windowMs`, and make the delay grow with each recent crash: `100 * 2 ** (recentCrashes - 1)` milliseconds, capped at 2000. Test it with a fake clock, so the test needs no real waiting.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function createRestartPolicy({ maxRestarts, windowMs, now = Date.now }) {
  let crashes = [];
  return {
    shouldRestart() {
      const current = now();
      crashes = crashes.filter((time) => current - time < windowMs);
      crashes.push(current);
      if (crashes.length > maxRestarts) return { restart: false };
      return { restart: true, delayMs: Math.min(100 * 2 ** (crashes.length - 1), 2000) };
    },
  };
}

let clock = 0;
const policy = createRestartPolicy({ maxRestarts: 3, windowMs: 1000, now: () => clock });
assert.deepEqual(policy.shouldRestart(), { restart: true, delayMs: 100 });
clock += 10;
assert.deepEqual(policy.shouldRestart(), { restart: true, delayMs: 200 });
clock += 10;
assert.deepEqual(policy.shouldRestart(), { restart: true, delayMs: 400 });
clock += 10;
assert.deepEqual(policy.shouldRestart(), { restart: false });

clock += 2000;                                                       // old crashes leave the window
assert.deepEqual(policy.shouldRestart(), { restart: true, delayMs: 100 });

const generous = createRestartPolicy({ maxRestarts: 100, windowMs: 100_000, now: () => clock });
let last;
for (let i = 0; i < 10; i += 1) last = generous.shouldRestart();
assert.equal(last.delayMs, 2000);
console.log("the restart policy backs off, gives up on crash loops and forgets old crashes");
```

</details>

{{< quiz id="cl1" q="What does the cluster primary do when a worker listens on a port?" options="It owns the socket and passes connections to workers|It copies the worker memory to all other workers|It runs the request handler itself" answer="0" explain="The primary opens the listening socket and distributes incoming connections to workers, which have separate memory." >}}

**Further reading**

- [Node.js documentation: Cluster](https://nodejs.org/api/cluster.html)
- [Node.js documentation: os.availableParallelism](https://nodejs.org/api/os.html#osavailableparallelism)
- [The Twelve-Factor App: Concurrency](https://12factor.net/concurrency)
