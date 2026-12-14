---
title: "The process Object and Globals"
linkTitle: "The process Object and Globals"
description: "Use the process object for arguments, environment, time, memory, signals and exit handling, and know the global APIs that Node.js provides to every module."
weight: 4
---

{{< part "concept" "Why one object describes your program" >}}

Every Node.js program runs in an operating-system **process**, and the global **`process`** object is the program's view of it: who started it, with which arguments and environment, how long it has run, how much memory it uses, and how to tell it to stop. It is also an **`EventEmitter`**, so you can listen for events such as `exit`, `beforeExit`, `uncaughtException`, `unhandledRejection` and `warning`.

Node.js also provides **global** names without any import. Besides the language builtins (`Array`, `Promise`), the useful ones are:
- timers: `setTimeout`, `setInterval`, `setImmediate`, `queueMicrotask`,
- web-compatible APIs: `fetch`, `URL`, `URLSearchParams`, `AbortController`, `TextEncoder`, `TextDecoder`, `structuredClone`, `performance`, `EventTarget`, `Blob`, `crypto` (Web Crypto),
- Node.js specific: `process`, `Buffer`, `console`, `globalThis` (the same as `global`).

Two habits follow. **Import what you use from `node:` modules** (so dependencies are explicit), and **use globals deliberately** rather than adding your own, since a global is visible to every file and package in the process.

{{< part "code" "Inspect the process, listen for lifecycle events" >}}

```js {output=auto}
console.log("argv has node and the script:", process.argv.length >= 2, "| execPath is node:", process.execPath === process.argv[0]);
console.log("platform / arch are strings:", typeof process.platform, typeof process.arch);
console.log("pid is a number:", Number.isInteger(process.pid), "| cwd is a string:", typeof process.cwd());
console.log("uptime in seconds is small:", process.uptime() < 5);

const memory = process.memoryUsage();
console.log("memory fields:", Object.keys(memory).join(", "));
console.log("rss is larger than heapUsed:", memory.rss > memory.heapUsed);

const t0 = process.hrtime.bigint();
for (let i = 0; i < 1e5; i += 1);
console.log("hrtime.bigint measures nanoseconds:", typeof (process.hrtime.bigint() - t0));

const cpu = process.cpuUsage();
console.log("cpuUsage has user and system microseconds:", "user" in cpu && "system" in cpu);
console.log("resource usage keys include maxRSS:", "maxRSS" in process.resourceUsage());

console.log("env values are strings:", typeof process.env.PATH, "| missing variable is undefined:", process.env.THIS_IS_NOT_SET);
console.log("features:", { fetch: typeof fetch, URL: typeof URL, structuredClone: typeof structuredClone, AbortController: typeof AbortController, TextEncoder: typeof TextEncoder, performance: typeof performance.now, Buffer: typeof Buffer });
console.log("global is globalThis:", global === globalThis);
console.log("versions & release:", process.release.name, Object.keys(process.versions).includes("v8"));

const events = [];
process.on("beforeExit", (code) => { if (events.length === 0) { events.push("beforeExit"); setTimeout(() => {}, 1); } });
process.on("exit", (code) => console.log("exit event, code", code, "| async work is no longer possible here, events:", events));
process.on("warning", (warning) => console.log("warning event:", warning.name));
process.emitWarning("something to look at", "CustomWarning");
```

```text {filename="Output"}
argv has node and the script: true | execPath is node: true
platform / arch are strings: string string
pid is a number: true | cwd is a string: string
uptime in seconds is small: true
memory fields: rss, heapTotal, heapUsed, external, arrayBuffers
rss is larger than heapUsed: true
hrtime.bigint measures nanoseconds: bigint
cpuUsage has user and system microseconds: true
resource usage keys include maxRSS: true
env values are strings: string | missing variable is undefined: undefined
features: {
  fetch: 'function',
  URL: 'function',
  structuredClone: 'function',
  AbortController: 'function',
  TextEncoder: 'function',
  performance: 'function',
  Buffer: 'function'
}
global is globalThis: true
versions & release: node true
warning event: CustomWarning
exit event, code 0 | async work is no longer possible here, events: [ 'beforeExit' ]
```

The next block shows how a **process stops**. It runs a child process for each way to end, and prints the exit code and signal that the parent sees.

```js {output=auto}
import { spawnSync } from "node:child_process";

const run = (code) => {
  const r = spawnSync(process.execPath, ["--input-type=module", "--eval", code], { encoding: "utf8" });
  return `exit code ${r.status}, signal ${r.signal}${/^\w*Error: /m.test(r.stderr) ? ", " + r.stderr.split("\n").find((l) => /^\w*Error: /.test(l)) : ""}`;
};
console.log("falls off the end:        ", run("console.log('hi')"));
console.log("process.exitCode = 3:     ", run("process.exitCode = 3"));
console.log("process.exit(4):          ", run("process.exit(4)"));
console.log("uncaught exception:       ", run("throw new Error('boom')"));
console.log("unhandled rejection:      ", run("Promise.reject(new Error('lost'))"));
console.log("killed by a signal:       ", run("process.kill(process.pid, 'SIGTERM'); setTimeout(() => {}, 1000)"));
console.log("handled uncaught + code 9:", run("process.on('uncaughtException', () => { process.exitCode = 9; }); throw new Error('x')"));
```

```text {filename="Output"}
falls off the end:         exit code 0, signal null
process.exitCode = 3:      exit code 3, signal null
process.exit(4):           exit code 4, signal null
uncaught exception:        exit code 1, signal null, Error: boom
unhandled rejection:       exit code 1, signal null, Error: lost
killed by a signal:        exit code null, signal SIGTERM
handled uncaught + code 9: exit code 9, signal null
```

Read the results:
- Each way to end has a distinct exit code. An uncaught exception and an unhandled rejection both end with code `1`. A signal gives no exit code, but a **signal name**.
- `beforeExit` fires when the loop is empty and may start new work, while `exit` is final and **synchronous only**.

{{< part "ops" "Using process safely" >}}

- **Treat `uncaughtException` as a last resort.** After an uncaught exception the program state is unknown. Log the error, flush the logs, and **exit** (let the supervisor restart you). Do not "carry on".
- **Handle `unhandledRejection` the same way.** Since Node.js 15 it ends the process by default. Keep that default, and log with context.
- **Exit codes are your contract with the supervisor.** `0` means success, non-zero means failure. Use `process.exitCode`, and avoid `process.exit()` while output may still be pending.
- **Listen for `SIGTERM` and `SIGINT`** to shut down gracefully (a later lesson). Containers and process managers send `SIGTERM`, then `SIGKILL` after a grace period. `SIGKILL` and `SIGSTOP` cannot be handled.
- **Do not store secrets in `process.argv`.** Arguments are readable by other users (`ps`), and appear in logs. Use environment variables or mounted files. Never print `process.env`.
- **Environment variables are strings.** Validate and convert at start-up. Setting `process.env.X = undefined` stores the **string** `"undefined"`. Use `delete process.env.X`.
- **`process.cwd()` can change** (`process.chdir`) and depends on how the program is started. Build file paths from `import.meta.dirname`, not from relative paths.
- **Memory numbers:** `rss` is the memory held by the process, `heapUsed` the live JavaScript objects, `external` and `arrayBuffers` the memory of Buffers. Chart these over time to find leaks.
- **Use `performance.now()` and `process.hrtime.bigint()` for durations,** not `Date.now()`, which can jump when the system clock is adjusted.
- **Do not add application data to `global`.** It creates hidden coupling and conflicts. Export from a module instead.
- **Prefer the standard APIs.** `fetch`, `URL` and `AbortController` behave like their browser counterparts, which makes code easier to share and to learn.

| Symptom | Likely cause | First action |
|---|---|---|
| Container restarts in a loop with exit code 1 | Uncaught exception or rejection at start-up | Read the first error in the log, validate configuration early |
| Exit code 137 | `SIGKILL`, often the out-of-memory killer | Check memory limits and growth |
| Output is missing when the process ends | `process.exit()` before flush | Use `process.exitCode`, wait for streams |
| Env flag always true | The string `"false"` is truthy | Compare with `=== "true"` |

{{< part "impact" "What you can do now" >}}

- Read arguments, environment, time, CPU and memory from `process`.
- Explain exit codes, signals, `beforeExit` and `exit`, and handle uncaught errors the safe way.
- Choose between globals and imports, and avoid polluting the global scope.

{{< callout type="exercise" title="Exercise: A shutdown logger" >}}
Write `watchLifecycle(code)` that returns the **text** of what a child Node.js process prints, where the child runs `code` (an ES module source string) with a small preamble that registers `process.on("exit", (c) => console.log("exit", c))` and `process.on("beforeExit", ...)` which prints `beforeExit` once. Use it to check three claims: a normal script prints `beforeExit` and then `exit 0`; a script that calls `process.exit(5)` prints only `exit 5`; and a script with `process.exitCode = 2` prints `beforeExit` and `exit 2`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";

function watchLifecycle(code) {
  const preamble = `
let sawBeforeExit = false;
process.on("beforeExit", () => { if (!sawBeforeExit) { sawBeforeExit = true; console.log("beforeExit"); } });
process.on("exit", (c) => console.log("exit", c));
`;
  const result = spawnSync(process.execPath, ["--input-type=module", "--eval", preamble + code], { encoding: "utf8" });
  return result.stdout.trim().split("\n");
}

assert.deepEqual(watchLifecycle("// nothing to do"), ["beforeExit", "exit 0"]);
assert.deepEqual(watchLifecycle("process.exit(5)"), ["exit 5"]);
assert.deepEqual(watchLifecycle("process.exitCode = 2"), ["beforeExit", "exit 2"]);
console.log("exit and beforeExit behave as documented");
```

</details>

{{< quiz id="proc1" q="What is the safe response to an uncaughtException?" options="Log it, flush the logs, and exit so a supervisor restarts the process|Ignore it and continue|Retry the same code in a loop" answer="0" explain="After an uncaught exception the program state is unknown, so the safest action is to exit and restart cleanly." >}}

**Further reading**

- [Node.js documentation: process](https://nodejs.org/api/process.html)
- [Node.js documentation: Globals](https://nodejs.org/api/globals.html)
- [Node.js documentation: perf_hooks](https://nodejs.org/api/perf_hooks.html)
