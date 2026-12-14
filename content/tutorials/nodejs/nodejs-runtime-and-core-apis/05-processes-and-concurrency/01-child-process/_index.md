---
title: "Child Processes"
linkTitle: "Child Processes"
description: "Run other programs from Node.js with execFile and spawn, pass arguments without a shell, stream stdio, read exit codes, and stop runaway commands."
weight: 1
---

{{< part "concept" "Why start another process" >}}

Sometimes the right tool is **not JavaScript**: `git`, `ffmpeg`, `tar`, a Python script, a compiler, or another Node.js program. The `node:child_process` module starts those programs and connects them to yours through **standard streams** (stdin, stdout, stderr), **arguments**, an **exit code** and **signals**.

The functions differ in two ways: how they give you the output, and whether a shell is involved.
- **`execFile(file, args)`** runs a program and gives you its **whole output at the end**, as strings. Use it for short commands.
- **`spawn(file, args)`** gives you a **live child** with `stdout` and `stderr` as streams. Use it when the output is large, when it must be processed as it arrives, or when you need to write to `stdin`.
- **`exec(commandString)`** runs a **string through a shell** (`/bin/sh` on Linux and macOS, `cmd.exe` on Windows). It is convenient, and it is the dangerous one: whatever is in that string is interpreted by the shell.
- **`fork(modulePath)`** starts another Node.js program with a built-in message channel. The next lessons use it.

The most important rule of this lesson: **pass untrusted values as arguments in an array, never inside a command string.** With `execFile` and `spawn` (without `shell: true`) there is no shell, so characters such as `;`, `|`, `$()` and backticks have no special meaning. They are just text.

The parent starts a child process, exchanges data through pipes, and learns the outcome from the exit code.

```mermaid
flowchart LR
  P["Parent Node.js process"] -->|"spawn: stdin"| C["Child process"]
  C -->|"stdout and stderr"| P
  C -->|"exit code"| P
```

{{< part "code" "Run, stream, fail, time out" >}}

```js {output=auto}
import { execFile, exec, spawn } from "node:child_process";
import { promisify } from "node:util";
import { once } from "node:events";

const execFileAsync = promisify(execFile);
const execAsync = promisify(exec);
const node = process.execPath;                                    // run the same Node.js binary, so the demo is portable

const userInput = "report.txt; echo INJECTED";                    // hostile input

const safe = await execFileAsync(node, ["-e", "console.log(process.argv[1])", userInput]);
console.log("execFile prints the input as plain text:", JSON.stringify(safe.stdout.trim()));

const unsafe = await execAsync(`echo ${userInput}`);               // string goes through the shell
console.log("exec runs the injected command too:", JSON.stringify(unsafe.stdout.trim().split("\n")));

try {
  await execFileAsync(node, ["-e", "console.error('bad input'); process.exit(3)"]);
} catch (error) {
  console.log("failure:", { code: error.code, stderr: error.stderr.trim() });
}

const child = spawn(node, ["-e", `
  for (let i = 1; i <= 3; i += 1) console.log("line " + i);
`]);
let received = "";
child.stdout.setEncoding("utf8");
for await (const chunk of child.stdout) received += chunk;
const [exitCode, signal] = await once(child, "close");
console.log("spawn streamed:", received.trim().split("\n"), "| exit:", exitCode, "| signal:", signal);

const upper = spawn(node, ["-e", `
  process.stdin.setEncoding("utf8");
  let text = "";
  process.stdin.on("data", (chunk) => { text += chunk; });
  process.stdin.on("end", () => process.stdout.write(text.toUpperCase()));
`]);
upper.stdin.end("write to stdin");
let output = "";
upper.stdout.setEncoding("utf8");
for await (const chunk of upper.stdout) output += chunk;
await once(upper, "close");
console.log("piped through a child:", output);

const missing = spawn("no-such-program-anywhere", ["--version"]);
const [spawnError] = await once(missing, "error");
console.log("missing program:", spawnError.code, "| failed during:", spawnError.syscall.split(" ")[0]);

try {
  await execFileAsync(node, ["-e", "setTimeout(() => {}, 60000)"], { timeout: 150 });
} catch (error) {
  console.log("timeout:", { killed: error.killed, signal: error.signal });
}

const aborter = AbortSignal.timeout(150);
try {
  await execFileAsync(node, ["-e", "setTimeout(() => {}, 60000)"], { signal: aborter });
} catch (error) {
  console.log("AbortSignal also stops it:", error.name);
}
```

```text {filename="Output"}
execFile prints the input as plain text: "report.txt; echo INJECTED"
exec runs the injected command too: ["report.txt","INJECTED"]
failure: { code: 3, stderr: 'bad input' }
spawn streamed: [ 'line 1', 'line 2', 'line 3' ] | exit: 0 | signal: null
piped through a child: WRITE TO STDIN
missing program: ENOENT | failed during: spawn
timeout: { killed: true, signal: 'SIGTERM' }
AbortSignal also stops it: AbortError
```

Read the results:
- `execFile` printed the hostile text as one harmless argument. `exec` handed the same text to a shell, which ran `echo INJECTED` as a **second command**. That is **command injection**.
- A non-zero exit code makes the promise **reject**. The error carries `code` (the exit code), `stdout` and `stderr`.
- With `spawn`, output arrives as a stream, and the `close` event gives the final `[exitCode, signal]`. `close` fires after the streams have ended, and `exit` can fire earlier.
- A missing program does not throw: `spawn` emits an `error` event with `ENOENT`. Without a listener, that event would crash the process.
- Both `timeout` and an `AbortSignal` **kill** the child with `SIGTERM`.

{{< part "ops" "Running commands in services" >}}

- **Never build command strings from user input.** Prefer `execFile` or `spawn` with an argument array. If you must use a shell, validate input against a strict allowlist. Quoting by hand is where injection bugs are made.
- **Pass an explicit `env` and `cwd`.** By default a child inherits your **whole environment**, including secrets such as tokens. Pass only what the child needs, and keep `PATH` if it must find other programs.
- **Always set a timeout** (or an `AbortSignal`) for anything that could hang. `SIGTERM` can be ignored by a child, so for stubborn programs follow up with `killSignal: "SIGKILL"` after a grace period.
- **Limit output.** `execFile` buffers stdout and stderr in memory up to `maxBuffer` (1 MiB by default) and then kills the child with an error. For large output use `spawn` and process it as a stream, with the backpressure rules of the previous module.
- **Handle `error`, `exit` and `close`.** `error` means the process could not be started, or could not be killed. A child that started and failed gives an exit code, and a child killed by a signal gives a signal name and a `null` code.
- **Check the exit code, not the absence of stderr.** Many programs print warnings to stderr and succeed, and some fail without printing anything.
- **Child processes are expensive.** Each is a full operating system process. Starting hundreds per second, or one per request, is a design smell. For CPU work in JavaScript, use worker threads (next lesson).
- **Windows differs.** Shell syntax, signal behavior and `.cmd` scripts all differ. If your tool must run there, test there.

{{< part "impact" "What you can do now" >}}

- Run external programs safely with `execFile` and `spawn`, and explain why `exec` with user input is dangerous.
- Stream a child's output, write to its stdin and read its exit code.
- Protect your service from hanging or noisy children with timeouts and output limits.

{{< callout type="exercise" title="Exercise: A safe git wrapper" >}}
Write `async function run(file, args, { timeoutMs = 2000, input } = {})` that runs a program with `spawn` (no shell) and **resolves to `{ code, stdout, stderr }`** for any exit code, including non-zero. It must write `input` to stdin when given, **reject** with an `Error` whose message contains `timed out` when the child runs longer than `timeoutMs` (and kill it), and reject with the original error when the program does not exist. Test it with Node.js itself as the program.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { spawn } from "node:child_process";

function run(file, args, { timeoutMs = 2000, input } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(file, args, { stdio: ["pipe", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      child.kill("SIGKILL");
    }, timeoutMs);

    child.stdout.setEncoding("utf8").on("data", (chunk) => { stdout += chunk; });
    child.stderr.setEncoding("utf8").on("data", (chunk) => { stderr += chunk; });
    child.stdin.on("error", () => {});                      // the child may exit before reading its input
    child.once("error", (error) => { clearTimeout(timer); reject(error); });
    child.once("close", (code) => {
      clearTimeout(timer);
      if (timedOut) reject(new Error(`${file} timed out after ${timeoutMs}ms`));
      else resolve({ code, stdout, stderr });
    });
    child.stdin.end(input);
  });
}

const node = process.execPath;

const ok = await run(node, ["-e", "process.stdin.pipe(process.stdout)"], { input: "echo me" });
assert.deepEqual(ok, { code: 0, stdout: "echo me", stderr: "" });

const failed = await run(node, ["-e", "console.error('oops'); process.exit(7)"]);
assert.equal(failed.code, 7);
assert.equal(failed.stderr.trim(), "oops");

await assert.rejects(
  run(node, ["-e", "setTimeout(() => {}, 60000)"], { timeoutMs: 100 }),
  /timed out/,
);

await assert.rejects(run("no-such-program-anywhere", []), { code: "ENOENT" });

const hostile = await run(node, ["-e", "console.log(process.argv[1])", "$(echo hacked); `id`"]);
assert.equal(hostile.stdout.trim(), "$(echo hacked); `id`");
console.log("run() handles output, exit codes, timeouts and hostile arguments");
```

</details>

{{< quiz id="cp1" q="Why is execFile with an argument array safer than exec with a command string?" options="No shell interprets the arguments, so special characters stay plain text|It runs the program faster|It limits the program to read-only access" answer="0" explain="execFile starts the program directly. Characters such as semicolons and dollar signs only have meaning to a shell, which exec uses and execFile does not." >}}

**Further reading**

- [Node.js documentation: Child process](https://nodejs.org/api/child_process.html)
- [OWASP: OS Command Injection Defense Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/OS_Command_Injection_Defense_Cheat_Sheet.html)
- [Node.js documentation: AbortSignal.timeout](https://nodejs.org/api/globals.html#static-method-abortsignaltimeoutdelay)
