---
title: "npm and package.json"
linkTitle: "npm and package.json"
description: "Describe a project with package.json, install and lock dependencies with npm, write scripts, and understand the supply-chain risks of third-party packages."
weight: 4
---

{{< part "concept" "Why a project needs a manifest" >}}

When your code uses a library, three questions appear: which library, which **version**, and how does a colleague (or a build server) get exactly the same one? The answer is the **package manifest**, a file named `package.json`, and the tool that reads it, **npm** (Node Package Manager, installed with Node.js).

`package.json` holds:
- **Identity**: `name`, `version`, and `"type": "module"` for ES modules.
- **Dependencies**: `dependencies` (needed at run time) and `devDependencies` (needed to build and test). Each has a **version range**, such as `^4.17.1`: any `4.x.y` at least `4.17.1`.
- **Scripts**: named commands such as `"test": "node --test"`, run with `npm test` or `npm run <name>`.
- **Engines and exports**: the Node.js versions that the project supports, and what other projects can import.

Ranges move, so installs on different days can pick different versions. The **lock file**, `package-lock.json`, records the exact version and checksum of every installed package, including indirect ones. You commit it, and `npm ci` installs exactly what it lists.

Remember the risk: every dependency is code from strangers that runs with your permissions. This is called the **software supply chain**, and it is a common attack path.

{{< part "code" "Create, read and script a package.json" >}}

The lesson cannot download packages (the examples must run offline and the same way every time), so this block works with the manifest itself: it creates one, adds a script, runs it with npm, and explains version ranges with a small parser.

```js {output=auto}
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "pkg-"));
const manifest = {
  name: "demo-service",
  version: "1.0.0",
  private: true,
  type: "module",
  engines: { node: ">=20" },
  scripts: { hello: "node -e \"console.log('script ran in', process.env.npm_package_name)\"" },
  dependencies: {},
};
writeFileSync(join(dir, "package.json"), JSON.stringify(manifest, null, 2));

const npm = process.platform === "win32" ? "npm.cmd" : "npm";
const out = execFileSync(npm, ["run", "--silent", "hello"], { cwd: dir, encoding: "utf8" });
console.log(out.trim());

const read = JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
console.log("type:", read.type, "| scripts:", Object.keys(read.scripts).join(", "));

// What do version ranges mean? A tiny reader for the common forms.
function allows(range, version) {
  const [maj, min, pat] = version.split(".").map(Number);
  const [rMaj, rMin = 0, rPat = 0] = range.replace(/^[\^~]/, "").split(".").map(Number);
  const atLeast = maj > rMaj || (maj === rMaj && (min > rMin || (min === rMin && pat >= rPat)));
  if (range.startsWith("^")) return maj === rMaj && atLeast;
  if (range.startsWith("~")) return maj === rMaj && min === rMin && pat >= rPat;
  return version === range;
}
console.log("^4.17.1 allows 4.18.0:", allows("^4.17.1", "4.18.0"), "| 5.0.0:", allows("^4.17.1", "5.0.0"));
console.log("~4.17.1 allows 4.17.9:", allows("~4.17.1", "4.17.9"), "| 4.18.0:", allows("~4.17.1", "4.18.0"));
```

```text {filename="Output"}
script ran in demo-service
type: module | scripts: hello
^4.17.1 allows 4.18.0: true | 5.0.0: false
~4.17.1 allows 4.17.9: true | 4.18.0: false
```

In a terminal, the daily npm commands are these (shown, not run, because they download packages):

```bash {norun=true}
npm init -y                 # create package.json
npm install express         # add a dependency and update the lock file
npm install -D typescript   # add a development dependency
npm ci                      # clean install exactly from package-lock.json (CI, containers)
npm audit                   # list known vulnerabilities in your tree
npm outdated                # list packages with newer versions
npm test                    # run the "test" script
```

{{< part "ops" "Dependencies as a responsibility" >}}

- **Commit `package-lock.json`.** Use `npm ci` in CI and in Docker builds. It is faster than `npm install`, it never changes the lock file, and it fails when the lock file and `package.json` disagree.
- **Add few dependencies.** Before you add a package, ask: how big is the dependency tree, is it maintained, is the license acceptable, and could the standard library do the job (`node:test`, `fetch`, `node:util` `parseArgs`)?
- **Pin and update on purpose.** Update dependencies in small, regular steps, and read the changelogs. Tools such as Dependabot or Renovate open the pull requests for you.
- **Run `npm audit` in CI**, and treat the output as a signal, not an order. Many reports do not apply to how you use the package.
- **Install scripts run code.** Packages can run scripts on install (`postinstall`). Consider `npm ci --ignore-scripts` in builds where you do not need them.
- **Beware of look-alike names** (typosquatting) such as a package that differs from a known one by one letter. Check the name, the publisher and the download count before you install.
- **Use `private: true`** in application manifests so that you cannot publish them to the public registry by accident.
- **Keep secrets out of the project.** Never commit `.npmrc` files that contain tokens. Use environment variables in CI.
- **Do not edit `node_modules`.** It is generated, large and ignored by Git. Put `node_modules/` in `.gitignore`.

| Symptom | Likely cause | First action |
|---|---|---|
| Different versions on two machines | No lock file, or `npm install` ignored it | Commit the lock file, use `npm ci` |
| `npm ci` fails | Lock file and `package.json` differ | Run `npm install` locally, commit both |
| `ERESOLVE` errors | Conflicting version ranges | Read the tree with `npm ls`, update or replace a package |
| `Cannot find module 'x'` | Dependency not installed or only in `devDependencies` | Install it as a dependency, and check the production install |

{{< part "impact" "What you can do now" >}}

- Describe a project with `package.json`, including scripts and the module type.
- Explain version ranges, lock files and the difference between `install` and `ci`.
- Judge a new dependency by its cost and risk.

{{< callout type="exercise" title="Exercise: Check a manifest" >}}
Write `lintManifest(manifest)` that takes a parsed `package.json` object and returns an **array of problem strings**. It must report: a missing `name`, a missing `version`, `type` not equal to `"module"`, a missing `engines.node`, and any dependency whose range is `"*"` or `"latest"` (message: `dependency <name> has an unsafe range`). A good manifest returns an empty array.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function lintManifest(manifest) {
  const problems = [];
  if (!manifest.name) problems.push("missing name");
  if (!manifest.version) problems.push("missing version");
  if (manifest.type !== "module") problems.push("type should be module");
  if (!manifest.engines?.node) problems.push("missing engines.node");
  for (const [name, range] of Object.entries({ ...manifest.dependencies, ...manifest.devDependencies })) {
    if (range === "*" || range === "latest") problems.push(`dependency ${name} has an unsafe range`);
  }
  return problems;
}

const good = { name: "a", version: "1.0.0", type: "module", engines: { node: ">=20" }, dependencies: { x: "^1.2.3" } };
assert.deepEqual(lintManifest(good), []);
assert.deepEqual(lintManifest({ dependencies: { y: "latest" }, devDependencies: { z: "*" } }), [
  "missing name", "missing version", "type should be module", "missing engines.node",
  "dependency y has an unsafe range", "dependency z has an unsafe range",
]);
console.log(lintManifest({ name: "a", version: "1.0.0" }));
```

</details>

{{< quiz id="npm1" q="What does npm ci do?" options="Installs exactly what package-lock.json lists|Updates all packages to the latest version|Removes unused packages" answer="0" explain="npm ci gives a repeatable install from the lock file and fails if the lock file and package.json disagree." >}}

**Further reading**

- [npm documentation: package.json](https://docs.npmjs.com/cli/v10/configuring-npm/package-json)
- [npm documentation: package-lock.json](https://docs.npmjs.com/cli/v10/configuring-npm/package-lock-json)
- [Node.js documentation: Packages](https://nodejs.org/api/packages.html)
