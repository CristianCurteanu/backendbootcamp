---
title: "Command-Line Tool"
linkTitle: "Command-Line Tool"
description: "Build logstat, a command-line tool that summarises a log file, with parseArgs, standard input, JSON output, exit codes and tests that call main directly."
weight: 1
---

{{< part "concept" "Why build a command-line tool" >}}

A command-line tool is the smallest useful program, and it uses almost everything from this tutorial: modules, functions, asynchronous input and output, error handling and tests. Backend work is full of such tools: import scripts, migrations, health checks, report generators.

A tool follows a **contract** that people and other programs rely on:
- **Arguments and options** (`--top 5`), with a `--help` text.
- **Input** from a file argument, or from **standard input** when none is given, so that it works in a pipeline: `cat app.log | logstat`.
- **Results on standard output**, and **messages for humans on standard error**, so that `logstat app.log > report.txt` writes only results into the file.
- An **exit code**: `0` success, `1` the tool found what it looks for (here: errors in the log), `2` a usage or file problem.

The project is **logstat**. It reads lines such as `2025-03-14 12:00:00 ERROR payment failed`, counts lines per level, and ranks the most frequent messages. The same problem is solved in the Python Fundamentals tutorial, so you can compare the two languages.

The design rule that makes the tool testable: **keep the logic in plain functions** (`parseLine`, `summarise`) that take lines and return data, and keep a thin `main(argv, io)` that connects arguments, streams and exit codes.

{{< part "code" "The tool, and how it behaves" >}}

The whole tool is the text in `SOURCE`. The program writes it to a temporary folder and runs it as a terminal would, so you see its real behaviour, including exit codes.

### The program source: parsing and summarising

The tool is written to a file from a template string, starting with the level list, the parser and the summary function.

```js {output=auto}
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const SOURCE = `
import { createReadStream } from "node:fs";
import { createInterface } from "node:readline";
import { parseArgs } from "node:util";

export const LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"];

export function parseLine(line) {
  const parts = line.split(" ");
  if (parts.length < 4 || !LEVELS.includes(parts[2])) return null;
  return { level: parts[2], message: parts.slice(3).join(" ") };
}

export async function summarise(lines, { level, top = 3 } = {}) {
  const levels = {};
  const messages = new Map();
  let skipped = 0;
  for await (const line of lines) {
    if (line.trim() === "") continue;
    const parsed = parseLine(line);
    if (!parsed) { skipped += 1; continue; }
    levels[parsed.level] = (levels[parsed.level] ?? 0) + 1;
    if (!level || parsed.level === level) messages.set(parsed.message, (messages.get(parsed.message) ?? 0) + 1);
  }
  const ranked = [...messages].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).slice(0, top);
  return { levels, top: ranked, skipped };
}

```

### The command-line entry point

main parses the flags, chooses the input, and returns an exit code.

```js {cont=true}
const HELP = "usage: logstat [file] [--level LEVEL] [--top N] [--json]\\n";

export async function main(argv, { stdin = process.stdin, stdout = process.stdout, stderr = process.stderr } = {}) {
  let parsed;
  try {
    parsed = parseArgs({
      args: argv,
      allowPositionals: true,
      options: { level: { type: "string" }, top: { type: "string", default: "3" }, json: { type: "boolean", default: false }, help: { type: "boolean", short: "h" } },
    });
  } catch (error) {
    stderr.write("logstat: " + error.message + "\\n");
    return 2;
  }
  const { values, positionals } = parsed;
  if (values.help) { stdout.write(HELP); return 0; }
  const top = Number(values.top);
  if (!Number.isInteger(top) || top < 1) { stderr.write("logstat: --top must be a positive integer\\n"); return 2; }
  if (values.level && !LEVELS.includes(values.level)) { stderr.write("logstat: --level must be one of " + LEVELS.join(", ") + "\\n"); return 2; }

  let input = stdin;
  if (positionals[0]) {
    input = createReadStream(positionals[0], { encoding: "utf8" });
    try {
      await new Promise((resolve, reject) => { input.once("open", resolve); input.once("error", reject); });
    } catch (error) {
      if (error.code === "ENOENT") { stderr.write("logstat: no such file: " + positionals[0] + "\\n"); return 2; }
      throw error;
    }
  }
  const report = await summarise(createInterface({ input, crlfDelay: Infinity }), { level: values.level, top });
  if (values.json) {
    stdout.write(JSON.stringify(report) + "\\n");
  } else {
    for (const name of LEVELS) if (report.levels[name]) stdout.write(name.padEnd(9) + report.levels[name] + "\\n");
    for (const [message, count] of report.top) stdout.write(String(count).padStart(4) + "  " + message + "\\n");
    if (report.skipped) stderr.write("(" + report.skipped + " unreadable lines skipped)\\n");
  }
  return (report.levels.ERROR || report.levels.CRITICAL) ? 1 : 0;
}

import { pathToFileURL } from "node:url";
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exitCode = await main(process.argv.slice(2));
}
`;

```

### Run it in a temporary folder

A sample log and a table of cases run the finished tool as a child process.

```js {cont=true}
const LOG = `2025-03-14 12:00:00 INFO started
2025-03-14 12:00:01 ERROR payment failed
2025-03-14 12:00:02 ERROR payment failed
2025-03-14 12:00:03 WARNING slow query
garbage line
2025-03-14 12:00:04 INFO started
`;

const dir = mkdtempSync(join(tmpdir(), "logstat-"));
writeFileSync(join(dir, "package.json"), '{ "type": "module" }');
writeFileSync(join(dir, "logstat.js"), SOURCE);
writeFileSync(join(dir, "app.log"), LOG);
writeFileSync(join(dir, "clean.log"), "2025-03-14 12:00:00 INFO ok\n");

const run = (args, input) => spawnSync(process.execPath, [join(dir, "logstat.js"), ...args], { cwd: dir, encoding: "utf8", input });
const cases = [["app.log"], ["app.log", "--level", "ERROR", "--top", "1"], ["app.log", "--json"], ["clean.log"], ["missing.log"], ["--top", "0", "app.log"], ["app.log", "--level", "LOUD"], ["--bogus"]];
for (const args of cases) {
  const r = run(args);
  console.log("$ logstat", args.join(" "), "-> exit", r.status);
  for (const line of r.stdout.split("\n").filter(Boolean)) console.log("   ", line);
  for (const line of r.stderr.split("\n").filter(Boolean).slice(0, 1)) console.log("    stderr:", line);
}
console.log("from standard input -> exit", run([], LOG).status);
```

```text {filename="Output"}
$ logstat app.log -> exit 1
    INFO     2
    WARNING  1
    ERROR    2
       2  payment failed
       2  started
       1  slow query
    stderr: (1 unreadable lines skipped)
$ logstat app.log --level ERROR --top 1 -> exit 1
    INFO     2
    WARNING  1
    ERROR    2
       2  payment failed
    stderr: (1 unreadable lines skipped)
$ logstat app.log --json -> exit 1
    {"levels":{"INFO":2,"ERROR":2,"WARNING":1},"top":[["payment failed",2],["started",2],["slow query",1]],"skipped":1}
$ logstat clean.log -> exit 0
    INFO     1
       1  ok
$ logstat missing.log -> exit 2
    stderr: logstat: no such file: missing.log
$ logstat --top 0 app.log -> exit 2
    stderr: logstat: --top must be a positive integer
$ logstat app.log --level LOUD -> exit 2
    stderr: logstat: --level must be one of DEBUG, INFO, WARNING, ERROR, CRITICAL
$ logstat --bogus -> exit 2
    stderr: logstat: Unknown option '--bogus'. To specify a positional argument starting with a '-', place it at the end of the command after '--', as in '-- "--bogus"
from standard input -> exit 1
```

Read the results as a user would:
- The default run prints the counts per level and the top messages. The unreadable line is reported on **standard error**, so it does not pollute the results.
- `--level ERROR --top 1` ranks only error messages, and `--json` prints the same report in a form that programs can read.
- Exit code `1` means that errors were found, `0` means that the log is clean, and `2` means a usage or file problem, including the option that `parseArgs` rejected by itself.

{{< part "ops" "Making a tool that others can rely on" >}}

- **Test `main` and the pure functions.** `main(["app.log", "--json"], { stdout })` takes the streams as parameters, so a test can pass in-memory streams and check both the output and the returned exit code. No child process is needed.
- **Set `process.exitCode`, do not call `process.exit()`.** Calling `exit` can cut off output that is still being written to a pipe.
- **Stream, do not load.** `readline` over a stream reads one line at a time, so a 10 GB log needs the same memory as a small one. `readFile` on input of unknown size is a risk.
- **Handle a closed pipe.** `logstat app.log | head -1` closes the pipe early, and writing then raises `EPIPE`. A robust tool handles `error` events on `stdout` and exits quietly.
- **Document exit codes and options in `--help`,** and do not change what a code means later. Scripts and CI jobs depend on it.
- **Make it a real command.** In `package.json`, `"bin": { "logstat": "./logstat.js" }` plus a first line `#!/usr/bin/env node` makes `npm install -g` (or `npm link`) create a `logstat` command.
- **Do not trust arguments.** A path from the command line is user input. For tools that run with extra privileges (cron as root), validate paths, and never build shell commands from arguments (use `execFile`, not `exec`).
- **Never take secrets as arguments.** Arguments are visible to other users in `ps`. Use environment variables or files with strict permissions.
- **Colour and progress only for terminals.** Check `process.stdout.isTTY`, and honour `NO_COLOR`, so that logs and pipes stay clean.

| Symptom | Likely cause | First action |
|---|---|---|
| The tool hangs with no arguments | It waits for standard input | Pipe data, press Ctrl-D, or pass a file |
| A script cannot tell success from failure | The tool always exits with `0` | Return exit codes |
| `> report.txt` contains warnings | Messages written to stdout | Write them to stderr |
| `Error: write EPIPE` | The reader closed the pipe | Handle the error on `stdout` |

{{< part "impact" "What you can do now" >}}

- Build a tool with `parseArgs`, file and standard-input handling, JSON output and exit codes.
- Separate logic from the command-line layer, so that both can be tested without a terminal.
- Plan how a tool is documented, installed and run safely in automation.

{{< callout type="exercise" title="Exercise: A word-frequency tool" >}}
Write `main(argv, { stdin, stdout, stderr })` for a tool `wordfreq`, as an ES module function that you test in memory. It takes an optional file name (otherwise it reads `stdin`) and `--top N` (default `3`). It prints lines `<count> <word>` (most frequent first, ties in alphabetical order, words lower-cased with punctuation removed from the edges) and returns `0`. For a missing file it writes a message to `stderr` and returns `2`. Test it with `Readable.from` as stdin and a `Writable` that collects text, plus a real temporary file.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Readable, Writable } from "node:stream";
import { parseArgs } from "node:util";

async function main(argv, { stdin = process.stdin, stdout = process.stdout, stderr = process.stderr } = {}) {
  const { values, positionals } = parseArgs({ args: argv, allowPositionals: true, options: { top: { type: "string", default: "3" } } });
  let text = "";
  try {
    if (positionals[0]) text = await readFile(positionals[0], "utf8");
    else for await (const chunk of stdin) text += chunk;
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
    stderr.write(`wordfreq: no such file: ${positionals[0]}\n`);
    return 2;
  }
  const counts = new Map();
  for (const raw of text.split(/\s+/)) {
    const word = raw.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, "").toLowerCase();
    if (word) counts.set(word, (counts.get(word) ?? 0) + 1);
  }
  const ranked = [...counts].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).slice(0, Number(values.top));
  for (const [word, count] of ranked) stdout.write(`${count} ${word}\n`);
  return 0;
}

const sink = () => { const chunks = []; const stream = new Writable({ write(chunk, _enc, done) { chunks.push(String(chunk)); done(); } }); return { stream, text: () => chunks.join("") }; };

const out = sink();
assert.equal(await main(["--top", "2"], { stdin: Readable.from(["The cat. The dog! the end, cat?"]), stdout: out.stream }), 0);
assert.equal(out.text(), "3 the\n2 cat\n");

const dir = mkdtempSync(join(tmpdir(), "wordfreq-"));
writeFileSync(join(dir, "t.txt"), "b a b a c");
const fileOut = sink();
assert.equal(await main([join(dir, "t.txt")], { stdout: fileOut.stream }), 0);
assert.equal(fileOut.text(), "2 a\n2 b\n1 c\n");

const err = sink();
assert.equal(await main([join(dir, "missing.txt")], { stderr: err.stream }), 2);
assert.match(err.text(), /no such file/);
console.log("wordfreq works with stdin, files and errors");
```

</details>

{{< quiz id="cli1" q="Where should a command-line tool write error messages?" options="To standard error|To standard output|Into the result file" answer="0" explain="Messages go to stderr so that redirecting stdout to a file or a pipe keeps results and messages apart." >}}

**Further reading**

- [Node.js documentation: util.parseArgs](https://nodejs.org/api/util.html#utilparseargsconfig)
- [Node.js documentation: readline](https://nodejs.org/api/readline.html)
- [Command Line Interface Guidelines](https://clig.dev/)
