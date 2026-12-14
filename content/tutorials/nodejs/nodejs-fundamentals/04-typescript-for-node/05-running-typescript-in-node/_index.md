---
title: "Running TypeScript in Node.js"
linkTitle: "Running TypeScript in Node.js"
description: "Run TypeScript directly with Node.js type stripping, know which syntax it cannot handle, and set up tsc for type checking and for a production build."
weight: 5
---

{{< part "concept" "Why there are three jobs" >}}

A TypeScript project has three separate jobs, and mixing them up causes most of the confusion:
1. **Type checking**: find type errors. Only `tsc` does this (`tsc --noEmit`).
2. **Running**: execute the program. Node.js needs JavaScript, so something must remove the types.
3. **Building**: produce JavaScript files for production, usually with `tsc`, and often with declaration files for libraries.

Modern Node.js can do job 2 alone. **Type stripping** (enabled by default in recent Node.js 22 releases and in Node.js 24) runs `node app.ts` by **erasing the type syntax** and running what remains. It does **not** check types, and it does not rewrite code, so it can only handle syntax that is purely a type annotation. These need more than erasing, so Node.js rejects them by default: `enum`, `namespace` with code, class **parameter properties** (`constructor(private x: number)`), and import aliases.

Because Node.js reads the file as written, you also follow its module rules: write the real file extension in imports (`./util.ts`), use `import type` for type-only imports, and keep the module type consistent with `package.json`.

Type checking and running are separate: tsc checks types, and Node strips the type annotations to run the file.

```mermaid
flowchart LR
  A["app.ts"] -->|"tsc --noEmit: type check only"| B["Errors or OK"]
  A -->|"node app.ts: strip types"| C["JavaScript runs"]
```

{{< part "code" "Run, type-check and understand the limits" >}}

First, a TypeScript file with an ES module import, run by Node.js directly. The program writes two files to a temporary folder and runs them as a terminal would.

```js {output=auto}
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "ts-"));
const write = (name, text) => writeFileSync(join(dir, name), text);
const run = (file) => spawnSync(process.execPath, ["--disable-warning=ExperimentalWarning", join(dir, file)], { encoding: "utf8" });

write("package.json", '{ "type": "module" }');
write("math.ts", "export interface Point { x: number; y: number }\nexport const dist = (a: Point, b: Point): number => Math.hypot(a.x - b.x, a.y - b.y);\n");
write("main.ts", 'import { dist, type Point } from "./math.ts";\nconst a: Point = { x: 0, y: 0 };\nconsole.log("distance:", dist(a, { x: 3, y: 4 }));\n');
console.log(run("main.ts").stdout.trim());

write("enum.ts", "enum Color { Red, Green }\nconsole.log(Color.Green);\n");
const enumRun = run("enum.ts");
console.log("enum ->", enumRun.status, "|", enumRun.stderr.split("\n").find((line) => line.includes("Error")));

write("param.ts", "class User { constructor(private name: string) {} }\nconsole.log(new User('x'));\n");
const paramRun = run("param.ts");
console.log("parameter property ->", paramRun.status, "|", paramRun.stderr.split("\n").find((line) => line.includes("Error")));

write("types-only.ts", 'const n: number = "not a number";\nconsole.log("runs anyway, no type check:", n);\n');
console.log(run("types-only.ts").stdout.trim());
```

```text {filename="Output"}
distance: 5
enum -> 1 | SyntaxError [ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX]: TypeScript enum is not supported in strip-only mode
parameter property -> 1 | SyntaxError [ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX]: TypeScript parameter property is not supported in strip-only mode
runs anyway, no type check: not a number
```

The type error in `types-only.ts` did not stop Node.js. **Running is not checking.** The checker runs separately. Here is a minimal `tsconfig.json` for a Node.js service and the usual `package.json` scripts (the lesson does not run them, because they need `typescript` from npm; the `tsconfig.json` and the `tsc` commands were checked in a scratch project with TypeScript 5.9 and Node.js 22):

```json
{
  "compilerOptions": {
    "target": "es2022",
    "module": "nodenext",
    "moduleResolution": "nodenext",
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "verbatimModuleSyntax": true,
    "erasableSyntaxOnly": true,
    "allowImportingTsExtensions": true,
    "noEmit": true,
    "skipLibCheck": true
  },
  "include": ["src"]
}
```

```json
{
  "scripts": {
    "dev": "node --watch src/main.ts",
    "typecheck": "tsc --noEmit",
    "test": "node --test",
    "build": "tsc --noEmit false --outDir dist --allowImportingTsExtensions false --rewriteRelativeImportExtensions",
    "start": "node dist/main.js"
  }
}
```

Read the results:
- `import { dist, type Point }` works: the `type` modifier tells Node.js to erase `Point`, because only the type exists at compile time.
- `enum` and parameter properties are rejected, because they need code generation. The flag `erasableSyntaxOnly` makes `tsc` report them in the editor, before you run anything.
- `noEmit` plus `allowImportingTsExtensions` is the "check only" configuration. The `build` script overrides it to produce JavaScript in `dist`.

{{< part "ops" "A TypeScript setup that holds up" >}}

- **Check types in CI with `tsc --noEmit`,** and run tests with `node --test`. Running `node app.ts` alone never catches type errors.
- **Enable `erasableSyntaxOnly` and `verbatimModuleSyntax`.** They keep your code inside the subset that Node.js can strip, and force `import type` for types.
- **Replace `enum` with a union of literals or a frozen object** (`as const`), and `private` parameter properties with normal fields.
- **Pin versions.** Type stripping appeared in Node.js 22.6 behind a flag, and became enabled by default in later releases. Check the Node.js version of your CI and your containers before you depend on it, and note that its status in the documentation may still be marked as experimental.
- **Build for production when you need maximum compatibility.** Compile to JavaScript with `tsc` (or a bundler) and run `node dist/main.js`. The container then needs no TypeScript support at run time, and start-up is a little faster.
- **Ship type declarations for libraries** (`declaration: true`). Application code does not need them.
- **Alternatives exist.** `tsx` runs TypeScript with a fast transpiler, and supports enums and path aliases. `ts-node` is older and slower. They are development tools, and they still do not check types.
- **Do not use `@ts-ignore` freely.** Use `@ts-expect-error` with a comment, so that the compiler tells you when the suppression is no longer needed.
- **Source maps matter.** For built output, enable `sourceMap` and run with `node --enable-source-maps`, so that stack traces point to the TypeScript lines.
- **Keep `@types/node` aligned** with your Node.js major version, so that the checker knows the APIs that exist.

| Symptom | Likely cause | First action |
|---|---|---|
| `ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX` | `enum`, parameter property or similar | Rewrite as erasable syntax, or compile with `tsc` |
| `ERR_MODULE_NOT_FOUND` for `./util` | No file extension in a relative import | Write `./util.ts` |
| Types are not checked when running | Type stripping does not check | Add `tsc --noEmit` to scripts and CI |
| `import { Point }` fails at run time | A type is imported as a value | Use `import type` or `{ type Point }` |

{{< part "impact" "What you can do now" >}}

- Separate type checking, running and building, and choose the right tool for each.
- Run TypeScript with Node.js type stripping, and avoid the syntax that it cannot erase.
- Configure `tsc` for checking and for a production build.

{{< callout type="exercise" title="Exercise: Check the erasable subset" >}}
Write a JavaScript function `usesNonErasableSyntax(source)` that returns the **names of the non-erasable features** it finds in a TypeScript source string: `"enum"` for a line that starts with `enum ` or `export enum `, and `"parameter property"` for a constructor parameter that has `private`, `public`, `protected` or `readonly` before its name. It returns an empty array for clean code. Then use it on the two example sources, and confirm with a real Node.js run (`process.execPath`) that both are rejected and that the clean source runs.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

function usesNonErasableSyntax(source) {
  const found = [];
  if (/^\s*(export\s+)?(const\s+)?enum\s+\w+/m.test(source)) found.push("enum");
  if (/constructor\s*\([^)]*\b(private|public|protected|readonly)\s+\w+/.test(source)) found.push("parameter property");
  return found;
}

const samples = {
  enumSource: "enum Color { Red }\nconsole.log(Color.Red);\n",
  paramSource: "class A { constructor(private id: number) {} }\nconsole.log(new A(1));\n",
  clean: "interface P { id: number }\nconst p: P = { id: 1 };\nconsole.log(p.id);\n",
};
assert.deepEqual(usesNonErasableSyntax(samples.enumSource), ["enum"]);
assert.deepEqual(usesNonErasableSyntax(samples.paramSource), ["parameter property"]);
assert.deepEqual(usesNonErasableSyntax(samples.clean), []);

const dir = mkdtempSync(join(tmpdir(), "erasable-"));
const exitCode = (name, source) => {
  writeFileSync(join(dir, name), source);
  return spawnSync(process.execPath, ["--disable-warning=ExperimentalWarning", join(dir, name)], { encoding: "utf8" }).status;
};
assert.notEqual(exitCode("a.mts", samples.enumSource), 0);
assert.notEqual(exitCode("b.mts", samples.paramSource), 0);
assert.equal(exitCode("c.mts", samples.clean), 0);
console.log("the checker agrees with Node.js on all three samples");
```

</details>

{{< quiz id="ts5" q="What does running node app.ts check?" options="Nothing about types, it only erases them|It type-checks the whole program|It reports unused variables" answer="0" explain="Type stripping erases annotations and runs the rest. Use tsc --noEmit to check types." >}}

**Further reading**

- [Node.js documentation: Running TypeScript natively](https://nodejs.org/api/typescript.html)
- [TypeScript documentation: TSConfig reference](https://www.typescriptlang.org/tsconfig/)
- [TypeScript documentation: Modules reference](https://www.typescriptlang.org/docs/handbook/modules/reference.html)
