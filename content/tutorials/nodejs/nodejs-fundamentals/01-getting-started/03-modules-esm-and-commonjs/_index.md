---
title: "Modules, ESM and CommonJS"
linkTitle: "Modules, ESM and CommonJS"
description: "Split code into modules with import and export, understand the difference between ES modules and CommonJS, and avoid the errors that mixing them causes."
weight: 3
---

{{< part "concept" "Why modules, and why two kinds" >}}

A program that lives in one file becomes hard to read, test and share. **Modules** split code into files. Each file has its own scope, and it chooses what to **export** and what to **import**.

Node.js has two module systems, because it was created before JavaScript had one:
- **CommonJS (CJS)**, the original: `const fs = require("fs")` and `module.exports = ...`. It loads files **synchronously**.
- **ES modules (ESM)**, the standard: `import fs from "node:fs"` and `export const x = 1`. It loads files **asynchronously** and supports top-level `await`.

New code should use **ESM**. You still meet CommonJS in older packages and tools, so you need to read both.

Node.js decides which system a file uses from, in order: the extension (`.mjs` is ESM, `.cjs` is CommonJS), then the `"type"` field of the nearest `package.json` (`"module"` or `"commonjs"`, which is the default for `.js`). When you mix the two wrongly, you get errors such as `require is not defined in ES module scope`.

Import and export in ES modules are checked before the code runs, while require loads CommonJS modules at run time.

```mermaid
flowchart LR
  A["math.mjs: export function add"] -->|"import { add } from ./math.mjs"| B["app.mjs"]
  C["legacy.cjs: module.exports"] -->|"require('./legacy.cjs')"| D["old-app.cjs"]
```

{{< part "code" "The same module in both systems" >}}

The block builds a small project in a temporary folder with files of both kinds, runs them, and prints what happens.

```js {output=auto}
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "mods-"));
const write = (name, text) => writeFileSync(join(dir, name), text);
const run = (file) => spawnSync(process.execPath, [join(dir, file)], { encoding: "utf8" });

write("package.json", JSON.stringify({ type: "module" }));
write("math.js", "export const add = (a, b) => a + b;\nexport default function double(n) { return n * 2; }\n");
write("main.js", 'import double, { add } from "./math.js";\nconsole.log("esm:", add(2, 3), double(4));\n');
write("legacy.cjs", 'const total = [1, 2, 3].reduce((a, b) => a + b, 0);\nmodule.exports = { total };\n');
write("uses-cjs.js", 'import legacy from "./legacy.cjs";\nconsole.log("esm imports cjs:", legacy.total);\n');
write("bad.js", 'const fs = require("node:fs");\nconsole.log(typeof fs);\n');
write("meta.js", 'console.log("top-level await:", await Promise.resolve("works"));\nconsole.log("dirname ends with mods-:", import.meta.dirname.includes("mods-"));\n');

for (const file of ["main.js", "uses-cjs.js", "meta.js"]) console.log(run(file).stdout.trim());

const bad = run("bad.js");
console.log("require in ESM -> exit", bad.status, "|", bad.stderr.split("\n").find((line) => line.includes("ReferenceError")));
```

```text {filename="Output"}
esm: 5 8
esm imports cjs: 6
top-level await: works
dirname ends with mods-: true
require in ESM -> exit 1 | ReferenceError: require is not defined in ES module scope, you can use import instead
```

Read the results:
- `export` marks what other files may import. A **named export** (`add`) is imported with braces. The **default export** (`double`) is imported without braces.
- An ES module can import a CommonJS file. The value of `module.exports` becomes the default import.
- Top-level `await` and `import.meta.dirname` work only in ES modules.
- `require` does not exist in an ES module, so the last file failed.

{{< part "ops" "Module habits that avoid trouble" >}}

- **Choose ESM for new projects.** Set `"type": "module"` in `package.json`. Use `.cjs` only for files that must be CommonJS.
- **Write file extensions in relative imports.** ESM requires `./math.js`, not `./math`. Use the `node:` prefix for built-in modules (`node:fs`), so that nobody can confuse them with an npm package.
- **Prefer named exports.** They are easier to search and to refactor, and tools can remove the unused ones.
- **Avoid circular imports.** If `a` imports `b` and `b` imports `a`, one of them sees an incomplete module. Move the shared code to a third file.
- **Modules run once.** The first import runs the file, and every later import gets the same, cached exports. A module-level variable is therefore shared state in the whole process.
- **Importing has side effects.** Code at the top level of a module runs on import. Keep it free of work such as opening connections, so that tests can import the file safely.
- **Dynamic `import()` loads code on demand** and works in both systems. Use it for optional features.
- **Do not load user-controlled paths.** `import(userInput)` can run arbitrary code. Never do it with untrusted input.
- **The `exports` field in `package.json`** decides what other projects can import from your package. Anything not listed is private.

| Symptom | Likely cause | First action |
|---|---|---|
| `require is not defined in ES module scope` | `require` in an ES module | Use `import`, or rename the file to `.cjs` |
| `Cannot use import statement outside a module` | CommonJS file uses `import` | Set `"type": "module"`, or use `.mjs` |
| `ERR_MODULE_NOT_FOUND` for `./util` | Missing extension in an ESM import | Write `./util.js` |
| `undefined` for an imported value | Default vs named export mismatch | Check how the file exports it |

{{< part "impact" "What you can do now" >}}

- Split a program into modules with named and default exports.
- Tell which module system a file uses, and fix the common mixing errors.
- Apply habits that keep imports predictable and safe.

{{< callout type="exercise" title="Exercise: Build a module and import it" >}}
Using a temporary folder, write a module `slug.js` (ESM) that exports a **named** function `slugify(text)` (lower case, letters and digits only, other runs of characters become a single `-`, no leading or trailing `-`) and a **default** export `isSlug(text)`. Write a second file that imports both and prints results, run it with `process.execPath`, and check the output.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "slug-"));
writeFileSync(join(dir, "package.json"), '{"type":"module"}');
writeFileSync(join(dir, "slug.js"), `
export function slugify(text) {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
}
export default function isSlug(text) {
  return text === slugify(text) && text !== "";
}
`);
writeFileSync(join(dir, "main.js"), `
import isSlug, { slugify } from "./slug.js";
const s = slugify("  Hello, World! 2025 ");
console.log(s, isSlug(s), isSlug("Not A Slug"));
`);
const out = execFileSync(process.execPath, [join(dir, "main.js")], { encoding: "utf8" }).trim();
assert.equal(out, "hello-world-2025 true false");
console.log(out);
```

</details>

{{< quiz id="esm1" q="Which statement is true for ES modules but not for CommonJS?" options="Top-level await works|require is available|They load files synchronously" answer="0" explain="ES modules support top-level await because they load asynchronously, and they use import instead of require." >}}

**Further reading**

- [Node.js documentation: Modules, ECMAScript modules](https://nodejs.org/api/esm.html)
- [Node.js documentation: Modules, CommonJS modules](https://nodejs.org/api/modules.html)
- [Node.js documentation: Modules, packages](https://nodejs.org/api/packages.html)
