---
title: "Promises"
linkTitle: "Promises"
description: "Use promises to represent future results, chain and combine them with all, allSettled, race and any, and handle rejections so none are lost."
weight: 2
---

{{< part "concept" "Why promises replaced callbacks" >}}

A **promise** is an object that stands for a result that is not ready yet. Instead of passing a callback **into** an operation, the operation **returns** a promise, and you attach your reaction to it. This turns control back to you: the promise settles **once**, and your handlers run **later**, always asynchronously.

A promise is in one of three states:
- **pending**: the work is not finished,
- **fulfilled**: it finished with a value,
- **rejected**: it failed with a reason (normally an `Error`).

Once a promise is fulfilled or rejected it never changes. You react with:
- `.then(onFulfilled)` runs when it succeeds, and returns a **new promise**, so you can chain steps.
- `.catch(onRejected)` runs when any earlier step failed.
- `.finally(fn)` runs in both cases, for cleanup.

A **chain** replaces the pyramid with a flat list, and one `.catch` at the end handles a failure in any step. Combinators work with many promises at once: `Promise.all` waits for all (and fails fast), `allSettled` waits for all and reports each result, `race` takes the first to settle, and `any` takes the first to succeed.

A promise is pending until it settles to fulfilled or rejected, and then chains continue with then or catch.

```mermaid
stateDiagram-v2
  [*] --> Pending
  Pending --> Fulfilled: resolve(value)
  Pending --> Rejected: reject(error)
  Fulfilled --> [*]: then handlers run
  Rejected --> [*]: catch handlers run
```

{{< part "code" "Chains, combinators and rejections" >}}

```js {output=auto}
import { setTimeout as sleep } from "node:timers/promises";

const after = (ms, value) => sleep(ms).then(() => value);
const failAfter = (ms, message) => sleep(ms).then(() => { throw new Error(message); });

const log = [];
Promise.resolve(1)
  .then((n) => n + 1)
  .then((n) => { log.push(`step value ${n}`); return after(5, n * 10); })
  .then((n) => { log.push(`after waiting: ${n}`); throw new Error("step 4 failed"); })
  .then(() => log.push("skipped: an earlier step failed"))
  .catch((error) => log.push(`caught: ${error.message}`))
  .finally(() => log.push("finally runs either way"))
  .then(() => console.log("chain:", log));

await sleep(30);

console.log("all:", await Promise.all([after(5, "a"), after(1, "b"), 3]));
console.log("all fails fast:", await Promise.all([after(20, "slow"), failAfter(1, "boom")]).catch((error) => error.message));

const settled = await Promise.allSettled([after(1, "ok"), failAfter(2, "bad")]);
console.log("allSettled:", settled.map((r) => (r.status === "fulfilled" ? r.value : r.reason.message)));

console.log("race:", await Promise.race([after(30, "slow"), after(1, "fast")]));
console.log("any ignores failures:", await Promise.any([failAfter(1, "x"), after(5, "winner")]));
try {
  await Promise.any([failAfter(1, "one"), failAfter(2, "two")]);
} catch (error) {
  console.log("any with no success:", error.constructor.name, error.errors.map((e) => e.message));
}

const { promise, resolve } = Promise.withResolvers();
setTimeout(() => resolve("resolved from outside"), 1);
console.log("withResolvers:", await promise);

const order = [];
Promise.resolve().then(() => order.push("promise handler"));
order.push("synchronous code");
await sleep(1);
console.log("handlers are always asynchronous:", order);

const settledOnce = new Promise((res, rej) => { res("first"); rej(new Error("ignored")); res("ignored too"); });
console.log("a promise settles once:", await settledOnce);
```

```text {filename="Output"}
chain: [
  'step value 2',
  'after waiting: 20',
  'caught: step 4 failed',
  'finally runs either way'
]
all: [ 'a', 'b', 3 ]
all fails fast: boom
allSettled: [ 'ok', 'bad' ]
race: fast
any ignores failures: winner
any with no success: AggregateError [ 'one', 'two' ]
withResolvers: resolved from outside
handlers are always asynchronous: [ 'synchronous code', 'promise handler' ]
a promise settles once: first
```

Read the results:
- In the chain, a throw skipped the next `.then` and jumped to `.catch`. `finally` ran last.
- `all` returned the values in the **input order**, not the order of completion, and accepted plain values (`3`).
- `allSettled` never rejects. Use it when you need every result, including failures.
- `Promise.any` with no success rejects with an `AggregateError` that lists all reasons.

{{< part "ops" "Promise habits that prevent lost errors" >}}

- **Always return the promise inside `.then`.** Forgetting `return` makes the chain continue before the work is done, and errors in it are lost.
- **Never leave a rejection unhandled.** In Node.js 15 and later an unhandled rejection **ends the process** with an error. Every promise needs a `catch`, an `await` in a `try`, or to be returned to someone who handles it.
- **Do not create promises you do not need.** Wrapping a promise in `new Promise(...)` (the "explicit construction antipattern") hides errors. Return the existing promise.
- **`Promise.all` fails fast but does not cancel.** The other operations keep running after one fails. If they hold resources, cancel them with an `AbortSignal` (a later lesson).
- **Choose the combinator deliberately.** `all` when every result is required, `allSettled` when partial success is acceptable, `race` for a timeout, `any` for redundant sources (the first good answer).
- **A promise starts when it is created, not when you `await` it.** `const p = fetchData(); await other(); await p;` runs both at once. Creating a promise inside a function delays its start.
- **Do not run unbounded `Promise.all` over huge lists.** Ten thousand parallel requests overload your own process and the service you call. Limit concurrency (a later lesson).
- **Log with context.** A rejection without context ("fetch failed") is hard to trace. Wrap with `{ cause }` and add what you were doing.

| Symptom | Likely cause | First action |
|---|---|---|
| Process exits with `ERR_UNHANDLED_REJECTION` | A rejected promise has no handler | Add `catch`, or `await` it in a `try` |
| A step runs before the previous one finishes | Missing `return` in `.then` | Return the promise |
| Results arrive in the wrong order | Assuming completion order | Use `Promise.all`, which keeps input order |
| Memory and sockets spike | Too many parallel promises | Limit concurrency |

{{< part "impact" "What you can do now" >}}

- Read and write promise chains, and know the three states.
- Pick between `all`, `allSettled`, `race` and `any`.
- Make sure no rejection is left unhandled.

{{< callout type="exercise" title="Exercise: Write a timeout wrapper" >}}
Write `withTimeout(promise, ms)` that returns a promise that resolves or rejects like `promise` if it settles within `ms` milliseconds, and otherwise rejects with an `Error` whose message is `timed out after <ms> ms`. Use `Promise.race`, and make sure that the timer is **cleared** when the promise settles first (no stray timers).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { setTimeout as sleep } from "node:timers/promises";

function withTimeout(promise, ms) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`timed out after ${ms} ms`)), ms);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

assert.equal(await withTimeout(sleep(5, "fast"), 100), "fast");
await assert.rejects(withTimeout(sleep(200, "slow"), 10), { message: "timed out after 10 ms" });
await assert.rejects(withTimeout(Promise.reject(new Error("inner")), 100), { message: "inner" });
console.log(await withTimeout(Promise.resolve("done"), 50));
```

</details>

{{< quiz id="prom1" q="What happens to the other promises when Promise.all rejects?" options="They keep running but their results are ignored|They are cancelled|They are retried" answer="0" explain="Promise.all fails fast, but JavaScript cannot cancel a promise. The other work continues unless you cancel it yourself." >}}

**Further reading**

- [MDN: Using promises](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Using_promises)
- [MDN: Promise](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Promise)
- [Node.js documentation: process unhandledRejection](https://nodejs.org/api/process.html#event-unhandledrejection)
