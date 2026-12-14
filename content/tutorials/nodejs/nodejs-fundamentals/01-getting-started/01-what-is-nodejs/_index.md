---
title: "What Is Node.js"
linkTitle: "What Is Node.js"
description: "Learn what Node.js is made of, why one thread can serve many connections, and when the runtime is a good fit or a poor one for a backend service."
weight: 1
---

{{< part "concept" "Why Node.js exists" >}}

**Node.js** is a program that runs JavaScript outside the browser. It is not a language and not a framework. It is a **runtime**: a program that provides everything JavaScript needs to do useful work on a server, such as reading files and accepting network connections.

A Node.js process is built from three parts:
- **V8**, the JavaScript engine from Chrome. It compiles your code to machine code and runs it.
- **libuv**, a C library that talks to the operating system. It provides the **event loop** and does file, network and timer work without blocking your code.
- **Built-in modules**, written in JavaScript and C++, such as `node:fs`, `node:http` and `node:crypto`. They connect your code to V8 and libuv.

Node.js made one design choice that shapes everything: **your JavaScript runs on one thread**. A server written this way does not start a thread per connection. When your code asks for a file or a network answer, Node.js hands the work to the operating system, continues with other work, and runs your **callback** when the answer is ready. This is **non-blocking I/O**.

The result is a runtime that handles thousands of idle or slow connections with little memory, and that is a good fit for services that mostly wait: HTTP APIs, proxies, chat servers, tools that call other services. It is a poor fit for work that keeps the CPU busy for a long time, such as image processing or heavy calculation, because that work blocks the single thread, and every other request waits.

Node.js combines the V8 engine for JavaScript with libuv for input and output, behind built-in modules.

```mermaid
flowchart TD
  A["Your JavaScript"] --> B["Node.js built-in modules: fs, http, crypto"] --> C["V8: runs JavaScript"]
  B --> D["libuv: event loop, thread pool, sockets and files"] --> E["Operating system"]
```

{{< part "code" "What the runtime tells you about itself" >}}

The first block asks the runtime what it is made of. The second shows non-blocking I/O at work. The third shows the price: a busy loop delays a timer.

```js {output=auto}
console.log("runtime:", process.release.name);
console.log("has V8:", "v8" in process.versions, "| has libuv:", "uv" in process.versions);
console.log("version is recent:", Number(process.versions.node.split(".")[0]) >= 20);
console.log("global object is the same everywhere:", globalThis === global);
```

```text {filename="Output"}
runtime: node
has V8: true | has libuv: true
version is recent: true
global object is the same everywhere: true
```

Now the order of events. The timer and the file read are both started at once, and neither blocks the code that follows:

```js {output=auto}
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

console.log("1 start");
setTimeout(() => console.log("3 timer fired"), 0);
readFile(fileURLToPath(import.meta.url), "utf8").then((text) => console.log("4 file read,", text.length > 0 ? "has content" : "empty"));
console.log("2 end of the main code");
```

```text {filename="Output"}
1 start
2 end of the main code
3 timer fired
4 file read, has content
```

Last, the cost of blocking. A timer asks to run after 10 ms, but a loop keeps the thread busy for 60 ms, so the timer is late:

```js {output=auto}
const asked = Date.now();
setTimeout(() => {
  const lateBy = Date.now() - asked - 10;
  console.log("timer was late by at least 40 ms:", lateBy >= 40);
}, 10);

const until = Date.now() + 60;
while (Date.now() < until) { /* busy: nothing else can run on this thread */ }
console.log("busy loop finished");
```

```text {filename="Output"}
busy loop finished
timer was late by at least 40 ms: true
```

Read the results:
- The runtime is made of the parts named above, and `process.versions` lists them.
- Code after `setTimeout` and `readFile` runs **first**. The callbacks run later, when the main code has finished and the results are ready.
- While the loop runs, the timer cannot fire. The same would happen to every incoming request.

{{< part "ops" "What this means in production" >}}

- **Never block the thread.** Avoid long loops, synchronous file calls (`readFileSync`) and heavy parsing in request handlers. Use the asynchronous versions, or move CPU-heavy work to a worker thread (a later lesson).
- **One process uses one CPU core for JavaScript.** To use a machine with many cores, you run several processes (with `cluster`, a process manager or containers) or use worker threads.
- **A blocked event loop looks like a slow server.** Requests time out, health checks fail, and CPU shows 100% on one core. Measure event loop delay (`perf_hooks`) before you guess.
- **Choose long-term support (LTS) versions** for production. Even-numbered releases become LTS, and the current LTS line gets security fixes. Check `node --version` in your containers and in CI.
- **Node.js is not the whole answer.** Use it where its model fits. A service that is mostly CPU work may be better in another language, or in worker processes behind a queue.
- **Know what you ship.** Every npm package you add is code that runs with your service's permissions. Keep dependencies few and reviewed.

| Symptom | Likely cause | First action |
|---|---|---|
| All requests slow while one runs | A synchronous or CPU-heavy task on the main thread | Find it with a profiler; make it asynchronous or move it to a worker |
| Server uses one core of eight | Single process | Run several processes or workers |
| A feature works locally but not in production | Different Node.js version | Pin the version (`.nvmrc`, `engines`, container image) |

{{< part "impact" "What you can do now" >}}

- Name the parts of a Node.js process: V8, libuv and the built-in modules.
- Explain why one thread can serve many connections, and when it cannot.
- Predict the order of output of simple non-blocking code, and recognise code that blocks.

{{< callout type="exercise" title="Exercise: Describe the runtime" >}}
Write `describeRuntime(proc)` that takes an object shaped like `process` (it has `versions.node`, `versions.v8`, `platform` and `arch`) and returns a string such as `Node 22 (V8 12) on linux/x64`. Use only the **major** version numbers. Then call it with your own fake object and with the real `process`, and check that the real result starts with `Node `.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function describeRuntime(proc) {
  const major = (version) => version.split(".")[0];
  return `Node ${major(proc.versions.node)} (V8 ${major(proc.versions.v8)}) on ${proc.platform}/${proc.arch}`;
}

const fake = { versions: { node: "22.11.0", v8: "12.4.254.21-node.21" }, platform: "linux", arch: "x64" };
assert.equal(describeRuntime(fake), "Node 22 (V8 12) on linux/x64");
assert.ok(describeRuntime(process).startsWith("Node "));
console.log(describeRuntime(fake));
```

</details>

{{< quiz id="node1" q="Why can one Node.js thread serve many connections?" options="I/O waits are handed to the operating system and callbacks run later|Node.js starts a thread for every connection|JavaScript runs faster than other languages" answer="0" explain="Non-blocking I/O lets the single thread continue while the operating system waits for files and sockets." >}}

**Further reading**

- [Node.js documentation: About Node.js](https://nodejs.org/en/about)
- [Node.js documentation: Don't block the event loop](https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop)
- [Node.js documentation: process](https://nodejs.org/api/process.html)
