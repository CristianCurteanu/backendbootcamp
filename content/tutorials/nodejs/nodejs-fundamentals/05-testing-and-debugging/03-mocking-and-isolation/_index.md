---
title: "Mocking and Isolation"
linkTitle: "Mocking and Isolation"
description: "Isolate code from time, the network and the file system with dependency injection and the built-in mock tools, and know when a mock hides a real bug."
weight: 3
---

{{< part "concept" "Why isolate code under test" >}}

Real code talks to things that are slow, random or dangerous in a test: the clock, the network, a database, the file system, another service. A test that depends on them is **slow**, **flaky** (it fails sometimes for reasons outside your code) and **hard to set up**. To test your logic alone, you replace those dependencies with controlled substitutes. These are called **test doubles**:
- A **stub** returns fixed answers.
- A **fake** is a simple working version (an in-memory repository).
- A **mock** or **spy** records how it was called, so the test can check the calls.

The best way to make code testable is **dependency injection**: pass the collaborator in (as a parameter or a constructor argument), instead of importing it directly inside the function. In production you pass the real one, and in a test a double. This needs no special tools, and it also makes the design cleaner.

Node.js also ships `mock` in `node:test`: `mock.fn()` creates a recording function, `mock.method(object, "name", impl)` replaces a method temporarily, and `mock.timers` controls `setTimeout`, `setInterval` and `Date` so tests do not wait.

A mock replaces a slow or unsafe dependency, so the test checks your logic and the calls made.

```mermaid
flowchart LR
  T["Test"] --> U["Code under test"] --> M["Mock of fetch or database"]
  M --> U
  T -->|"assert on result and calls"| M
```

{{< part "code" "Inject, stub, spy and control time" >}}

### Code written for injection

The clock and the HTTP function are parameters, so tests can replace them.

```js {output=auto}
import { test, mock } from "node:test";
import assert from "node:assert/strict";

// Code under test, written for injection: the clock and the HTTP client are parameters.
async function fetchWithRetry(url, { fetchFn, attempts = 3, wait }) {
  let lastError;
  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    try {
      const response = await fetchFn(url);
      if (response.status >= 500) throw new Error(`server error ${response.status}`);
      return await response.json();
    } catch (error) {
      lastError = error;
      if (attempt < attempts) await wait(attempt * 100);
    }
  }
  throw new Error(`failed after ${attempts} attempts`, { cause: lastError });
}

```

### Test it with fakes

A small check helper runs each case, with fake responses and counted calls.

```js {cont=true}
const out = [];
const check = async (name, body) => {
  try { await body(); out.push(`ok   ${name}`); } catch (error) { out.push(`FAIL ${name}: ${error.message}`); }
};

await check("retries a server error, then succeeds", async () => {
  const responses = [{ status: 503 }, { status: 200, json: async () => ({ id: 7 }) }];
  const fetchFn = mock.fn(async () => responses.shift());     // a spy with a scripted answer
  const wait = mock.fn(async () => {});                         // no real waiting
  const data = await fetchWithRetry("http://svc/items/7", { fetchFn, wait });
  assert.deepEqual(data, { id: 7 });
  assert.equal(fetchFn.mock.callCount(), 2);
  assert.deepEqual(fetchFn.mock.calls[0].arguments, ["http://svc/items/7"]);
  assert.deepEqual(wait.mock.calls.map((call) => call.arguments[0]), [100]);
});

await check("gives up and keeps the cause", async () => {
  const fetchFn = mock.fn(async () => { throw new TypeError("network down"); });
  await assert.rejects(
    fetchWithRetry("http://svc", { fetchFn, attempts: 2, wait: async () => {} }),
    (error) => error.message === "failed after 2 attempts" && error.cause.message === "network down",
  );
  assert.equal(fetchFn.mock.callCount(), 2);
});

await check("replaces a method temporarily", async () => {
  const clock = { now: () => Date.now() };
  const stop = mock.method(clock, "now", () => 1_700_000_000_000);
  assert.equal(clock.now(), 1_700_000_000_000);
  stop.mock.restore();
  assert.notEqual(clock.now(), 1_700_000_000_000);
});

```

### Fake timers, and the report

Fake timers advance the clock instantly, and the results are printed together.

```js {cont=true}
await check("fake timers do not wait", async (t) => {
  mock.timers.enable({ apis: ["setTimeout", "Date"], now: 0 });
  try {
    const fired = [];
    setTimeout(() => fired.push("after 1 hour"), 3_600_000);
    assert.equal(fired.length, 0);
    mock.timers.tick(3_600_000);
    assert.deepEqual(fired, ["after 1 hour"]);
    assert.equal(Date.now(), 3_600_000);
  } finally {
    mock.timers.reset();
  }
});

console.log(out.join("\n"));
```

```text {filename="Output"}
ok   retries a server error, then succeeds
ok   gives up and keeps the cause
ok   replaces a method temporarily
ok   fake timers do not wait
```

Read the results:
- `fetchFn` is a stub that returns scripted answers and also a spy: the test checked how many times it ran and with which arguments.
- The retry waits never happened, because `wait` was replaced. The test took milliseconds.
- `mock.method` replaced `clock.now` and then put the original back with `restore()`.
- With `mock.timers`, one hour passed in a single `tick`, and `Date.now()` moved with it.

{{< part "ops" "Mocking without fooling yourself" >}}

- **Prefer injection over patching modules.** Passing `fetchFn` as a parameter is simple. Replacing imports with module mocks couples the test to the file layout.
- **Do not mock what you do not own too deeply.** If you mock the exact shape of a library's responses, the mock can drift from reality. Wrap the library in a thin adapter of your own, and mock the adapter. Test the adapter separately against the real thing (an integration test).
- **Do not over-mock.** A test that replaces every collaborator and checks every call only tests the implementation. After a harmless refactor it breaks, and after a real bug it still passes. Prefer fakes (an in-memory store) and assert the **results**.
- **Check the calls that matter.** Count and arguments of important side effects (an email is sent once), not every internal call.
- **Always restore.** Use `try`/`finally`, or the test context (`t.mock`), which restores automatically at the end of a test. A leaked mock breaks the next test in strange ways.
- **Control time and randomness.** Inject `now()` and `random()`, or use `mock.timers`. Tests that read the real clock fail at midnight, on the last day of a month, and in other time zones.
- **Keep a few real integration tests.** Run a real database in a container, and a real HTTP server on a random port (as in this tutorial's later lessons). Mocks prove the logic, and integration tests prove the connection.
- **Use temporary files and ports.** `mkdtemp` for folders and port `0` for servers keep tests independent.
- **Contract tests protect mocks.** When a service has a mock in many places, test the mock and the real thing against the same examples, so they do not drift apart.

| Symptom | Likely cause | First action |
|---|---|---|
| Tests pass, production fails | Mocks differ from the real service | Add an integration test, wrap the library in an adapter |
| A test breaks after a harmless refactor | Over-specified calls | Assert results instead of internal calls |
| Later tests behave strangely | A mock was not restored | Use `t.mock`, or `finally { restore() }` |
| Tests are slow | Real delays or network | Inject the waiting function, use fake timers |

{{< part "impact" "What you can do now" >}}

- Inject dependencies so that code can be tested without network, clock or disk.
- Use `mock.fn`, `mock.method` and `mock.timers`, and restore them.
- Judge when a mock helps and when it hides real problems.

{{< callout type="exercise" title="Exercise: Test a cache with a fake clock" >}}
Write `createCache({ ttlMs, now })` with `get(key)` and `set(key, value)`. An entry expires when `now() - storedAt >= ttlMs`; expired entries return `undefined` and are removed. Test it by passing a **fake clock** (an object whose time you control). Check three cases: a value before expiry, the same value exactly at expiry (expired), and that `set` after expiry stores a fresh value with a new timestamp.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function createCache({ ttlMs, now }) {
  const entries = new Map();
  return {
    get(key) {
      const entry = entries.get(key);
      if (!entry) return undefined;
      if (now() - entry.storedAt >= ttlMs) {
        entries.delete(key);
        return undefined;
      }
      return entry.value;
    },
    set(key, value) {
      entries.set(key, { value, storedAt: now() });
    },
    get size() { return entries.size; },
  };
}

let time = 1000;
const cache = createCache({ ttlMs: 500, now: () => time });
cache.set("a", "first");
time = 1499;
assert.equal(cache.get("a"), "first");        // one millisecond before expiry
time = 1500;
assert.equal(cache.get("a"), undefined);      // exactly at expiry
assert.equal(cache.size, 0);                  // the expired entry was removed
cache.set("a", "second");                     // stored at 1500
time = 1999;
assert.equal(cache.get("a"), "second");
time = 2000;
assert.equal(cache.get("a"), undefined);
console.log("cache expiry behaves at the boundaries");
```

</details>

{{< quiz id="mock1" q="Why does dependency injection make code easier to test?" options="You can pass a test double instead of the real clock or network|It makes functions shorter|It removes the need for assertions" answer="0" explain="When collaborators are parameters, a test passes a stub or fake, so the logic runs without slow or random dependencies." >}}

**Further reading**

- [Node.js documentation: Mocking](https://nodejs.org/api/test.html#mocking)
- [Node.js documentation: MockTimers](https://nodejs.org/api/test.html#class-mocktimers)
- [Martin Fowler: Mocks Aren't Stubs](https://martinfowler.com/articles/mocksArentStubs.html)
