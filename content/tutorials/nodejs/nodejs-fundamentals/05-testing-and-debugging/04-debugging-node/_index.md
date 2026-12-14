---
title: "Debugging Node.js Programs"
linkTitle: "Debugging Node.js Programs"
description: "Find bugs with stack traces, console methods, util.inspect, the debug log, the inspector and diagnostic reports, and follow a method instead of guessing."
weight: 4
---

{{< part "concept" "Why debugging is a method" >}}

A bug is a difference between what you expect and what happens. Debugging is the work of finding the first place where reality departs from your expectation. Guessing and changing code at random wastes hours. A method does not:
1. **Reproduce** the problem reliably, with the smallest input.
2. **Observe**: read the error and its stack trace, and look at the actual values.
3. **Form one hypothesis** about the cause, and **test it** with one change or one measurement.
4. **Fix** the cause, and add a **test** that fails without the fix.

Node.js gives you tools for the observation step, from simple to powerful:
- the **stack trace** of an error: the list of calls that led to it, newest first,
- **console** methods and `util.inspect` for looking at values,
- **`NODE_DEBUG`** and `util.debuglog` for the internal logs of Node.js itself and for your own,
- the **inspector**: `node --inspect` opens a debugger that Chrome DevTools and editors such as VS Code can connect to, with breakpoints and stepping,
- **diagnostic reports** and **profiles** for crashes, memory and slow code.

{{< part "code" "Read a stack trace and inspect values" >}}

```js {output=auto}
import { inspect } from "node:util";
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

function parse(text) { return JSON.parse(text); }
function load(text) { return parse(text).items.map((item) => item.id); }

try {
  load('{"items": null}');
} catch (error) {
  console.log("error:", error.name, "-", error.message);
  const frames = error.stack.split("\n").slice(1, 3).map((line) => line.trim().replace(/\(.*[\\/]/, "(").replace(/ file:.*[\\/]/, " "));
  console.log("first frames, newest first:", frames);
}

const nested = { user: { profile: { address: { city: "Paris", geo: { lat: 48.85, lng: 2.35 } } } }, tags: new Set(["a", "b"]), when: new Date(0), fn() {} };
console.log("default depth:", inspect(nested, { breakLength: Infinity }));
console.log("deeper, compact:", inspect(nested, { depth: 4, compact: true, breakLength: Infinity }));
console.log("a long array is cut:", inspect(Array.from({ length: 150 }, (_, i) => i), { maxArrayLength: 3 }));

const secret = { user: "ada", token: "abc123" };
Object.defineProperty(secret, "token", { enumerable: false });
console.log("hidden fields stay hidden:", inspect(secret), "| shown on demand:", inspect(secret, { showHidden: true }));

console.table([{ id: 1, status: "ok" }, { id: 2, status: "failed" }]);
console.group("grouped output");
console.log("indented one level");
console.groupEnd();
console.assert(1 + 1 === 3, "console.assert prints only when the check fails");

const dir = mkdtempSync(join(tmpdir(), "dbg-"));
writeFileSync(join(dir, "app.mjs"), `
import { debuglog } from "node:util";
const log = debuglog("myapp");
log("connecting to %s", "the database");
console.log("app finished");
`);
const quiet = spawnSync(process.execPath, [join(dir, "app.mjs")], { encoding: "utf8", env: { PATH: process.env.PATH } });
const loud = spawnSync(process.execPath, [join(dir, "app.mjs")], { encoding: "utf8", env: { PATH: process.env.PATH, NODE_DEBUG: "myapp" } });
console.log("without NODE_DEBUG stderr:", JSON.stringify(quiet.stderr));
console.log("with NODE_DEBUG=myapp stderr:", JSON.stringify(loud.stderr.replace(/MYAPP \d+/, "MYAPP <pid>")));

const report = process.report.getReport();
console.log("diagnostic report keys:", ["header", "javascriptStack", "nativeStack", "javascriptHeap", "libuv", "workers"].filter((key) => key in report).join(", "));
```

```text {filename="Output"}
error: TypeError - Cannot read properties of null (reading 'map')
first frames, newest first: [ 'at load (lesson.mjs:8:47)', 'at lesson.mjs:11:3' ]
default depth: { user: { profile: { address: [Object] } }, tags: Set(2) { 'a', 'b' }, when: 1970-01-01T00:00:00.000Z, fn: [Function: fn] }
deeper, compact: { user: { profile: { address: { city: 'Paris', geo: { lat: 48.85, lng: 2.35 } } } }, tags: Set(2) { 'a', 'b' }, when: 1970-01-01T00:00:00.000Z, fn: [Function: fn] }
a long array is cut: [ 0, 1, 2, ... 147 more items ]
hidden fields stay hidden: { user: 'ada' } | shown on demand: { user: 'ada', [token]: 'abc123' }
┌─────────┬────┬──────────┐
│ (index) │ id │ status   │
├─────────┼────┼──────────┤
│ 0       │ 1  │ 'ok'     │
│ 1       │ 2  │ 'failed' │
└─────────┴────┴──────────┘
grouped output
  indented one level
without NODE_DEBUG stderr: ""
with NODE_DEBUG=myapp stderr: "MYAPP <pid>: connecting to the database\n"
diagnostic report keys: header, javascriptStack, nativeStack, javascriptHeap, libuv, workers
```

Read the results:
- The stack trace lists the **innermost call first**. The first frame, `load`, is the function where `.items.map` failed, and the second frame is the code that called it. `parse` is not in the trace, because it had already returned (with `{ items: null }`) before the failure. The message tells **what** went wrong, and the stack tells **where** it surfaced and **how the program got there**. The root cause can be earlier than the first frame, so ask where the `null` came from.
- `inspect` cut nested objects at depth 2 by default. Raising `depth` shows more, and `maxArrayLength` shortens big arrays.
- The debug log is silent until you set `NODE_DEBUG=myapp`. It lets you leave diagnostic messages in production code at no cost.
- The diagnostic report is a snapshot of the process: JavaScript and native stacks, heap statistics and libuv handles.

{{< part "ops" "Debugging real services" >}}

- **Read the whole error first.** The message, the code (`ENOENT`, `ECONNREFUSED`), the `cause` chain and the first frames in **your** code (not in `node_modules`) explain most failures.
- **Use the inspector for logic you cannot see.** Start `node --inspect app.js` (or `--inspect-brk` to stop at the first line), open `chrome://inspect` or attach your editor, set a breakpoint and step. The `debugger;` statement stops there when an inspector is attached, and does nothing otherwise.
- **Never expose the inspector port.** `--inspect` allows **remote code execution** for anyone who can reach it. It listens on `127.0.0.1` by default. Never bind it to a public address (`--inspect=0.0.0.0`), and tunnel with SSH when you must debug a remote machine.
- **Do not leave `console.log` debugging in production.** Use a structured logger with levels, and remove temporary prints. Never log secrets, tokens or personal data.
- **Turn on source maps** for compiled code: `node --enable-source-maps app.js`, so that stack traces show TypeScript lines.
- **Find slow code with a profile.** `node --cpu-prof app.js` writes a `.cpuprofile` that DevTools opens as a flame chart. For memory growth, take heap snapshots (`--heapsnapshot-signal=SIGUSR2`), and compare two of them.
- **Enable crash evidence.** `node --report-on-fatalerror --report-uncaught-exception` writes a diagnostic report when the process dies, so you have data after a 3 a.m. crash.
- **Increase the stack trace length** with `Error.stackTraceLimit = 50` (or `--stack-trace-limit=50`) when the interesting frames are far away.
- **Bisect.** With a bug that appeared "sometime last week", use `git bisect` and a failing test to find the commit.
- **Write the test first when you can.** A failing test is the best reproduction, and it keeps the bug from returning.

```bash {norun=true}
node --inspect-brk app.js                 # stop on the first line and wait for a debugger
node --inspect=127.0.0.1:9229 app.js      # explicit local address (the default)
node --cpu-prof --cpu-prof-dir=prof app.js
node --report-on-fatalerror --report-uncaught-exception app.js
NODE_DEBUG=http,net node app.js           # internal logs of core modules
node --enable-source-maps dist/main.js
```

| Symptom | Likely cause | First action |
|---|---|---|
| `Cannot read properties of null (reading 'map')` | A value was `null` where a list was expected | Look at the first frame in your code, and log the input |
| Stack trace points to compiled code | No source maps | Use `--enable-source-maps` |
| The process crashes with no message | An unhandled rejection or a native error | Enable diagnostic reports, and log `unhandledRejection` |
| High CPU, slow responses | A hot loop or a blocking call | Take a CPU profile |
| Memory grows without limit | A leak (listeners, caches, closures) | Compare heap snapshots |

{{< part "impact" "What you can do now" >}}

- Read a stack trace from the innermost frame outward, and use the error code and cause.
- Inspect values with `util.inspect` and `console`, and add switchable debug logs.
- Use the inspector, profiles and reports safely, and know which ones are dangerous to expose.

{{< callout type="exercise" title="Exercise: Locate the failing frame" >}}
Write `firstAppFrame(error, appMarker)` that returns the **first stack frame line** (trimmed) that contains `appMarker` (for example `"/app/src/"`), skipping frames from `node:internal` and `node_modules`. It returns `null` if no frame matches. Test it with a hand-made stack string, and with a real error whose stack you build from a function defined in the test file (use the file name as the marker).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function firstAppFrame(error, appMarker) {
  const frames = String(error.stack ?? "").split("\n").slice(1).map((line) => line.trim());
  return frames.find((line) => line.startsWith("at ") && line.includes(appMarker) && !line.includes("node:internal") && !line.includes("node_modules")) ?? null;
}

const fake = new Error("boom");
fake.stack = [
  "Error: boom",
  "    at parse (/app/node_modules/lib/index.js:10:5)",
  "    at Module._compile (node:internal/modules/cjs/loader:1:1)",
  "    at load (/app/src/loader.js:42:13)",
  "    at main (/app/src/main.js:7:3)",
].join("\n");
assert.equal(firstAppFrame(fake, "/app/src/"), "at load (/app/src/loader.js:42:13)");
assert.equal(firstAppFrame(fake, "/nowhere/"), null);
assert.equal(firstAppFrame({}, "/app/"), null);

function inner() { return new Error("real"); }
const real = inner();
const frame = firstAppFrame(real, "lesson.mjs");
assert.ok(frame?.startsWith("at inner"), String(frame));
console.log(frame?.replace(/\(.*[\\/]/, "("));
```

</details>

{{< quiz id="dbg1" q="Why must the --inspect port never be exposed publicly?" options="Anyone who connects can run code in your process|It slows the program down|It prints secrets to the log" answer="0" explain="The inspector protocol allows evaluating arbitrary JavaScript, so a reachable inspector port is remote code execution." >}}

**Further reading**

- [Node.js documentation: Debugging Guide](https://nodejs.org/en/learn/getting-started/debugging)
- [Node.js documentation: util.inspect](https://nodejs.org/api/util.html#utilinspectobject-options)
- [Node.js documentation: Diagnostic report](https://nodejs.org/api/report.html)
