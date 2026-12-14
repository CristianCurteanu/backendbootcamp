---
title: "Arguments and Environment"
linkTitle: "Arguments and Environment"
description: "Read command-line arguments with parseArgs, configuration from environment variables, input from stdin, and report results with exit codes."
weight: 5
---

{{< part "concept" "Why a program needs a clear interface" >}}

A program that does the same thing every time is a demo. A useful program takes **input** from outside: **arguments** (`--port 8080`), **environment variables** (`DATABASE_URL`), **standard input** (data piped in) and files. It gives output through **standard output**, **standard error** and its **exit code**.

Node.js gives you all of this through the global `process` object:
- `process.argv`: the arguments. The first two entries are the path of Node.js and the path of the script.
- `process.env`: the environment variables, always **strings**.
- `process.stdin`, `process.stdout`, `process.stderr`: the three standard streams.
- `process.exitCode`: the number the process returns to its parent. `0` means success, and anything else means failure.

Configuration that changes between environments (ports, passwords, URLs) belongs in the environment, not in the code. This is the rule of the **twelve-factor app**, and every container platform expects it.

Parsing `process.argv` by hand is error-prone. The built-in `util.parseArgs` handles options, flags and positional arguments, and it rejects unknown options.

{{< part "code" "Parse arguments, read the environment, and set an exit code" >}}

The tool below is written to a file, then run several times with different inputs, as a terminal would run it.

```js {output=auto}
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const tool = `
import { parseArgs } from "node:util";

let args;
try {
  args = parseArgs({
    options: {
      port: { type: "string", short: "p", default: process.env.PORT ?? "3000" },
      verbose: { type: "boolean", short: "v", default: false },
    },
    allowPositionals: true,
  });
} catch (error) {
  console.error("usage error:", error.code);
  process.exitCode = 2;
}

if (args) {
  const port = Number(args.values.port);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    console.error("invalid port:", args.values.port);
    process.exitCode = 2;
  } else {
    console.log(JSON.stringify({ port, verbose: args.values.verbose, files: args.positionals }));
  }
}
`;

const dir = mkdtempSync(join(tmpdir(), "args-"));
const file = join(dir, "tool.mjs");
writeFileSync(file, tool);

const cases = [
  { args: ["a.txt", "b.txt"], env: {} },
  { args: ["--port", "8080", "-v"], env: {} },
  { args: [], env: { PORT: "9000" } },
  { args: ["--port", "99999"], env: {} },
  { args: ["--unknown"], env: {} },
];
for (const { args, env } of cases) {
  const r = spawnSync(process.execPath, [file, ...args], { encoding: "utf8", env: { PATH: process.env.PATH, ...env } });
  const shown = (r.stdout + r.stderr).trim();
  console.log(`${JSON.stringify(args)} ${JSON.stringify(env)} -> exit ${r.status}: ${shown}`);
}
```

```text {filename="Output"}
["a.txt","b.txt"] {} -> exit 0: {"port":3000,"verbose":false,"files":["a.txt","b.txt"]}
["--port","8080","-v"] {} -> exit 0: {"port":8080,"verbose":true,"files":[]}
[] {"PORT":"9000"} -> exit 0: {"port":9000,"verbose":false,"files":[]}
["--port","99999"] {} -> exit 2: invalid port: 99999
["--unknown"] {} -> exit 2: usage error: ERR_PARSE_ARGS_UNKNOWN_OPTION
```

Reading standard input is a separate habit. A tool that reads from a pipe works with other tools:

```js {output=auto}
import { spawnSync } from "node:child_process";

const program = `
let text = "";
for await (const chunk of process.stdin) text += chunk;
const words = text.split(/\\s+/).filter(Boolean);
console.log(words.length + " words");
`;
const r = spawnSync(process.execPath, ["--input-type=module", "--eval", program], { input: "one two  three\nfour\n", encoding: "utf8" });
console.log(r.stdout.trim(), "| exit", r.status);
```

```text {filename="Output"}
4 words | exit 0
```

Read the results:
- Positional arguments, options with defaults, short flags (`-v`) and the environment (`PORT=9000`) were all handled.
- A bad port and an unknown option produced a message on **standard error** and exit code `2`, not a crash with a stack trace.
- `process.env` values are strings. The code converted `port` with `Number` and validated it.

{{< part "ops" "Interfaces that scripts and operators can trust" >}}

- **Set `process.exitCode`, and let the program finish.** Calling `process.exit()` stops at once, and it can cut off output that is still being written. Use it only when you must stop immediately.
- **Use exit codes consistently.** `0` for success, `1` for a general failure, `2` for a usage error is a common convention. Schedulers and CI depend on them.
- **Send results to stdout and messages to stderr.** Then `tool > out.txt` and `tool | other` keep working.
- **Environment variables are strings, or `undefined`.** `process.env.DEBUG = false` stores the text `"false"`, which is truthy. Convert and validate every value at startup, and fail fast with a clear message.
- **Do not print secrets.** Never log `process.env` as a whole. Arguments are visible to other users in the process list (`ps`), so do not pass passwords as arguments.
- **Provide `--help`.** Document each option, its default, and the exit codes.
- **Read from files for secrets.** Many platforms mount secrets as files. Support `FILE`-style options (for example `PASSWORD_FILE`) in addition to the variable.
- **Use `.env` files carefully.** Node.js can load one with `--env-file=.env`. Keep it out of version control, and never use the same file for production.

| Symptom | Likely cause | First action |
|---|---|---|
| The script hangs with no input | It waits for stdin | Pipe data in, press Ctrl-D, or pass a file |
| A feature flag is always on | The string `"false"` is truthy | Compare with `=== "true"` |
| Output is cut off when piped | `process.exit()` before the stream flushed | Set `process.exitCode` and return |
| Port is `NaN` | `Number(undefined)` or a bad string | Validate configuration at startup |

{{< part "impact" "What you can do now" >}}

- Parse options, flags and positional arguments with `util.parseArgs`.
- Read configuration from the environment and validate it.
- Return meaningful exit codes, and separate results from messages.

{{< callout type="exercise" title="Exercise: Parse a configuration" >}}
Write `loadConfig(env)` that takes an object like `process.env` and returns `{ port, debug, name }`. `PORT` must be an integer between 1 and 65535 (default `3000`). `DEBUG` is `true` only for the strings `"1"` or `"true"` (default `false`). `APP_NAME` is required and must not be empty. On a problem, throw an `Error` whose message names the variable, such as `PORT must be an integer from 1 to 65535`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function loadConfig(env) {
  const rawPort = env.PORT ?? "3000";
  const port = Number(rawPort);
  if (!/^\d+$/.test(rawPort) || port < 1 || port > 65535) {
    throw new Error("PORT must be an integer from 1 to 65535");
  }
  if (!env.APP_NAME) throw new Error("APP_NAME is required");
  return { port, debug: env.DEBUG === "1" || env.DEBUG === "true", name: env.APP_NAME };
}

assert.deepEqual(loadConfig({ APP_NAME: "api" }), { port: 3000, debug: false, name: "api" });
assert.deepEqual(loadConfig({ APP_NAME: "api", PORT: "8080", DEBUG: "true" }), { port: 8080, debug: true, name: "api" });
assert.equal(loadConfig({ APP_NAME: "api", DEBUG: "false" }).debug, false);
assert.throws(() => loadConfig({ APP_NAME: "api", PORT: "abc" }), /PORT must be/);
assert.throws(() => loadConfig({ APP_NAME: "api", PORT: "70000" }), /PORT must be/);
assert.throws(() => loadConfig({}), /APP_NAME is required/);
console.log(loadConfig({ APP_NAME: "api", PORT: "8080" }));
```

</details>

{{< quiz id="env1" q="Why is process.env.DEBUG = false a bug?" options="Environment values are strings, so the text false is truthy|Environment variables cannot be set|DEBUG is a reserved name" answer="0" explain="process.env stores text. The string false is truthy in JavaScript, so compare with the exact strings you accept." >}}

**Further reading**

- [Node.js documentation: util.parseArgs](https://nodejs.org/api/util.html#utilparseargsconfig)
- [Node.js documentation: process](https://nodejs.org/api/process.html)
- [The Twelve-Factor App: Config](https://12factor.net/config)
