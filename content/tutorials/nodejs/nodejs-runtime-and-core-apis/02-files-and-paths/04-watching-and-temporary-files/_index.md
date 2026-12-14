---
title: "Watching Files and Temporary Files"
linkTitle: "Watching Files and Temporary Files"
description: "React to file changes with fs.watch and its limits, create temporary files and folders safely, and coordinate processes with lock files."
weight: 4
---

{{< part "concept" "Why watching and temporary files belong together" >}}

Two jobs come up again and again around files. First, a program must **react to changes**: reload a configuration, rebuild on save, pick up files that another process drops in an inbox folder. Second, a program needs **scratch space**: a place for partial results, uploads that are not yet validated, or files shared with a child process.

**Watching** uses the operating system's notification facility (inotify on Linux, FSEvents on macOS, `ReadDirectoryChangesW` on Windows). `fs.watch` gives you events (`rename` and `change`) with a file name. These events are **hints**, not a log: they can arrive twice, merge, or in a different shape on each platform, and the file name may be missing. So a watcher should treat an event as "something changed here, look again" and then **read the current state**.

**Temporary files** need three properties: a **unique name** that nobody can guess (or an attacker could create a link there first), **private permissions**, and **cleanup** even when the program fails. `mkdtemp` creates a new folder with a random suffix and mode `0700`. Files created with the `wx` flag fail if they already exist.

{{< part "code" "Watch a folder, debounce, and use private temporary space" >}}

### Watch a folder and debounce

Events are collected until the folder has been quiet for a moment.

```js {output=auto}
import { watch } from "node:fs";
import { mkdtemp, open, readFile, rename, rm, stat, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const dir = await mkdtemp(join(tmpdir(), "watch-"));
console.log("mkdtemp folder is private (mode 700):", ((await stat(dir)).mode & 0o777).toString(8));

// Collect events, then react once things have been quiet for a short time (debounce).
const names = new Set();
let settled;
const quiet = new Promise((resolve) => { settled = resolve; });
let timer;
const watcher = watch(dir, (eventType, filename) => {
  if (filename) names.add(filename);
  clearTimeout(timer);
  timer = setTimeout(settled, 100);
});
await sleep(50);                                              // let the watcher start

await writeFile(join(dir, "inbox.json"), '{"n":1}');
await writeFile(join(dir, "inbox.json"), '{"n":2}');           // two writes may produce several events
await writeFile(join(dir, "other.txt"), "x");
await quiet;
watcher.close();
console.log("changed names (a set, so duplicates are merged):", [...names].sort());
console.log("read the current state instead of trusting the event:", await readFile(join(dir, "inbox.json"), "utf8"));

```

### Hand over files and take a lock

Write under a hidden name and rename, and use exclusive creation as a lock.

```js {cont=true}
// A safe way to hand over files: write under a hidden temporary name, then rename into the inbox.
await writeFile(join(dir, ".incoming.tmp"), "complete content");
await rename(join(dir, ".incoming.tmp"), join(dir, "ready.txt"));
console.log("readers should ignore dot-files and tmp names, and see only complete files");

// A lock file: 'wx' succeeds for exactly one process.
const lockPath = join(dir, "job.lock");
async function acquire() {
  try {
    const handle = await open(lockPath, "wx");
    await handle.writeFile(String(process.pid));
    await handle.close();
    return true;
  } catch (error) {
    if (error.code === "EEXIST") return false;
    throw error;
  }
}
console.log("first caller gets the lock:", await acquire());
console.log("second caller does not:", await acquire());
await rm(lockPath);
console.log("after release it can be taken again:", await acquire());

```

### Clean up in finally

A helper removes the temporary folder even when the work fails.

```js {cont=true}
// Cleanup in finally, so the folder is removed even when work fails.
async function withTempDir(work) {
  const scratch = await mkdtemp(join(tmpdir(), "scratch-"));
  try { return await work(scratch); } finally { await rm(scratch, { recursive: true, force: true }); }
}
let seen;
await withTempDir(async (scratch) => { seen = scratch; await writeFile(join(scratch, "part.txt"), "partial"); throw new Error("work failed"); }).catch((error) => console.log("work failed:", error.message));
console.log("scratch folder is gone anyway:", await stat(seen).then(() => false, (error) => error.code === "ENOENT"));
await rm(dir, { recursive: true, force: true });
```

```text {filename="Output"}
mkdtemp folder is private (mode 700): 700
changed names (a set, so duplicates are merged): [ 'inbox.json', 'other.txt' ]
read the current state instead of trusting the event: {"n":2}
readers should ignore dot-files and tmp names, and see only complete files
first caller gets the lock: true
second caller does not: false
after release it can be taken again: true
work failed: work failed
scratch folder is gone anyway: true
```

Read the results:
- Several writes produced events, and the program merged them: it collected names and acted **once after a quiet period** (a **debounce**), then read the file to learn the real content.
- The hidden temporary name plus `rename` means that a reader of the inbox never sees a half-written file.
- The lock file worked because `wx` is atomic: of two callers, exactly one succeeds.
- `withTempDir` removed the folder although the work threw.

{{< part "ops" "Watchers, locks and scratch space in production" >}}

- **Watching is best-effort.** Events can be lost (queue overflow), duplicated or coalesced, and they behave differently on network file systems (NFS, SMB) and in some container volumes, where they may not arrive at all. For important inboxes, **also poll** on an interval as a safety net, and make processing **idempotent**.
- **Debounce and then re-read.** Editors and tools write files in several steps. Wait for a quiet period, check that the file is complete (a rename-into-place convention, a size that has stopped changing, or a marker file), then process.
- **Use `node --watch` for development only.** It restarts your program when imported files change. It is not a production deployment mechanism.
- **Watch the folder, not the file,** when a file is replaced with `rename`. A watcher on the old file can go blind after the replacement. Compare with `rename` patterns of editors that save by writing a new file.
- **Limits exist.** inotify has a per-user limit on watchers (`fs.inotify.max_user_watches`). Watching a very large tree can fail with `ENOSPC`. Watch narrowly.
- **Close watchers on shutdown,** or they keep the process alive. Pass `{ persistent: false }` for a background watcher, or call `close()`. Pass an `AbortSignal` with `signal` to cancel.
- **Temporary names must be unpredictable.** Never use `"/tmp/myapp.tmp"`: on a shared machine another user can create that name first as a link and trick your program into overwriting something else. Use `mkdtemp`, and create files inside with `wx`.
- **Clean up on every exit path:** `finally`, and on `SIGTERM`. For crash leftovers, run a janitor at start-up that removes old scratch folders (by prefix and age).
- **Put scratch space on the same file system as the target** when you plan to `rename` into place. A rename across file systems fails with `EXDEV`, and then you must copy and delete.
- **Lock files are advisory and can go stale.** A crashed process leaves its lock behind. Store the PID and a timestamp, and have a policy to detect and break stale locks. For critical coordination, use the database or a proper distributed lock, not a file.
- **Protect sensitive scratch data.** Files with personal data or secrets in the temporary folder should have mode `0o600`, be deleted promptly, and not be put in a shared folder such as a world-readable `/tmp` subfolder with predictable names.
- **Disk space.** Temporary data fills disks. Set quotas, use a separate volume, and alert on usage. In containers, `/tmp` may live in the container's writable layer or in memory (`tmpfs`), which counts against the memory limit.

| Symptom | Likely cause | First action |
|---|---|---|
| Events fire twice, or with a `null` file name | Normal platform behaviour | Debounce, and read the current state |
| No events in a container with a mounted volume | The file system does not deliver notifications | Poll, or watch inside the container's own storage |
| `ENOSPC: System limit for number of file watchers reached` | inotify watch limit | Watch fewer paths, or raise `fs.inotify.max_user_watches` |
| A job never runs again after a crash | A stale lock file | Store the PID and age in the lock, and break stale locks |
| `EXDEV: cross-device link not permitted` | `rename` across file systems | Create the temporary file next to the target |

{{< part "impact" "What you can do now" >}}

- Use `fs.watch` with a debounce, and re-read state instead of trusting events.
- Create private scratch space with `mkdtemp`, hand files over with a rename, and clean up on every path.
- Use exclusive-create lock files, and know why they are only a simple tool.

{{< callout type="exercise" title="Exercise: A debounced watcher" >}}
Write `watchSettled(dir, quietMs, signal)` that resolves with a **sorted array of the file names** that changed in `dir`, once `quietMs` milliseconds have passed without any event, and rejects with an `AbortError` if `signal` aborts first. The watcher must be **closed** in both cases. Test: write two files shortly after each other and get both names; and test that an already-aborted signal rejects and that nothing remains open (a second call afterwards still works).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { watch } from "node:fs";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

function watchSettled(dir, quietMs, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(Object.assign(new Error("aborted"), { name: "AbortError" }));
    const names = new Set();
    let timer;
    const watcher = watch(dir, (_event, filename) => {
      if (filename) names.add(filename);
      clearTimeout(timer);
      timer = setTimeout(() => finish(null), quietMs);
    });
    const onAbort = () => finish(Object.assign(new Error("aborted"), { name: "AbortError" }));
    const finish = (error) => {
      clearTimeout(timer);
      watcher.close();
      signal?.removeEventListener("abort", onAbort);
      if (error) reject(error); else resolve([...names].sort());
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

const dir = await mkdtemp(join(tmpdir(), "settle-"));
const pending = watchSettled(dir, 80);
await sleep(50);
await writeFile(join(dir, "b.txt"), "1");
await sleep(10);
await writeFile(join(dir, "a.txt"), "2");
assert.deepEqual(await pending, ["a.txt", "b.txt"]);

await assert.rejects(watchSettled(dir, 50, AbortSignal.abort()), { name: "AbortError" });

const controller = new AbortController();
const cancelled = watchSettled(dir, 5000, controller.signal);
setTimeout(() => controller.abort(), 20);
await assert.rejects(cancelled, { name: "AbortError" });

const again = watchSettled(dir, 50);
await sleep(30);
await writeFile(join(dir, "c.txt"), "3");
assert.deepEqual(await again, ["c.txt"]);
await rm(dir, { recursive: true });
console.log("the watcher settles, aborts, and closes itself");
```

</details>

{{< quiz id="watch1" q="How should a program treat an fs.watch event?" options="As a hint to look again and read the current state|As a reliable log of every change|As proof that the file is complete" answer="0" explain="Watch events can be duplicated, merged or lost, so react by re-reading the real state, ideally after a short quiet period." >}}

**Further reading**

- [Node.js documentation: fs.watch](https://nodejs.org/api/fs.html#fswatchfilename-options-listener)
- [Node.js documentation: fsPromises.mkdtemp](https://nodejs.org/api/fs.html#fspromisesmkdtempprefix-options)
- [Node.js documentation: node --watch](https://nodejs.org/api/cli.html#--watch)
