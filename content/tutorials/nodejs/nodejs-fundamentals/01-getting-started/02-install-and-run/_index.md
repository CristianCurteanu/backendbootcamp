---
title: "Install and Run"
linkTitle: "Install and Run"
description: "Install Node.js with a version manager, run scripts and the REPL, and learn the habits that keep your local version identical to the one in production."
weight: 2
---

{{< part "concept" "Why installation is a decision" >}}

Most Node.js problems that look like code problems are really **environment** problems: your laptop runs one version, the build server another, and production a third. A feature that works on one of them fails on the next. Installing Node.js well means choosing a version on purpose and recording it.

You have three common ways to install Node.js:
- **The installer from nodejs.org.** Simple, but it replaces the one version on your machine.
- **A version manager** such as `nvm`, `fnm` or `volta`. It keeps several versions side by side and switches between them per project. This is the usual choice for development.
- **A container image** such as `node:22`. This is how most servers run Node.js, and the image tag fixes the version.

Then there are two ways to run code. You can start a **script** with `node file.js`, or you can use the **REPL** (read, evaluate, print, loop) by typing `node` alone. The REPL is a fast way to try an expression. A script is how real programs run.

{{< part "code" "Run a script, and ask the runtime where it runs" >}}

This block writes a small script to a temporary folder and runs it with `process.execPath`, the same Node.js that runs this lesson. It also shows two options you will use often: `--eval` for one-liners and `--check` to find syntax errors without running the code.

```js {output=auto}
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const folder = mkdtempSync(join(tmpdir(), "run-"));
const script = join(folder, "hello.mjs");
writeFileSync(script, 'console.log("hello from", import.meta.filename.endsWith("hello.mjs") ? "hello.mjs" : "?");\n');

const run = (...args) => execFileSync(process.execPath, args, { encoding: "utf8" }).trim();

console.log("script:", run(script));
console.log("eval:", run("--eval", "console.log(6 * 7)"));
console.log("print:", run("--print", "[1, 2, 3].map((n) => n * 2).join('-')"));

writeFileSync(join(folder, "broken.mjs"), "const = ;\n");
const check = spawnSync(process.execPath, ["--check", join(folder, "broken.mjs")], { encoding: "utf8" });
console.log("--check exit code:", check.status, "|", check.stderr.split("\n").find((line) => line.startsWith("SyntaxError")));
```

```text {filename="Output"}
script: hello from hello.mjs
eval: 42
print: 2-4-6
--check exit code: 1 | SyntaxError: Unexpected token '='
```

The same commands in a terminal look like this (shown, not run here, because they open an interactive session or change your machine):

```bash {norun=true}
node --version              # which Node.js runs?
which node                  # where is it installed?
node                        # start the REPL; leave it with .exit or Ctrl-D
node hello.mjs              # run a script
nvm install 22              # install the Node.js 22 line with nvm
nvm use 22                  # use it in this terminal
echo 22 > .nvmrc            # record the version for this project
```

Read the results:
- `node file` runs a file, `--eval` runs a string, and `--print` runs an expression and prints the result.
- `--check` reported a `SyntaxError` and exit code `1` without running anything. That is useful in CI.

{{< part "ops" "Keeping your versions under control" >}}

- **Record the version in the project.** Put it in `.nvmrc` (or `.node-version`), in `package.json` under `engines`, and in the `FROM node:22-...` line of your Dockerfile. All three should agree.
- **Check which Node.js a command starts.** `which node` and `node --version` tell you. If a tool such as an editor starts a different Node.js than your terminal does, you see "works in the terminal, fails in the editor".
- **Use even-numbered releases for production.** They become long-term support (LTS) releases. Odd-numbered releases are short-lived.
- **Update on a schedule.** Old versions stop receiving security fixes. Plan an upgrade at least once a year, and test it in CI with the new version first.
- **Do not install global packages with `sudo`.** A version manager installs into your home folder, so you never need elevated rights. Running `npm install` as root can leave files that you cannot change later.
- **Use flags for safety.** `node --check` finds syntax errors. `node --test` runs tests. `node --watch` restarts a script when files change, which helps during development.
- **Environment variables and the working directory are inputs.** A script that works from one folder can fail from another if it uses relative paths. Prefer paths built from `import.meta.dirname` (shown in a later lesson).

| Symptom | Likely cause | First action |
|---|---|---|
| `command not found: node` | Node.js is not on `PATH`, or the version manager is not loaded in this shell | Open a new terminal, or load nvm in your shell profile |
| `SyntaxError: Cannot use import statement outside a module` | The file is treated as CommonJS | Use `.mjs`, or set `"type": "module"` in `package.json` |
| Works locally, fails in CI | Different Node.js version | Pin the version in `.nvmrc` and in the CI configuration |
| `EACCES` during a global install | Node.js is installed in a system folder | Use a version manager, not `sudo` |

{{< part "impact" "What you can do now" >}}

- Install Node.js with a version manager, and pin the version for a project.
- Run a script, a one-line expression, and a syntax check, and read the exit code.
- Recognise version and path problems before you debug the code.

{{< callout type="exercise" title="Exercise: Write a version check" >}}
Write `meetsMinimum(version, minimum)` where both arguments are strings like `"22.4.1"`. It must return `true` when `version` is **equal to or newer than** `minimum`, comparing the major, minor and patch numbers as **numbers** (so `"22.10.0"` is newer than `"22.9.0"`, which a plain string comparison gets wrong). Missing parts count as `0`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function meetsMinimum(version, minimum) {
  const parse = (text) => text.split(".").map(Number);
  const [a, b] = [parse(version), parse(minimum)];
  for (let i = 0; i < 3; i += 1) {
    const diff = (a[i] ?? 0) - (b[i] ?? 0);
    if (diff !== 0) return diff > 0;
  }
  return true;
}

assert.equal(meetsMinimum("22.4.1", "22.4.1"), true);
assert.equal(meetsMinimum("22.10.0", "22.9.0"), true);   // a string comparison would say false
assert.equal(meetsMinimum("20.18.0", "22.0.0"), false);
assert.equal(meetsMinimum("22", "22.0.1"), false);
assert.equal(meetsMinimum(process.versions.node, "18"), true);
console.log("version checks pass; '22.10.0' < '22.9.0' as text is", "22.10.0" < "22.9.0");
```

</details>

{{< quiz id="inst1" q="Why use a version manager instead of one global install?" options="It keeps several versions side by side and switches per project|It makes Node.js faster|It is required to run scripts" answer="0" explain="Projects often need different Node.js versions, and a version manager switches between them without elevated rights." >}}

**Further reading**

- [Node.js documentation: Introduction to Node.js](https://nodejs.org/en/learn/getting-started/introduction-to-nodejs)
- [Node.js documentation: Command-line options](https://nodejs.org/api/cli.html)
- [nvm: Node Version Manager](https://github.com/nvm-sh/nvm)
