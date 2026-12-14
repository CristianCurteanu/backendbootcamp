---
title: "Signals and Graceful Shutdown"
linkTitle: "Signals and Graceful Shutdown"
description: "Handle SIGTERM and SIGINT so a server stops accepting connections, finishes in-flight requests, closes resources, and exits within a deadline."
weight: 4
---

{{< part "concept" "Stopping without dropping work" >}}

Programs are stopped all the time: a deploy replaces them, an autoscaler removes them, an operator presses Ctrl+C. The operating system asks a process to stop with a **signal**:
- **`SIGINT`**: sent by Ctrl+C in a terminal.
- **`SIGTERM`**: the polite request to terminate, sent by `kill <pid>`, `systemd`, Docker (`docker stop`) and Kubernetes.
- **`SIGKILL`**: cannot be caught or ignored. The process dies immediately. Orchestrators send it after a **grace period** if you did not exit after `SIGTERM`.

If your program does not handle `SIGTERM`, Node.js exits at once. Requests that were in progress get a **connection reset**, a file that was half written stays half written, and a message taken from a queue is lost. A **graceful shutdown** avoids this:
1. On the signal, **stop accepting new work** (close the listening socket, so a load balancer sends traffic elsewhere).
2. **Let in-flight work finish**, within a deadline.
3. **Close resources**: database pools, file handles, queue consumers, flush logs.
4. **Exit** with code `0`, or force an exit if the deadline passes.

Handle each signal **once**. A second Ctrl+C is the operator saying "now", and it should force the exit.

On SIGTERM the server stops accepting connections, finishes in-flight requests, closes resources, and exits.

```mermaid
sequenceDiagram
  participant O as Orchestrator
  participant N as Node.js server
  O->>N: SIGTERM
  N->>N: server.close(): stop accepting
  N->>N: finish in-flight requests
  N->>N: close database and flush logs
  N-->>O: exit code 0
  Note over O,N: SIGKILL follows if the grace period ends first
```

{{< part "code" "Shut a server down gracefully" >}}

### The server program

A server that counts in-flight requests and shuts down in an orderly way on SIGTERM or SIGINT.

```js {output=auto}
import { spawn } from "node:child_process";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { once } from "node:events";

// The server program that we will stop with SIGTERM. It is written to a file and started as a child process.
const serverSource = `
import http from "node:http";

let inFlight = 0;
let stopping = false;
const server = http.createServer(async (request, response) => {
  inFlight += 1;
  if (request.url === "/slow") await new Promise((resolve) => setTimeout(resolve, 300));
  if (stopping) response.setHeader("connection", "close");     // tell the client not to reuse this connection
  response.end("finished " + request.url);
  inFlight -= 1;
});

function shutdown(signal, graceMs = 2000) {
  stopping = true;
  console.log("received " + signal + ", closing; in flight: " + inFlight);
  const force = setTimeout(() => {
    console.log("grace period over, forcing exit");
    process.exit(1);
  }, graceMs);
  force.unref();                                               // the timer alone must not keep the process alive
  server.close((error) => {                                    // called when all connections have ended
    console.log("server closed" + (error ? " with an error" : ""));
    process.exit(0);
  });
  server.closeIdleConnections();                               // drop idle keep-alive connections right away
}

for (const signal of ["SIGTERM", "SIGINT"]) process.once(signal, () => shutdown(signal));
server.listen(0, "127.0.0.1", () => console.log("listening " + server.address().port));
`;

```

### Start it and send a request

The demo writes the program to a file, starts it, and starts a slow request.

```js {cont=true}
const directory = await mkdtemp(join(tmpdir(), "shutdown-"));
const file = join(directory, "server.mjs");
await writeFile(file, serverSource);

const child = spawn(process.execPath, [file], { stdio: ["ignore", "pipe", "inherit"] });
child.stdout.setEncoding("utf8");
const lines = [];
let buffered = "";
let announce;
const ready = new Promise((resolve) => { announce = resolve; });
child.stdout.on("data", (chunk) => {
  buffered += chunk;
  let newline;
  while ((newline = buffered.indexOf("\n")) !== -1) {
    const line = buffered.slice(0, newline);
    buffered = buffered.slice(newline + 1);
    lines.push(line);
    if (line.startsWith("listening")) announce(Number(line.split(" ")[1]));
  }
});

```

### Send SIGTERM and watch it finish

The signal arrives while the request runs, and the server completes it before exiting.

```js {cont=true}
const port = await ready;
const slow = fetch(`http://127.0.0.1:${port}/slow`);              // a request that is still running when the signal arrives
await new Promise((resolve) => setTimeout(resolve, 100));
child.kill("SIGTERM");

const response = await slow;
console.log("in-flight request completed:", response.status, await response.text());
const [code, signal] = await once(child, "close");
console.log("server exit code:", code, "| killed by signal:", signal);
console.log("server log:", lines.map((line) => line.replace(/\d{2,}$/, "<port>")));

try {
  await fetch(`http://127.0.0.1:${port}/`);
} catch (error) {
  console.log("new connections are refused:", error.cause?.code);
}
await rm(directory, { recursive: true });
```

```text {filename="Output"}
in-flight request completed: 200 finished /slow
server exit code: 0 | killed by signal: null
server log: [
  'listening <port>',
  'received SIGTERM, closing; in flight: 1',
  'server closed'
]
new connections are refused: ECONNREFUSED
```

Read the results:
- The request that was **running when `SIGTERM` arrived** finished with status 200. The server then reported `server closed` and exited with code `0`.
- The log shows the order: signal received with one request in flight, listening socket closed, process exit.
- Afterwards the port refuses connections, so a load balancer would send new traffic to another instance.
- `child.kill("SIGTERM")` sends a signal to the child. The child code installs a handler with `process.once`, so the default "exit immediately" behavior is replaced.
- Responses sent after the signal carry `Connection: close`, so the client does not keep the connection open, and `server.close()` can finish. Idle keep-alive connections are dropped with `closeIdleConnections()`.
- The `force` timer is **unref'd**. It acts as a deadline, and it does not keep the process alive when everything else has finished.

{{< part "ops" "Shutdown in production" >}}

- **Know your platform's grace period.** Kubernetes sends `SIGTERM`, waits `terminationGracePeriodSeconds` (30 s by default), then sends `SIGKILL`. Docker waits 10 s by default. Your internal deadline must be **shorter** than the platform's.
- **Fail the readiness check first.** Load balancers keep sending traffic for a moment after the pod is marked terminating. Report "not ready" on your health endpoint when shutdown starts, and consider a short delay before closing the listener.
- **Keep-alive connections prevent `server.close()` from finishing** if they are idle or slow. `closeIdleConnections()` drops the idle ones. After your deadline, `closeAllConnections()` drops the rest.
- **Close in reverse order of creation.** Stop the server, then the queue consumers, then the database pool, then flush logs and metrics. Closing the database first breaks the requests that are still running.
- **Make shutdown idempotent.** Register handlers with `process.once`, or guard with a flag. Signals can arrive twice, and `server.close()` called twice reports an error.
- **Do not call `process.exit()` in the middle of work.** It stops the process immediately and skips pending writes. Prefer to let the event loop drain, and use `process.exit()` only in the deadline timer. Setting `process.exitCode` lets the process end naturally.
- **Signals are different on Windows.** `SIGTERM` is not delivered the same way, and `SIGINT` works from the console. Test shutdown on the platform you deploy to.
- **PID 1 in containers.** A Node.js process running as PID 1 does not get the default signal behavior of other processes, and a shell wrapper (`CMD npm start`) may not forward signals at all. Start Node.js directly (`CMD ["node", "server.js"]`) or use an init process such as `tini`.
- **Test your shutdown.** It is code that runs rarely and fails silently. A test like the demo above, which sends the signal to a real child process, is cheap and catches the common mistakes.

{{< part "impact" "What you can do now" >}}

- Handle `SIGTERM` and `SIGINT` so a server drains in-flight requests, closes resources and exits with a clean code.
- Set a deadline shorter than the platform's grace period, and force the exit when it passes.
- Test a shutdown path by sending a signal to a real child process.

{{< callout type="exercise" title="Exercise: A reusable shutdown manager" >}}
Write `createShutdown({ graceMs, exit })` that returns `{ register(name, closeFn), run(reason) }`. `run` must call every registered close function **in reverse order of registration**, wait for each, **continue when one throws** (recording the error), and call `exit(0)` when all succeeded, or `exit(1)` when any failed or the **grace period expired**. Calling `run` twice must close everything only once. Inject `exit` so the test does not stop the test process.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function createShutdown({ graceMs = 5000, exit = process.exit } = {}) {
  const steps = [];
  let running = null;
  return {
    register(name, closeFn) {
      steps.push({ name, closeFn });
    },
    run(reason) {
      if (running) return running;
      running = (async () => {
        const failures = [];
        const work = (async () => {
          for (const { name, closeFn } of [...steps].reverse()) {
            try {
              await closeFn(reason);
            } catch (error) {
              failures.push(`${name}: ${error.message}`);
            }
          }
        })();
        let timer;
        const deadline = new Promise((resolve) => {
          timer = setTimeout(() => resolve("timeout"), graceMs);
        });
        const result = await Promise.race([work.then(() => "done"), deadline]);
        clearTimeout(timer);
        if (result === "timeout") failures.push("grace period expired");
        exit(failures.length === 0 ? 0 : 1);
        return failures;
      })();
      return running;
    },
  };
}

const order = [];
const exits = [];
const shutdown = createShutdown({ graceMs: 200, exit: (code) => exits.push(code) });
shutdown.register("database", async () => { order.push("database"); });
shutdown.register("server", async () => { order.push("server"); });
shutdown.register("flaky", async () => { order.push("flaky"); throw new Error("cannot close"); });
const first = shutdown.run("SIGTERM");
const second = shutdown.run("SIGTERM");
assert.equal(first, second);
const failures = await first;
assert.deepEqual(order, ["flaky", "server", "database"]);
assert.deepEqual(failures, ["flaky: cannot close"]);
assert.deepEqual(exits, [1]);

const exits2 = [];
const clean = createShutdown({ graceMs: 200, exit: (code) => exits2.push(code) });
clean.register("a", async () => {});
await clean.run("SIGINT");
assert.deepEqual(exits2, [0]);

const exits3 = [];
const stuck = createShutdown({ graceMs: 50, exit: (code) => exits3.push(code) });
stuck.register("never finishes", () => new Promise(() => {}));
const stuckFailures = await stuck.run("SIGTERM");
assert.deepEqual(stuckFailures, ["grace period expired"]);
assert.deepEqual(exits3, [1]);
console.log("shutdown runs steps in reverse, survives failures, and enforces a deadline");
```

</details>

{{< quiz id="sig1" q="Why must your internal shutdown deadline be shorter than the orchestrator grace period?" options="After the grace period the platform sends SIGKILL, which cannot be handled|SIGTERM stops working after that time|Servers cannot close connections faster" answer="0" explain="SIGKILL ends the process without running any code. Finishing cleanup before it arrives lets you exit with a proper status and without losing work." >}}

**Further reading**

- [Node.js documentation: Process signal events](https://nodejs.org/api/process.html#signal-events)
- [Node.js documentation: server.close and closeIdleConnections](https://nodejs.org/api/http.html#serverclosecallback)
- [Kubernetes documentation: Pod termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination)
