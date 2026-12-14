---
title: "Assertions and Test Design"
linkTitle: "Assertions and Test Design"
description: "Choose the right assertion, test async code and error paths, use table-driven tests, and design tests that fail for one clear reason."
weight: 2
---

{{< part "concept" "Why test design matters more than test count" >}}

A thousand tests that check the wrong things give false confidence. Good tests are **specific** (one reason to fail), **readable** (a new colleague understands the rule from the test), **independent** and **fast**.

The tools are small. `node:assert/strict` offers:
- `equal(a, b)` and `notEqual`: strict comparison with `===` (using `Object.is`).
- `deepEqual(a, b)`: compares objects and arrays by content, strictly.
- `ok(value)`: truthy. `match(string, regex)`: text matches.
- `throws(fn, expected)` and `rejects(promiseOrFn, expected)`: an error must happen. The second argument is checked, so a different error fails the test.

Design guidelines:
- **Test behaviour from the outside**, for example "a paid order cannot be cancelled", not "function X calls function Y".
- **Cover the middle and the edges**: normal input, boundaries (0, 1, maximum, empty), and invalid input.
- **Use a table of cases** for rules with many examples, so adding a case is one line.
- **Keep the pyramid shape**: many fast unit tests, fewer integration tests (several parts together, such as a handler and a database), few end-to-end tests.

{{< part "code" "Assertions, tables and async errors" >}}

```js {output=auto}
import { test } from "node:test";
import assert from "node:assert/strict";
import { setTimeout as sleep } from "node:timers/promises";

// The code under test: a small pricing rule.
function shippingCents(weightGrams, country) {
  if (!Number.isInteger(weightGrams) || weightGrams <= 0) throw new RangeError("weight must be a positive integer");
  const zone = country === "DE" ? 0 : country === "FR" ? 1 : 2;
  const base = [400, 600, 1500][zone];
  return base + Math.ceil(weightGrams / 1000 - 1) * 100;
}
const loadRate = async (country) => { await sleep(1); if (country === "XX") throw new Error("no rate for XX"); return { country, perKg: 100 }; };

const results = [];
const record = (name) => (error) => { results.push(`${error ? "FAIL" : "ok  "} ${name}${error ? ": " + error.message.split("\n")[0] : ""}`); };

const cases = [
  { name: "a light parcel in Germany", grams: 500, country: "DE", expected: 400 },
  { name: "exactly one kilogram stays in the first band", grams: 1000, country: "DE", expected: 400 },
  { name: "one gram over adds a band", grams: 1001, country: "DE", expected: 500 },
  { name: "France costs more", grams: 1000, country: "FR", expected: 600 },
  { name: "anywhere else", grams: 2500, country: "US", expected: 1700 },
];
for (const { name, grams, country, expected } of cases) {
  try { assert.equal(shippingCents(grams, country), expected); record(name)(); } catch (error) { record(name)(error); }
}

for (const grams of [0, -5, 1.5, "10", undefined]) {
  try { assert.throws(() => shippingCents(grams, "DE"), RangeError); record(`rejects weight ${JSON.stringify(grams)}`)(); } catch (error) { record(`rejects weight ${String(grams)}`)(error); }
}

try { assert.deepEqual(await loadRate("DE"), { country: "DE", perKg: 100 }); record("async result")(); } catch (error) { record("async result")(error); }
try { await assert.rejects(loadRate("XX"), { message: "no rate for XX" }); record("async failure")(); } catch (error) { record("async failure")(error); }

// What a failing assertion looks like:
try { assert.deepEqual({ a: 1, list: [1, 2] }, { a: 1, list: [1, 3] }); } catch (error) {
  console.log("failure message starts with:", error.message.split("\n")[0]);
  console.log("it carries both values:", error.actual.list, error.expected.list);
}
console.log(results.join("\n"));
```

```text {filename="Output"}
failure message starts with: Expected values to be strictly deep-equal:
it carries both values: [ 1, 2 ] [ 1, 3 ]
ok   a light parcel in Germany
ok   exactly one kilogram stays in the first band
ok   one gram over adds a band
ok   France costs more
ok   anywhere else
ok   rejects weight 0
ok   rejects weight -5
ok   rejects weight 1.5
ok   rejects weight "10"
ok   rejects weight undefined
ok   async result
ok   async failure
```

Read the results:
- All five rows of the table and the invalid weights passed with one loop each. A new rule is a new line in the table.
- `assert.throws` with `RangeError` fails if the function throws a different error type, which is what you want.
- A failed `deepEqual` reports both values, so the test report explains the problem.

{{< part "ops" "Tests that stay useful" >}}

- **One reason to fail per test.** A test with ten assertions fails at the first, and hides the rest. Split it, or use a table.
- **Assert the error, not only the throw.** `assert.throws(fn)` passes for any error, including a typo that throws a `ReferenceError`. Pass the class or a message pattern.
- **Always await async assertions.** `assert.rejects(promise)` returns a promise. Without `await`, the test finishes first, passes, and the assertion fails later in the background.
- **Do not assert on unstable output.** Timestamps, random IDs, object key order in strings and floating-point sums make flaky tests. Inject the clock and the random source, round, or compare structures.
- **Compare floats with a tolerance.** `Math.abs(a - b) < 1e-9`, or work in integer units.
- **Avoid logic in tests.** A loop with an `if` in a test is code that needs a test. Prefer plain data in a table.
- **Tests are documentation.** Names such as `"cannot withdraw more than the balance"` explain the rule. Review them with the same care as code.
- **Test the failure paths.** Most production incidents happen on the paths that nobody tested: timeouts, empty results, malformed input and partial failure.
- **Use property tests for wide input spaces.** Libraries such as `fast-check` generate many inputs and check an invariant (for example "decode of encode returns the input").
- **Delete obsolete tests.** A test that no one understands and that no longer protects a rule is a cost.

| Symptom | Likely cause | First action |
|---|---|---|
| Test passes, but the code is wrong | The assertion is too weak (`ok`, or `throws` without a type) | Assert the exact value or error |
| Random failures in CI | Time, randomness, ordering or shared state | Inject the dependency, reset state |
| Failure message says only `false == true` | Used `ok` for a comparison | Use `equal` or `deepEqual` for a diff |
| Async test passes although the code fails | A missing `await` on `assert.rejects` | Await it |

{{< part "impact" "What you can do now" >}}

- Pick `equal`, `deepEqual`, `throws`, `rejects` and `match` for the right job.
- Write table-driven tests for rules with many cases, including boundaries and failures.
- Spot weak assertions, missing awaits and flaky inputs.

{{< callout type="exercise" title="Exercise: Test a password rule with a table" >}}
Write `passwordProblems(password)` returning an array of problem codes: `"too-short"` (fewer than 12 characters), `"no-digit"`, `"no-upper"`, `"no-lower"`, and `"common"` if it equals one of `["password1234", "123456789012"]` (case-insensitive). A strong password returns `[]`. Write a table of at least six cases (name, input, expected array) and assert all of them. Include a case where several problems appear at once, and assert the **order** of the codes as listed above.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

const COMMON = new Set(["password1234", "123456789012"]);

function passwordProblems(password) {
  const problems = [];
  if (password.length < 12) problems.push("too-short");
  if (!/\d/.test(password)) problems.push("no-digit");
  if (!/[A-Z]/.test(password)) problems.push("no-upper");
  if (!/[a-z]/.test(password)) problems.push("no-lower");
  if (COMMON.has(password.toLowerCase())) problems.push("common");
  return problems;
}

const table = [
  { name: "strong password", input: "Correct-Horse-42", expected: [] },
  { name: "too short only", input: "Abc1def", expected: ["too-short"] },
  { name: "missing digit", input: "Correct-Horse-Battery", expected: ["no-digit"] },
  { name: "missing upper case", input: "correct-horse-42", expected: ["no-upper"] },
  { name: "missing lower case", input: "CORRECT-HORSE-42", expected: ["no-lower"] },
  { name: "common password, upper case variant", input: "PASSWORD1234", expected: ["no-lower", "common"] },
  { name: "several problems keep the documented order", input: "abc", expected: ["too-short", "no-digit", "no-upper"] },
  { name: "empty string", input: "", expected: ["too-short", "no-digit", "no-upper", "no-lower"] },
];
for (const { name, input, expected } of table) {
  assert.deepEqual(passwordProblems(input), expected, name);
}
console.log(`${table.length} cases pass`);
```

</details>

{{< quiz id="assert1" q="Why should you pass an error type or message to assert.throws?" options="Otherwise any error, even a typo, makes the test pass|It makes the test faster|It is required by the syntax" answer="0" explain="assert.throws with no expectation passes for every error, including a ReferenceError caused by a mistake in the test or the code." >}}

**Further reading**

- [Node.js documentation: assert](https://nodejs.org/api/assert.html)
- [Node.js documentation: Test runner, subtests](https://nodejs.org/api/test.html#subtests)
- [Martin Fowler: The Practical Test Pyramid](https://martinfowler.com/articles/practical-test-pyramid.html)
