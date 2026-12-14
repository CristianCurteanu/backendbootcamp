---
title: "The Node.js Test Runner"
linkTitle: "The Node.js Test Runner"
description: "Write and run tests with the built-in node:test module, organise them with describe, it and hooks, and read the results of a run without installing a framework."
weight: 1
---

{{< part "concept" "Why tests, and why the built-in runner" >}}

A test is a program that checks another program and fails loudly when the behaviour is wrong. Without tests, every change is a guess, and fear of breaking things makes teams avoid changing old code. With tests, you change code and learn within seconds whether you broke it.

Node.js includes a test runner, so a project can have tests with **no dependency to install**:
- `import { test, describe, it } from "node:test"` defines tests. `describe` groups them.
- `import assert from "node:assert/strict"` checks results. In the strict mode, `equal` and `deepEqual` do the strict comparison (`===`) that you want.
- `node --test` finds files that match `*.test.js`, `*.test.mjs`, `*.test.ts` (and files inside a `test` folder), runs each in its own process, and prints a summary. The exit code is `0` when all tests pass, and `1` when any fail, so CI can use it.

A good test has three parts, often called **arrange, act, assert**: prepare the input, call the code, and check the result. A good test name says what behaviour is checked, so that a failure message explains the problem by itself.

{{< part "code" "Write tests, run them, read the report" >}}

The block writes a module and a test file into a temporary folder, runs `node --test`, and prints the summary lines. The output shows one deliberate failure.

```js {output=auto}
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "test-"));
writeFileSync(join(dir, "package.json"), '{ "type": "module" }');
writeFileSync(join(dir, "cart.js"), `
export function total(items) {
  return items.reduce((sum, item) => sum + item.price * item.qty, 0);
}
export function applyCoupon(amount, code) {
  if (code === "HALF") return amount / 2;
  throw new Error("unknown coupon: " + code);
}
`);
writeFileSync(join(dir, "cart.test.js"), `
import { describe, it, before, after, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { total, applyCoupon } from "./cart.js";

describe("total", () => {
  it("adds price times quantity", () => {
    assert.equal(total([{ price: 5, qty: 2 }, { price: 1, qty: 3 }]), 13);
  });
  it("is zero for an empty cart", () => {
    assert.equal(total([]), 0);
  });
  it("has a bug on purpose: rounds wrongly", () => {
    assert.equal(total([{ price: 0.1, qty: 3 }]), 0.3);
  });
});

describe("applyCoupon", () => {
  const events = [];
  before(() => events.push("before"));
  after(() => assert.deepEqual(events, ["before", "each", "each"]));
  beforeEach(() => events.push("each"));

  it("halves the amount", () => assert.equal(applyCoupon(10, "HALF"), 5));
  it("rejects unknown codes", () => assert.throws(() => applyCoupon(10, "FREE"), { message: "unknown coupon: FREE" }));
  it.skip("will be written later", () => {});
});

import { test } from "node:test";
test("async test with a rejection", async () => {
  await assert.rejects(Promise.reject(new TypeError("bad")), TypeError);
});
`);

const run = spawnSync(process.execPath, ["--test", "--test-reporter=spec"], { cwd: dir, encoding: "utf8" });
const lines = run.stdout.split("\n");
const summary = lines.filter((line) => /^ℹ (tests|pass|fail|skipped) /.test(line));
console.log(summary.join("\n"));
console.log("exit code:", run.status);
console.log("failure reported:", lines.find((line) => line.includes("0.30000000000000004"))?.trim());
```

```text {filename="Output"}
ℹ tests 7
ℹ pass 5
ℹ fail 1
ℹ skipped 1
exit code: 1
failure reported: + 0.30000000000000004
```

Read the results:
- `describe` and `it` grouped the tests. The `before`, `beforeEach` and `after` hooks ran in the right order, which the last test of the group checked.
- One test failed on purpose: `0.1 * 3` is not exactly `0.3`. The runner printed the actual and expected values, and the process exited with `1`.
- A skipped test is counted but not run.

{{< part "ops" "Running tests in a real project" >}}

- **Add the script:** `"test": "node --test"`, and run it in CI on every push. A failing test must block the merge.
- **Keep tests fast and independent.** Each test file runs in its own process, and tests in one file run in order. A test must not depend on another test's leftovers. Use `beforeEach` to reset state, and temporary folders for files.
- **Name tests after behaviour,** not after functions: `"rejects unknown coupon codes"` is better than `"test applyCoupon 2"`.
- **Test through public behaviour.** If a test breaks every time you refactor without changing behaviour, it tests the structure, not the behaviour.
- **Do not leave focus markers.** `it.only` and `test.only` (with `--test-only`) are for debugging. Skipped and `todo` tests are visible in the report, so they cannot silently hide.
- **Measure coverage as a hint, not a goal.** `node --test --experimental-test-coverage` shows which lines ran. Low coverage shows risk. High coverage does not prove the assertions are good.
- **Use watch mode while you work.** `node --test --watch` re-runs affected tests after each save.
- **Filter by name.** `node --test --test-name-pattern="coupon"` runs only matching tests.
- **Machine-readable output.** Reporters such as `tap`, `junit` and `lcov` feed CI dashboards. `--test-reporter-destination` writes them to a file.
- **Treat flaky tests as bugs.** A test that passes sometimes teaches people to ignore failures. Remove the real time, randomness and network from tests (the next two lessons).

| Symptom | Likely cause | First action |
|---|---|---|
| `No tests found` or zero tests run | The file name does not match the pattern | Name files `*.test.js`, or pass the path |
| A test passes alone and fails in the suite | Shared state between tests | Reset in `beforeEach`, avoid globals |
| The suite hangs and never exits | An open handle (timer, server, connection) | Close it in `after`, or `unref()` timers |
| `Promise resolution is still pending` | The test did not return or await its promise | Make the test `async` and `await` the work |

{{< part "impact" "What you can do now" >}}

- Write tests with `test`, `describe`, `it` and hooks, and run them with `node --test`.
- Read the summary and the exit code, and wire the run into CI.
- Organise tests so that they are independent, fast and named after behaviour.

{{< callout type="exercise" title="Exercise: Test a function, including its failure" >}}
Write `slugify(text)` (lower case, runs of non-alphanumeric characters become a single `-`, trimmed of `-`) and **its test file**, in a temporary folder, with at least four tests: a normal case, extra symbols and spaces, an empty string, and that non-string input throws `TypeError`. Run `node --test` on it with `spawnSync` and assert that the run exits with `0` and that the summary reports `pass 4` (or more) and `fail 0`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "slug-test-"));
writeFileSync(join(dir, "package.json"), '{ "type": "module" }');
writeFileSync(join(dir, "slugify.js"), `
export function slugify(text) {
  if (typeof text !== "string") throw new TypeError("text must be a string");
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
}
`);
writeFileSync(join(dir, "slugify.test.js"), `
import { test } from "node:test";
import assert from "node:assert/strict";
import { slugify } from "./slugify.js";

test("lower-cases and joins words", () => assert.equal(slugify("Hello World"), "hello-world"));
test("collapses symbols and spaces", () => assert.equal(slugify("  A -- B!!  "), "a-b"));
test("returns an empty string for an empty string", () => assert.equal(slugify(""), ""));
test("rejects non-strings", () => assert.throws(() => slugify(42), TypeError));
`);

const run = spawnSync(process.execPath, ["--test", "--test-reporter=spec"], { cwd: dir, encoding: "utf8" });
assert.equal(run.status, 0, run.stdout + run.stderr);
const pass = Number(/ℹ pass (\d+)/.exec(run.stdout)?.[1]);
const fail = Number(/ℹ fail (\d+)/.exec(run.stdout)?.[1]);
assert.ok(pass >= 4);
assert.equal(fail, 0);
console.log(`pass ${pass}, fail ${fail}`);
```

</details>

{{< quiz id="test1" q="What does node --test return when a test fails?" options="A non-zero exit code|Exit code 0 with a warning|Nothing, it only prints" answer="0" explain="A failing test makes the process exit with code 1, which lets CI stop the pipeline." >}}

**Further reading**

- [Node.js documentation: Test runner](https://nodejs.org/api/test.html)
- [Node.js documentation: Assert](https://nodejs.org/api/assert.html)
- [Node.js documentation: Test runner, Running tests from the command line](https://nodejs.org/api/test.html#running-tests-from-the-command-line)
