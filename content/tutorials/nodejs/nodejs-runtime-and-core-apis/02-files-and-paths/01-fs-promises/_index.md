---
title: "The fs/promises API"
linkTitle: "The fs/promises API"
description: "Read, write, copy, move and remove files with node:fs/promises, handle error codes, use file handles and flags, and write files atomically."
weight: 1
---

{{< part "concept" "Why files need care" >}}

A file looks simple: bytes with a name. In a service, files are where many subtle failures live: another process changes a file while you read it, the disk is full halfway through a write, the path does not exist, you have no permission, or a crash leaves a half-written file that the next start reads as valid data.

Node.js offers three styles for the same operations: callbacks (`fs.readFile`), synchronous (`fs.readFileSync`) and **promises** (`node:fs/promises`). Use the promise API in services. It does not block the event loop (the work runs in the libuv thread pool), and it works with `async` and `await`.

The core operations:
- `readFile(path, encoding)` and `writeFile(path, data, options)`, `appendFile`.
- `stat` (size, times, type, mode), `access` (can I use it?), `mkdir` (with `recursive: true`), `rm` (with `recursive` and `force`), `rename`, `copyFile`.
- `open(path, flags)`, which returns a **`FileHandle`** for partial reads and writes, and must be **closed**.

Failures are exceptions with a **`code`**: `ENOENT` (not found), `EEXIST` (already exists), `EACCES` (permission), `EISDIR`, `ENOTEMPTY`, `ENOSPC` (disk full). Check `error.code`, not the message.

{{< part "code" "The everyday operations, errors and an atomic write" >}}

```js {output=auto}
import { appendFile, copyFile, mkdtemp, mkdir, open, readFile, rename, rm, stat, writeFile, access, chmod } from "node:fs/promises";
import { constants } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = await mkdtemp(join(tmpdir(), "fs-"));
const file = join(dir, "notes.txt");

await writeFile(file, "first line\n");
await appendFile(file, "second line\n");
console.log("read back:", JSON.stringify(await readFile(file, "utf8")));
console.log("without an encoding you get a Buffer:", (await readFile(file)).constructor.name, (await readFile(file)).length, "bytes");

const info = await stat(file);
console.log("stat:", { isFile: info.isFile(), size: info.size, isDirectory: info.isDirectory() });

for (const attempt of [() => readFile(join(dir, "missing.txt")), () => mkdir(dir), () => readFile(dir), () => rm(join(dir, "nope"))]) {
  try { await attempt(); console.log("no error"); } catch (error) { console.log("error code:", error.code); }
}
await rm(join(dir, "nope"), { force: true });
console.log("rm with force ignores a missing file");

await mkdir(join(dir, "a", "b", "c"), { recursive: true });
console.log("recursive mkdir created:", (await stat(join(dir, "a", "b", "c"))).isDirectory());

try {
  await writeFile(file, "exclusive", { flag: "wx" });          // 'x' fails if the file exists
} catch (error) {
  console.log("flag wx on an existing file:", error.code);
}

const handle = await open(file, "r");
try {
  const { bytesRead, buffer } = await handle.read(Buffer.alloc(5), 0, 5, 0);
  console.log("partial read:", buffer.toString("utf8", 0, bytesRead));
} finally {
  await handle.close();                                         // always close a handle
}

await chmod(file, 0o600);
console.log("mode after chmod:", ((await stat(file)).mode & 0o777).toString(8));

try { await access(file, constants.X_OK); } catch (error) { console.log("access X_OK:", error.code);  }

// Atomic write: write a temporary file, then rename over the target.
async function writeFileAtomic(target, text) {
  const temporary = `${target}.${process.pid}.tmp`;
  await writeFile(temporary, text, { mode: 0o600 });
  await rename(temporary, target);                              // atomic on the same file system
}
await writeFileAtomic(file, "replaced completely\n");
console.log("after atomic write:", JSON.stringify(await readFile(file, "utf8")));

await copyFile(file, join(dir, "copy.txt"), constants.COPYFILE_EXCL);
try { await copyFile(file, join(dir, "copy.txt"), constants.COPYFILE_EXCL); } catch (error) { console.log("copy over an existing file with EXCL:", error.code); }

await rm(dir, { recursive: true, force: true });
console.log("cleaned up:", await access(dir).then(() => false, () => true));
```

```text {filename="Output"}
read back: "first line\nsecond line\n"
without an encoding you get a Buffer: Buffer 23 bytes
stat: { isFile: true, size: 23, isDirectory: false }
error code: ENOENT
error code: EEXIST
error code: EISDIR
error code: ENOENT
rm with force ignores a missing file
recursive mkdir created: true
flag wx on an existing file: EEXIST
partial read: first
mode after chmod: 600
access X_OK: EACCES
after atomic write: "replaced completely\n"
copy over an existing file with EXCL: EEXIST
cleaned up: true
```

Read the results:
- `readFile` with an encoding returns a string, and without one returns a `Buffer`.
- Each failure has a stable `code`. The flags `wx` and `COPYFILE_EXCL` turn "do not overwrite" into an error you can handle.
- The atomic write used a temporary file and `rename`, so a reader sees either the old content or the new content, never a mixture.

{{< part "ops" "Files in production" >}}

- **Never use the `Sync` functions in request handlers.** `readFileSync` blocks every other request. They are fine in start-up code and scripts.
- **Do not read huge files into memory.** `readFile` loads everything. For anything that can grow (logs, uploads, exports), use streams (the next module).
- **Write atomically for data that must not be half-written** (configuration, state, reports): temporary file in the **same directory**, `fsync` if you need durability (`handle.sync()`), then `rename`. A rename across file systems is not atomic.
- **Do not check, then act.** `if (await exists(path)) await readFile(path)` has a race: the file can disappear in between (a **time-of-check to time-of-use** bug, TOCTOU). Just do the operation and handle `ENOENT`. Use flags such as `wx` for "create only if new".
- **Always close file handles.** Use `try`/`finally`, or `await using` where your Node.js version supports it. Leaked handles end in `EMFILE: too many open files`.
- **Set safe permissions.** Files that hold secrets get mode `0o600`. Note that `mode` in `writeFile` is reduced by the process `umask`, and applies only when the file is **created**. Use `chmod` to be certain.
- **Handle `ENOSPC` and `EMFILE` as operational errors.** A full disk or too many open files is a normal production event. Log it clearly, and fail the operation, not the whole process.
- **Limit concurrency.** Opening 10,000 files at once with `Promise.all` hits `EMFILE` and floods the thread pool. Use a worker pool (the concurrency lesson of the first tutorial).
- **Encoding matters.** Always pass `"utf8"` for text. A file with a byte-order mark (BOM) or another encoding needs explicit handling.
- **Keep paths out of user control.** The next lessons show how a user-supplied path can escape the folder you intended.
- **Back up and test restores.** Files on one disk are one failure away from lost. State that matters belongs in a database or object storage.

| Symptom | Likely cause | First action |
|---|---|---|
| `ENOENT: no such file or directory` | Wrong path or working directory | Print the resolved absolute path |
| `EMFILE: too many open files` | Leaked handles or too much parallelism | Close handles, limit concurrency |
| `EACCES: permission denied` | The process user lacks rights | Check owner, mode and the user the service runs as |
| A reader sees a truncated file | A non-atomic write | Write to a temporary file, then rename |
| `ENOSPC` | The disk or quota is full | Free space, alert on disk usage |

{{< part "impact" "What you can do now" >}}

- Use `node:fs/promises` for reading, writing, copying, moving and removing files.
- Handle failures by `error.code`, and use flags and atomic writes to avoid races and half-written files.
- Close handles, limit concurrency, and set safe permissions.

{{< callout type="exercise" title="Exercise: A safe JSON store" >}}
Write `createJsonStore(path)` with `async load()` and `async save(data)`. `load` returns `{}` when the file does not exist (`ENOENT`), parses the JSON otherwise, and throws an `Error` whose message starts with `corrupt store:` (with the parse error as `cause`) for invalid JSON. `save` writes **atomically** (temporary file in the same folder, then `rename`) with mode `0o600`. Test: first load is `{}`; saving then loading returns the data; a corrupt file is reported; and no `.tmp` file is left behind.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { mkdtemp, readdir, readFile, rename, rm, stat, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { basename, dirname, join } from "node:path";

function createJsonStore(path) {
  return {
    async load() {
      let text;
      try {
        text = await readFile(path, "utf8");
      } catch (error) {
        if (error.code === "ENOENT") return {};
        throw error;
      }
      try {
        return JSON.parse(text);
      } catch (error) {
        throw new Error(`corrupt store: ${basename(path)}`, { cause: error });
      }
    },
    async save(data) {
      const temporary = join(dirname(path), `.${basename(path)}.${process.pid}.tmp`);
      await writeFile(temporary, JSON.stringify(data, null, 2), { mode: 0o600 });
      await rename(temporary, path);
    },
  };
}

const dir = await mkdtemp(join(tmpdir(), "store-"));
const path = join(dir, "state.json");
const store = createJsonStore(path);
assert.deepEqual(await store.load(), {});
await store.save({ visits: 3, tags: ["a"] });
assert.deepEqual(await store.load(), { visits: 3, tags: ["a"] });
assert.equal(((await stat(path)).mode & 0o777).toString(8), "600");
assert.deepEqual(await readdir(dir), ["state.json"]);
await writeFile(path, "{not json");
await assert.rejects(store.load(), (error) => error.message === "corrupt store: state.json" && error.cause instanceof SyntaxError);
await rm(dir, { recursive: true });
console.log("the store loads, saves atomically and reports corruption");
```

</details>

{{< quiz id="fs1" q="Why is check-then-act (exists, then read) unsafe?" options="The file can change between the check and the use|exists is not available in Node.js|It is slower than reading" answer="0" explain="Between the check and the operation another process can remove or create the file, so just perform the operation and handle the error code." >}}

**Further reading**

- [Node.js documentation: File system, Promises API](https://nodejs.org/api/fs.html#promises-api)
- [Node.js documentation: File system flags](https://nodejs.org/api/fs.html#file-system-flags)
- [Node.js documentation: Common System Errors](https://nodejs.org/api/errors.html#common-system-errors)
