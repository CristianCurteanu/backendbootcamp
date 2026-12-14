---
title: "Directories and Traversal"
linkTitle: "Directories and Traversal"
description: "List and walk directories with readdir and opendir, handle symbolic links and large trees, and delete and copy trees without surprises."
weight: 3
---

{{< part "concept" "Why directory work needs a plan" >}}

Programs list folders to find uploads, clean old files, build indexes or report disk use. A directory is a list that the operating system gives in **no guaranteed order**, that may be **huge**, may change **while you read it**, and may contain **symbolic links** that loop back or lead out of the tree.

The tools:
- `readdir(dir)` returns names. With `{ withFileTypes: true }` it returns `Dirent` objects (`isFile()`, `isDirectory()`, `isSymbolicLink()`) without an extra `stat` call per entry. With `{ recursive: true }` it lists the whole tree.
- `opendir(dir)` returns a `Dir` that you read **one entry at a time** with `for await`. It uses constant memory, so it is the right choice for directories with millions of files.
- `stat` follows symbolic links, `lstat` describes the link itself.
- `cp(src, dest, { recursive: true })` copies a tree, and `rm(path, { recursive: true, force: true })` removes one.

A **walk** (depth-first traversal) is a small async generator. Write it once and reuse it: it keeps your code readable and lets the caller stop early.

{{< part "code" "List, walk and clean a tree" >}}

```js {output=auto}
import { cp, lstat, mkdir, mkdtemp, opendir, readdir, readFile, rm, stat, symlink, utimes, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, relative, sep } from "node:path";

const root = await mkdtemp(join(tmpdir(), "tree-"));
const files = { "a.txt": "A", "docs/b.md": "BB", "docs/deep/c.log": "CCC", "docs/deep/d.log": "DDDD", "empty/.keep": "" };
for (const [name, text] of Object.entries(files)) {
  await mkdir(join(root, name, ".."), { recursive: true });
  await writeFile(join(root, name), text);
}
await symlink(root, join(root, "docs", "loop"));                       // a link that points to the root: a cycle

console.log("names (unsorted order is not guaranteed, so we sort):", (await readdir(root)).sort());
const entries = await readdir(root, { withFileTypes: true });
console.log("types:", entries.map((e) => `${e.name}:${e.isDirectory() ? "dir" : e.isFile() ? "file" : "other"}`).sort().join(" "));
console.log("recursive list contains nested names:", (await readdir(root, { recursive: true })).includes(join("docs", "deep", "c.log")));

async function* walk(dir, { followLinks = false } = {}) {
  for await (const entry of await opendir(dir)) {                     // one entry at a time: constant memory
    const full = join(dir, entry.name);
    if (entry.isSymbolicLink() && !followLinks) { yield { path: full, type: "symlink" }; continue; }
    if (entry.isDirectory()) { yield { path: full, type: "directory" }; yield* walk(full, { followLinks }); }
    else yield { path: full, type: entry.isFile() ? "file" : "other" };
  }
}
const seen = [];
for await (const item of walk(root)) seen.push(`${item.type}:${relative(root, item.path).split(sep).join("/")}`);
console.log("walk without following links:", seen.sort());

const link = await lstat(join(root, "docs", "loop"));
console.log("lstat sees the link:", link.isSymbolicLink(), "| stat follows it:", (await stat(join(root, "docs", "loop"))).isDirectory());

let totalBytes = 0;
for await (const item of walk(root)) if (item.type === "file") totalBytes += (await stat(item.path)).size;
console.log("total size of all files:", totalBytes, "bytes");

// Remove files older than a cutoff.
const old = new Date("2020-01-01");
await utimes(join(root, "docs", "deep", "c.log"), old, old);
const cutoff = Date.now() - 365 * 24 * 3600 * 1000;
const removed = [];
for await (const item of walk(root)) {
  if (item.type === "file" && item.path.endsWith(".log") && (await stat(item.path)).mtimeMs < cutoff) { await rm(item.path); removed.push(relative(root, item.path).split(sep).join("/")); }
}
console.log("removed old logs:", removed);

const copy = await mkdtemp(join(tmpdir(), "copy-"));
await cp(join(root, "docs", "deep"), join(copy, "deep"), { recursive: true });
console.log("copied tree:", (await readdir(join(copy, "deep"))).sort(), "| content kept:", await readFile(join(copy, "deep", "d.log"), "utf8"));

const outside = await mkdtemp(join(tmpdir(), "outside-"));
await writeFile(join(outside, "precious.txt"), "keep me");
await symlink(outside, join(root, "docs", "to-outside"));
await rm(root, { recursive: true, force: true });
await rm(copy, { recursive: true, force: true });
console.log("tree removed:", await stat(root).then(() => false, () => true), "| the file behind the link survived:", await readFile(join(outside, "precious.txt"), "utf8"));
await rm(outside, { recursive: true, force: true });
```

```text {filename="Output"}
names (unsorted order is not guaranteed, so we sort): [ 'a.txt', 'docs', 'empty' ]
types: a.txt:file docs:dir empty:dir
recursive list contains nested names: true
walk without following links: [
  'directory:docs',
  'directory:docs/deep',
  'directory:empty',
  'file:a.txt',
  'file:docs/b.md',
  'file:docs/deep/c.log',
  'file:docs/deep/d.log',
  'file:empty/.keep',
  'symlink:docs/loop'
]
lstat sees the link: true | stat follows it: true
total size of all files: 10 bytes
removed old logs: [ 'docs/deep/c.log' ]
copied tree: [ 'd.log' ] | content kept: DDDD
tree removed: true | the file behind the link survived: keep me
```

Read the results:
- `readdir` order is not defined, so the code sorts before it prints. Never depend on it.
- The `loop` link points to the root. The walk **reported it and did not follow it**, so it stopped. Following it would have run forever (until the path became too long).
- `lstat` described the link itself, and `stat` described its target.
- `rm` with `recursive` removes the link and not the folder it points to.

{{< part "ops" "Walking trees in production" >}}

- **Do not follow symbolic links by default.** Cycles loop forever, and links can lead anywhere the process can read, including outside the intended folder. If you must follow, track visited real paths (`realpath`) and set a maximum depth.
- **Use `opendir` or a streaming walk for big folders.** `readdir` builds the whole array in memory. A folder with ten million files makes that array very large and the call slow.
- **Do not trust the order.** Sort for stable output, and sort by a stable key (name or modification time) for tests.
- **The tree changes while you walk.** Files can appear, vanish or be renamed. Expect `ENOENT` from a `stat` of an entry that you just listed, and treat it as "already gone".
- **Limit concurrency when you touch many files.** Do not `Promise.all` over thousands of `stat` calls. Process in small batches.
- **Be careful with `rm -rf` logic.** Check the path before you delete: it must be inside the intended folder, not empty, and not `/` or the home folder. A bug that builds the path from an empty variable has deleted more than one home directory.
- **Delete by age or size with a dry run first.** Log what you would delete, review the list, then enable the real deletion. Keep a grace period for deleted data when you can.
- **Prefer `rm` over a manual delete walk.** `rm(path, { recursive: true, force: true })` handles nested folders and read-only entries in one call, and does not follow links.
- **Use `cp` for copies,** and check the options (`dereference`, `errorOnExist`, `force`, `filter`). It is stable in current Node.js releases.
- **Disk usage is not the sum of sizes.** Sparse files, hard links and block sizes make `du` and the sum of `size` differ. For quota decisions, use `statfs` or the platform's tools.
- **Glob patterns:** `fs.glob` exists in recent Node.js releases but may be marked experimental. Check your version, or use a small, tested library for patterns such as `**/*.log`.

| Symptom | Likely cause | First action |
|---|---|---|
| The walk never ends | A symbolic link cycle | Do not follow links, or track visited real paths |
| Memory spikes when listing a folder | `readdir` of a huge directory | Use `opendir` and process entries one by one |
| `ENOENT` for a file that was just listed | The tree changed during the walk | Treat it as gone and continue |
| Everything under `/home` was deleted | A path built from an empty or wrong variable | Validate the target before `rm`, run a dry run first |

{{< part "impact" "What you can do now" >}}

- List directories with names, typed entries and recursion, and walk trees with an async generator.
- Handle symbolic links, cycles, large folders and changing trees.
- Copy and remove trees safely, with dry runs and path checks.

{{< callout type="exercise" title="Exercise: Find the largest files" >}}
Write `async function largestFiles(dir, count)` that walks `dir` (not following symbolic links) and returns the `count` largest regular files as `[{ path, size }]`, **relative to `dir`, with `/` separators**, sorted by size (descending) and then by path. Keep **only `count` candidates in memory** while walking (do not collect all files). Test with a temporary tree that includes a symbolic link to a big file outside the tree, which must not be counted.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { mkdir, mkdtemp, opendir, stat, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, relative, sep } from "node:path";

async function* walkFiles(dir) {
  for await (const entry of await opendir(dir)) {
    const full = join(dir, entry.name);
    if (entry.isSymbolicLink()) continue;
    if (entry.isDirectory()) yield* walkFiles(full);
    else if (entry.isFile()) yield full;
  }
}

async function largestFiles(dir, count) {
  const best = [];                                         // never more than `count` items
  for await (const file of walkFiles(dir)) {
    const { size } = await stat(file);
    best.push({ path: relative(dir, file).split(sep).join("/"), size });
    best.sort((a, b) => b.size - a.size || (a.path < b.path ? -1 : 1));
    if (best.length > count) best.pop();
  }
  return best;
}

const root = await mkdtemp(join(tmpdir(), "big-"));
const outside = await mkdtemp(join(tmpdir(), "outside-"));
await mkdir(join(root, "x", "y"), { recursive: true });
const sizes = { "a.bin": 10, "x/b.bin": 300, "x/y/c.bin": 300, "x/y/d.bin": 5 };
for (const [name, size] of Object.entries(sizes)) await writeFile(join(root, name), Buffer.alloc(size));
await writeFile(join(outside, "huge.bin"), Buffer.alloc(100_000));
await symlink(join(outside, "huge.bin"), join(root, "link.bin"));
await symlink(outside, join(root, "linkdir"));

assert.deepEqual(await largestFiles(root, 3), [
  { path: "x/b.bin", size: 300 },
  { path: "x/y/c.bin", size: 300 },
  { path: "a.bin", size: 10 },
]);
assert.deepEqual(await largestFiles(root, 0), []);
assert.equal((await largestFiles(root, 100)).length, 4);
console.log("largest files found without following links");
```

</details>

{{< quiz id="dir1" q="Why should a directory walk not follow symbolic links by default?" options="Links can form cycles or lead outside the tree|Links are not files|Links are always empty" answer="0" explain="A link to a parent folder makes the walk loop forever, and a link can point anywhere the process can read." >}}

**Further reading**

- [Node.js documentation: fsPromises.readdir](https://nodejs.org/api/fs.html#fspromisesreaddirpath-options)
- [Node.js documentation: fsPromises.opendir](https://nodejs.org/api/fs.html#fspromisesopendirpath-options)
- [Node.js documentation: fsPromises.cp](https://nodejs.org/api/fs.html#fspromisescpsrc-dest-options)
