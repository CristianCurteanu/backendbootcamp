---
title: "Next Steps"
linkTitle: "Next Steps"
description: "Plan what to learn after Node.js Fundamentals: project structure, scripts, dependencies and the runtime, with a tested project template."
weight: 4
---

{{< part "concept" "Why the next steps matter" >}}

You can now write Node.js programs: you know the language essentials, asynchronous code, modules, TypeScript, tests, and you have built a command-line tool, a JSON API and a data job. The next distance is the one between a program that works and a service that **keeps working**: one that other people can change, that starts the same way on every machine, and that you can understand when it misbehaves at night.

Four things turn a script into a project:
- **Structure.** A predictable layout: `src/`, `test/`, a `package.json` with scripts, a README, and a `.gitignore`.
- **Repeatability.** A pinned Node.js version, a lock file, and one command to test (`npm test`) and one to start.
- **Quality gates.** Tests, a type check and a linter on every change.
- **Understanding of the runtime.** Why code that "works" blocks the event loop, leaks memory, or ignores backpressure. The next tutorial, **Node.js Runtime and Core APIs**, covers exactly that.

A good approach is to **build, then deepen**: pick a small service that matters to you (a bookmark API, a webhook receiver, a status page), build it end to end, and study each topic when the project forces you to.

Where to go on this site:
- **Node.js Runtime and Core APIs**: V8, libuv and the event loop, files, streams, networking, processes, security and production habits.
- **Computer Science Fundamentals**, **Operating Systems** and **Network and Web Protocols**: what is under every runtime.
- **Python Fundamentals**: the same ideas in another language, which sharpens your sense of what is Node-specific.

{{< part "code" "A project template with tests, tested" >}}

The program below creates a small, well-structured project in a temporary folder and runs its scripts as a terminal would: the tests with `node --test`, and the program itself.

```js {output=auto}
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, relative } from "node:path";

const files = {
  "package.json": JSON.stringify({
    name: "shopcalc", version: "0.1.0", private: true, type: "module",
    engines: { node: ">=22" },
    scripts: { start: "node src/main.js", test: "node --test" },
  }, null, 2),
  ".nvmrc": "22\n",
  ".gitignore": "node_modules/\ndist/\n.env\n",
  "README.md": "# shopcalc\n\nSmall price calculator. Run `npm test` and `npm start`.\n",
  "src/pricing.js": `export function total(prices, taxRate = 0.2) {
  if (taxRate < 0) throw new RangeError("taxRate must not be negative");
  return Math.round(prices.reduce((sum, price) => sum + price, 0) * (1 + taxRate) * 100) / 100;
}
`,
  "src/main.js": `import { total } from "./pricing.js";
console.log("total:", total([10, 5]));
`,
  "test/pricing.test.js": `import { test } from "node:test";
import assert from "node:assert/strict";
import { total } from "../src/pricing.js";

test("adds tax", () => assert.equal(total([10, 5]), 18));
test("an empty basket costs nothing", () => assert.equal(total([]), 0));
test("a negative tax rate is rejected", () => assert.throws(() => total([1], -0.1), RangeError));
`,
};

const root = mkdtempSync(join(tmpdir(), "project-"));
for (const [name, text] of Object.entries(files)) {
  mkdirSync(dirname(join(root, name)), { recursive: true });
  writeFileSync(join(root, name), text);
}
console.log(Object.keys(files).sort().join("\n"));

const npm = process.platform === "win32" ? "npm.cmd" : "npm";
const test = spawnSync(npm, ["test", "--silent"], { cwd: root, encoding: "utf8" });
const summary = test.stdout.split("\n").filter((line) => /^# (tests|pass|fail)/.test(line) || /^ℹ (tests|pass|fail) /.test(line));
console.log("npm test exit code:", test.status, "|", summary.join(" | "));
console.log("npm start:", spawnSync(npm, ["start", "--silent"], { cwd: root, encoding: "utf8" }).stdout.trim());
```

```text {filename="Output"}
.gitignore
.nvmrc
README.md
package.json
src/main.js
src/pricing.js
test/pricing.test.js
npm test exit code: 0 | # tests 3 | # pass 3 | # fail 0
npm start: total: 18
```

The layout has everything that a Node.js project needs: **package.json** with the run and test scripts and the engine version, **.nvmrc** for the version manager, **src** and **test** folders, and a **.gitignore**. Add Git (`git init`), a linter and formatter (ESLint, Prettier or Biome), `tsc --noEmit` if you use TypeScript, and a CI workflow that runs `npm ci` and `npm test`, and you have the base of a professional project.

Now a small tool for planning your own path. Topics have prerequisites, and a valid study order is the same kind of problem that npm solves when it installs dependencies: which package can be installed first?

```js {output=auto}
const plan = {
  "streams": ["events", "buffers"],
  "http-server": ["events", "streams"],
  "events": [],
  "buffers": [],
  "worker-threads": ["events"],
  "production": ["http-server", "worker-threads"],
};

function ready(plan, done) {
  return Object.keys(plan).filter((topic) => !done.has(topic) && plan[topic].every((need) => done.has(need))).sort();
}

const done = new Set();
console.log("start with:", ready(plan, done));
done.add("events").add("buffers");
console.log("after events and buffers:", ready(plan, done));
```

```text {filename="Output"}
start with: [ 'buffers', 'events' ]
after events and buffers: [ 'streams', 'worker-threads' ]
```

{{< part "ops" "Habits that make you a professional" >}}

- **Test as you go.** Write tests for the code that matters most: the normal case, the boundaries and the errors. Run them before every commit and in CI.
- **Use Git for everything,** even small projects, with small commits and clear messages. It is your undo button and your history of decisions.
- **Automate checks.** A linter, a formatter, a type check and the tests should run on every pull request, so that people review ideas instead of style.
- **Configuration comes from the environment; secrets never enter the repository.** Validate configuration at start-up and fail fast. If a secret is committed, rotate it at once, because it stays in the history.
- **Pin and update dependencies on purpose.** Use `npm ci`, review updates, run `npm audit`, and remove packages you no longer use.
- **Log, do not `console.log`.** Use a structured logger with levels and request IDs, so that you can see what a service did while it ran unattended.
- **Understand your runtime.** Measure before you optimise: `--cpu-prof`, `perf_hooks` and heap snapshots show the real slow part. Most speed problems are an algorithm, a query or a blocked event loop, not the language.
- **Read other people's code.** The Node.js source and popular packages teach style and design better than any article.
- **Build small, finished projects.** Each with a README that says what it does, how to run it, and how to test it.
- **Keep learning in layers.** Fundamentals first, then runtime and core APIs, then one web framework, then databases, queues and deployment. Add systems knowledge alongside.

| Symptom | Likely cause | First action |
|---|---|---|
| Fear of changing old code | No tests | Add tests around it first |
| "Works on my machine" | Unrecorded Node.js version or dependencies | Add `.nvmrc`, `engines` and a lock file, use `npm ci` |
| Learning feels scattered | No project to apply it to | Choose one small service and build it end to end |
| A secret was committed | Credentials in the repository | Rotate it immediately, then remove it from the code |

{{< part "impact" "What you can do now" >}}

- Set up a project with structure, scripts, a pinned Node.js version and a test.
- Plan your next topics in a sensible order, with a project that drives the learning.
- Apply the habits that separate scripts from services: tests, automation, configuration, logging and measurement.

{{< callout type="exercise" title="Exercise: Plan a study order" >}}
Write `studyOrder(plan)` that takes an object that maps each topic to the list of topics that must come first, and returns **one valid order** that covers all topics (every topic after its prerequisites). When several topics are ready, take them in alphabetical order, so the result is the same every time. Throw an `Error` for a cycle (message starting with `cycle:`) and for a prerequisite that is not a topic of the plan (`unknown topic:`).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function studyOrder(plan) {
  for (const [topic, needs] of Object.entries(plan)) {
    for (const need of needs) if (!(need in plan)) throw new Error(`unknown topic: ${need} (needed by ${topic})`);
  }
  const remaining = new Map(Object.entries(plan).map(([topic, needs]) => [topic, new Set(needs)]));
  const order = [];
  while (remaining.size > 0) {
    const ready = [...remaining].filter(([, needs]) => needs.size === 0).map(([topic]) => topic).sort();
    if (ready.length === 0) throw new Error(`cycle: ${[...remaining.keys()].sort().join(", ")}`);
    const next = ready[0];
    order.push(next);
    remaining.delete(next);
    for (const needs of remaining.values()) needs.delete(next);
  }
  return order;
}

const plan = {
  production: ["http-server", "worker-threads"],
  "http-server": ["events", "streams"],
  streams: ["events", "buffers"],
  "worker-threads": ["events"],
  events: [],
  buffers: [],
};
assert.deepEqual(studyOrder(plan), ["buffers", "events", "streams", "http-server", "worker-threads", "production"]);
assert.deepEqual(studyOrder({}), []);
assert.throws(() => studyOrder({ a: ["b"], b: ["a"] }), /^Error: cycle: a, b$/);
assert.throws(() => studyOrder({ a: ["missing"] }), /unknown topic: missing/);
console.log(studyOrder(plan));
```

</details>

{{< quiz id="next1" q="Which habit lets you change code with confidence?" options="Writing tests and running them on every change|Avoiding all changes|Adding comments only" answer="0" explain="Tests tell you at once when a change breaks a rule, so you can improve code safely." >}}

**Further reading**

- [Node.js documentation: Learn](https://nodejs.org/en/learn)
- [Node.js documentation: Packages](https://nodejs.org/api/packages.html)
- [Node.js Best Practices](https://github.com/goldbergyoni/nodebestpractices)
