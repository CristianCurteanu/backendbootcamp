---
title: "Paths and the os Module"
linkTitle: "Paths and the os Module"
description: "Build file paths with node:path across platforms, convert between URLs and paths, stop path traversal, and read machine facts with node:os."
weight: 2
---

{{< part "concept" "Why not concatenate strings" >}}

A path is **not** just a string. Linux and macOS separate with `/`, Windows with `\`, and each platform has rules for roots, drive letters and case. `"data" + "/" + name` works until the name contains `..`, the code runs on Windows, or a double slash appears. The `node:path` module knows the rules, so use it for **all** path work:
- `join(...parts)` glues parts with the right separator and normalises the result.
- `resolve(...parts)` builds an **absolute** path, from right to left, starting at the working directory if needed.
- `normalize`, `dirname`, `basename`, `extname`, `parse` and `format` take paths apart and put them together.
- `relative(from, to)` gives the path from one location to another, and `isAbsolute` tests the form.

Paths and **URLs** are different things. `import.meta.url` is a `file://` URL. Convert with `fileURLToPath` and `pathToFileURL` from `node:url`. In ES modules, `import.meta.dirname` and `import.meta.filename` replace `__dirname` and `__filename`.

The module **`node:os`** describes the machine: `tmpdir()`, `homedir()`, `EOL`, `platform()`, `cpus()`, `availableParallelism()`, `totalmem()`, `freemem()`, `hostname()`, `networkInterfaces()`.

{{< part "code" "Build, split and secure paths" >}}

```js {output=auto}
import path from "node:path";
import os from "node:os";
import { fileURLToPath, pathToFileURL } from "node:url";

console.log("join normalises:", path.posix.join("/srv", "app", "../data", "./file.txt"));
console.log("resolve makes absolute:", path.posix.resolve("/srv/app", "logs", "..", "out.txt"));
console.log("a later absolute part wins:", path.posix.resolve("/srv/app", "/etc/hosts"));

const parts = path.posix.parse("/srv/app/archive.tar.gz");
console.log("parse:", parts);
console.log("extname only sees the last dot:", path.posix.extname("archive.tar.gz"), "| basename without ext:", path.posix.basename("/a/b/report.pdf", ".pdf"));
console.log("relative:", path.posix.relative("/srv/app/src", "/srv/app/test/a.js"));

console.log("same code, other platform:", path.win32.join("C:\\data", "reports", "..", "out.txt"), "|", path.win32.sep);
console.log("this platform separator:", JSON.stringify(path.sep), "| delimiter in PATH:", JSON.stringify(path.delimiter));

const url = pathToFileURL("/srv/my app/file #1.txt");
console.log("path to URL (escaped):", url.href, "| and back:", fileURLToPath(url));
console.log("this module's own file name:", path.basename(import.meta.filename), "| its folder is absolute:", path.isAbsolute(import.meta.dirname));

// Path traversal: a user-controlled name must stay inside the base folder.
function safeJoin(base, userPath) {
  const root = path.resolve(base);
  const target = path.resolve(root, userPath);
  if (target !== root && !target.startsWith(root + path.sep)) throw new Error(`path escapes the base folder: ${userPath}`);
  return target;
}
for (const input of ["reports/q1.txt", "./a/../b.txt", "../etc/passwd", "/etc/passwd", "a/../../outside", "..sneaky/ok.txt"]) {
  try { console.log("safeJoin", JSON.stringify(input), "->", safeJoin("/srv/files", input)); }
  catch (error) { console.log("safeJoin", JSON.stringify(input), "-> rejected"); }
}
try { safeJoin("/srv/files", "/srv/files-private/x"); } catch { console.log("a sibling that shares the prefix is rejected too"); }

console.log("os facts:", { eol: JSON.stringify(os.EOL), platform: typeof os.platform(), tmpdir: path.isAbsolute(os.tmpdir()), home: path.isAbsolute(os.homedir()), cpus: os.availableParallelism() >= 1, memory: os.totalmem() > os.freemem() });
```

```text {filename="Output"}
join normalises: /srv/data/file.txt
resolve makes absolute: /srv/app/out.txt
a later absolute part wins: /etc/hosts
parse: {
  root: '/',
  dir: '/srv/app',
  base: 'archive.tar.gz',
  ext: '.gz',
  name: 'archive.tar'
}
extname only sees the last dot: .gz | basename without ext: report
relative: ../test/a.js
same code, other platform: C:\data\out.txt | \
this platform separator: "/" | delimiter in PATH: ":"
path to URL (escaped): file:///srv/my%20app/file%20%231.txt | and back: /srv/my app/file #1.txt
this module's own file name: lesson.mjs | its folder is absolute: true
safeJoin "reports/q1.txt" -> /srv/files/reports/q1.txt
safeJoin "./a/../b.txt" -> /srv/files/b.txt
safeJoin "../etc/passwd" -> rejected
safeJoin "/etc/passwd" -> rejected
safeJoin "a/../../outside" -> rejected
safeJoin "..sneaky/ok.txt" -> /srv/files/..sneaky/ok.txt
a sibling that shares the prefix is rejected too
os facts: {
  eol: '"\\n"',
  platform: 'string',
  tmpdir: true,
  home: true,
  cpus: true,
  memory: true
}
```

Read the results:
- `join` removed the `..` and `.`, and `resolve` let a later absolute part replace everything before it. This second fact is the reason why `path.join(base, userInput)` alone is **not** a safe way to stay inside a folder.
- The `safeJoin` function resolves the final path and checks that it still starts with the base folder **plus a separator**. The separator matters: without it, `/srv/files-private` would pass as being "inside" `/srv/files`.
- The URL form escaped the space and the `#`, and converted back to the same path.

{{< part "ops" "Path rules that prevent vulnerabilities" >}}

- **Treat every path from outside as hostile.** File names in uploads, query parameters, archive entries (zip slip) and headers can contain `..`, absolute paths, null bytes and encoded forms. Resolve and **check the final path** against an allowed base, as in `safeJoin`.
- **Symbolic links defeat string checks.** A link inside the base folder can point outside. For strong guarantees, resolve with `fs.realpath` and compare the real paths, and do not follow links when you open (`O_NOFOLLOW`), or avoid user-supplied paths entirely by mapping an ID to a stored name.
- **Prefer generated names.** Store uploads under a random ID (`randomUUID()`) and keep the original name as data in a database. This removes the whole class of traversal bugs and name collisions.
- **Never build shell commands from paths.** Use `execFile` with an argument array, not `exec` with string concatenation.
- **Do not use `__dirname` assumptions in ES modules.** Use `import.meta.dirname` (Node.js 20.11 and later) or `fileURLToPath(new URL(".", import.meta.url))`, and never rely on `process.cwd()` for files that ship with your code. The working directory depends on how the process was started.
- **Be explicit about platform.** `path.posix` and `path.win32` let you handle paths of another system (for example in an archive) without depending on where the code runs.
- **Case sensitivity differs.** Linux is case sensitive, macOS and Windows usually are not. A test that passes on a laptop can fail in the container because of `Readme.md` versus `README.md`.
- **Respect path length limits** (260 characters on older Windows setups, 4096 on Linux) and invalid characters in file names, if your service creates files from user data.
- **Use `os.tmpdir()`, not `/tmp`,** and create temporary folders with `mkdtemp`. Do not make predictable names.
- **Read machine facts, but do not branch on them too much.** `os.availableParallelism()` for sizing a pool is good. Code with many `if (os.platform() === ...)` branches is hard to test.
- **`os.EOL` is for writing text for humans on this platform.** For data formats and network protocols, use the line ending that the format specifies (`\n` or `\r\n`).

| Symptom | Likely cause | First action |
|---|---|---|
| A user reads `/etc/passwd` | Path traversal via `join` | Resolve, then check the base with a separator |
| Works on Linux, fails on Windows | Hard-coded `/` or case assumptions | Use `node:path`, test on both |
| `ENOENT` only when started from another folder | Relative path depends on the working directory | Build paths from `import.meta.dirname` |
| `ERR_INVALID_URL_SCHEME` or odd characters | Mixing URL and path strings | Convert with `fileURLToPath` / `pathToFileURL` |

{{< part "impact" "What you can do now" >}}

- Build, take apart and compare paths with `node:path`, on any platform.
- Convert between file URLs and paths, and locate files relative to the module.
- Block path traversal, and use `node:os` for machine facts and temporary folders.

{{< callout type="exercise" title="Exercise: A safe download resolver" >}}
Write `resolveDownload(baseDir, requested)` that returns the **absolute path** of the requested file inside `baseDir`, and throws an `Error` with `code` `"EPATH"` when the request is not allowed. Reject: an empty string, any input containing a NUL byte (`"\0"`), absolute paths, paths that leave `baseDir` after resolving, and paths whose **real** location (after following symbolic links) is outside `baseDir`. Test with a temporary folder that contains a symbolic link pointing outside. Return the **real path** for allowed files.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { mkdtemp, mkdir, realpath, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

const reject = (message) => Object.assign(new Error(message), { code: "EPATH" });

async function resolveDownload(baseDir, requested) {
  if (typeof requested !== "string" || requested === "") throw reject("empty path");
  if (requested.includes("\0")) throw reject("NUL byte in path");
  if (path.isAbsolute(requested)) throw reject("absolute paths are not allowed");
  const root = await realpath(baseDir);
  const candidate = path.resolve(root, requested);
  if (!candidate.startsWith(root + path.sep)) throw reject("path escapes the base folder");
  let real;
  try {
    real = await realpath(candidate);              // follows symbolic links
  } catch (error) {
    if (error.code === "ENOENT") throw reject("no such file");
    throw error;
  }
  if (!real.startsWith(root + path.sep)) throw reject("link points outside the base folder");
  return real;
}

const base = await mkdtemp(path.join(tmpdir(), "dl-"));
const outside = await mkdtemp(path.join(tmpdir(), "outside-"));
await mkdir(path.join(base, "docs"));
await writeFile(path.join(base, "docs", "a.txt"), "ok");
await writeFile(path.join(outside, "secret.txt"), "secret");
await symlink(outside, path.join(base, "escape"));

assert.equal(await resolveDownload(base, "docs/a.txt"), path.join(await realpath(base), "docs", "a.txt"));
for (const bad of ["", "docs/a.txt\0.png", "/etc/passwd", "../x", "docs/../../x", "escape/secret.txt", "docs/missing.txt"]) {
  await assert.rejects(resolveDownload(base, bad), { code: "EPATH" }, JSON.stringify(bad));
}
console.log("only real files inside the base folder are served");
```

</details>

{{< quiz id="path1" q="Why is path.join(base, userInput) not enough to stay inside base?" options="Parts like .. can leave the folder, so check the resolved path|join always rejects ..|join cannot handle slashes" answer="0" explain="join normalises .. segments instead of rejecting them, so you must resolve the result and verify that it is still inside the base folder." >}}

**Further reading**

- [Node.js documentation: path](https://nodejs.org/api/path.html)
- [Node.js documentation: os](https://nodejs.org/api/os.html)
- [OWASP: Path Traversal](https://owasp.org/www-community/attacks/Path_Traversal)
