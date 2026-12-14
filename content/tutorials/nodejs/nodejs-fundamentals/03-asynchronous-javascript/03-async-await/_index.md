---
title: "Async and Await"
linkTitle: "Async and Await"
description: "Write asynchronous code that reads like synchronous code with async and await, and avoid the mistakes that make it slow, sequential or silently broken."
weight: 3
---

{{< part "concept" "Why async and await" >}}

Promise chains are flat, but they still read as a list of callbacks. **`async` and `await`** are syntax over promises that make asynchronous code look like ordinary code:
- An **`async` function** always returns a promise. A `return` inside it resolves the promise, and a `throw` rejects it.
- **`await`** pauses *that function* until a promise settles, then gives you the value, or throws the rejection. The rest of the program keeps running during the pause. The thread is never blocked.

Because `await` turns a rejection into a **throw**, ordinary `try`/`catch`/`finally` handle asynchronous errors. In an ES module you can also use **top-level `await`**.

The danger is that `await` makes slow code look the same as fast code. Writing `await` for each independent call runs them **one after another**, and adds up the waiting. To run them at the same time, start all of them first, then await the group.

await pauses the async function and gives control back, then resumes with the result or throws the rejection.

```mermaid
sequenceDiagram
  participant F as async function
  participant L as Event loop
  participant IO as Slow operation
  F->>IO: start (await)
  F-->>L: function pauses, others can run
  IO-->>L: promise settles
  L->>F: resume with the value, or throw
```

{{< part "code" "Sequential, parallel and the classic mistakes" >}}

### An async function and its errors

An async function returns a promise, and try and catch handle a rejection.

```js {output=auto}
import { setTimeout as sleep } from "node:timers/promises";

const fetchUser = async (id) => {
  await sleep(20);
  if (id < 0) throw new RangeError(`bad id ${id}`);
  return { id, name: `user${id}` };
};

console.log("async functions return promises:", fetchUser(1) instanceof Promise);

try {
  const user = await fetchUser(-1);
  console.log("not reached", user);
} catch (error) {
  console.log("await turns a rejection into a throw:", error.name, error.message);
} finally {
  console.log("finally runs too");
}

```

### Sequential and concurrent awaits

Awaiting one call after another is sequential, and starting them together is concurrent.

```js {cont=true}
async function timed(label, work) {
  const start = performance.now();
  const result = await work();
  const ms = performance.now() - start;
  return { label, result, waited: ms >= 55 ? "about 3 delays" : "about 1 delay" };
}

const ids = [1, 2, 3];
console.log(await timed("sequential", async () => {
  const users = [];
  for (const id of ids) users.push(await fetchUser(id));
  return users.length;
}));
console.log(await timed("parallel", async () => (await Promise.all(ids.map((id) => fetchUser(id)))).length));

const results = [];
ids.forEach(async (id) => { results.push(await fetchUser(id)); });
console.log("forEach does not wait for async callbacks:", results.length);
await sleep(40);
console.log("they finished later:", results.length);

const started = fetchUser(7);
await sleep(1);
console.log("a promise starts when it is created:", await started);

```

### return await, and async iteration

return await keeps the function in the stack trace and in the try block, and for await reads an async generator.

```js {cont=true}
async function returnAwait(promise) {
  try {
    return await promise;
  } catch (error) {
    return `handled: ${error.message}`;
  }
}
async function returnWithout(promise) {
  try {
    return promise;
  } catch (error) {
    return `handled: ${error.message}`;
  }
}
console.log("return await inside try:", await returnAwait(fetchUser(-2)));
console.log("return without await skips the catch:", await returnWithout(fetchUser(-2)).catch((e) => `caller got: ${e.message}`));

for await (const value of (async function* () { yield "streamed"; yield "values"; })()) console.log("for await:", value);
```

```text {filename="Output"}
async functions return promises: true
await turns a rejection into a throw: RangeError bad id -1
finally runs too
{ label: 'sequential', result: 3, waited: 'about 3 delays' }
{ label: 'parallel', result: 3, waited: 'about 1 delay' }
forEach does not wait for async callbacks: 0
they finished later: 3
a promise starts when it is created: { id: 7, name: 'user7' }
return await inside try: handled: bad id -2
return without await skips the catch: caller got: bad id -2
for await: streamed
for await: values
```

Read the results:
- The sequential version waited for three delays in a row, the parallel version for about one.
- `forEach` ignores the promises returned by an async callback, so the code after it ran **before** the results existed.
- `return promise` without `await` inside `try` skipped the `catch`, because the function returned before the promise rejected. Use `return await` when you want to handle the error there.

{{< part "ops" "Async code that behaves in production" >}}

- **Parallelise independent work.** `const [user, orders] = await Promise.all([getUser(id), getOrders(id)])` takes the time of the slower call, not the sum. Keep sequence only where the second call needs the first result.
- **Never use `forEach` with `await`.** Use `for...of` for a sequence, or `Promise.all(array.map(...))` for parallel work.
- **Limit parallelism for big lists.** See the next lesson.
- **Handle errors at the right level.** Let errors travel up to a layer that can respond (an HTTP handler that returns `500`), instead of wrapping every `await` in a `try`.
- **Never leave a floating promise.** Calling an async function without `await` or `catch` hides its failure and may crash the process later. Lint rule: `no-floating-promises`. If you intentionally do not wait, attach a `.catch`.
- **Do not `await` in a hot loop without need.** Each `await` yields to the event loop, which is good for fairness, but it adds overhead for tight, synchronous work.
- **`async` is not parallelism.** An async function still runs on one thread. A CPU-heavy loop inside it blocks the process, as before.
- **Use `AbortSignal` for timeouts.** An `await` that never settles hangs the caller forever. Give every external call a time limit.
- **Keep stack traces useful.** Modern V8 builds async stack traces through `await`. Wrap errors with `{ cause }`, and give async functions names.

| Symptom | Likely cause | First action |
|---|---|---|
| The code is slower than expected | Independent awaits run sequentially | Start the promises, then `Promise.all` |
| Code after `forEach` runs too early | `forEach` ignores returned promises | Use `for...of` or `Promise.all(map())` |
| A `catch` never runs | `return promise` without `await` in a `try` | Use `return await` |
| Process dies with an unhandled rejection | Floating promise from an async call | `await` it, or add `.catch` |

{{< part "impact" "What you can do now" >}}

- Write async functions, handle errors with `try`/`catch`/`finally`, and use top-level `await`.
- Choose between sequential and parallel execution, and avoid the `forEach` trap.
- Find floating promises and decide where an error should be handled.

{{< callout type="exercise" title="Exercise: Fetch in parallel, in order" >}}
Write `loadAll(ids, fetchOne)` that calls `fetchOne(id)` (an async function) for every id **at the same time**, and returns an array of results **in the same order as `ids`**. If any call fails, the returned promise must reject with that error. Also write `loadSequentially(ids, fetchOne)` that does the same one at a time. Prove with a fake `fetchOne` that records start order and active count that the first one starts all calls before any finishes, and the second never has more than one active.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { setTimeout as sleep } from "node:timers/promises";

const loadAll = (ids, fetchOne) => Promise.all(ids.map((id) => fetchOne(id)));

async function loadSequentially(ids, fetchOne) {
  const results = [];
  for (const id of ids) results.push(await fetchOne(id));
  return results;
}

function makeFake() {
  const state = { active: 0, maxActive: 0 };
  const fetchOne = async (id) => {
    state.active += 1;
    state.maxActive = Math.max(state.maxActive, state.active);
    await sleep(10 - id);                      // later ids finish first
    state.active -= 1;
    if (id === 99) throw new Error("failed 99");
    return id * 2;
  };
  return { state, fetchOne };
}

const parallel = makeFake();
assert.deepEqual(await loadAll([1, 2, 3], parallel.fetchOne), [2, 4, 6]);
assert.equal(parallel.state.maxActive, 3);

const sequential = makeFake();
assert.deepEqual(await loadSequentially([1, 2, 3], sequential.fetchOne), [2, 4, 6]);
assert.equal(sequential.state.maxActive, 1);

await assert.rejects(loadAll([1, 99], makeFake().fetchOne), { message: "failed 99" });
console.log(parallel.state, sequential.state);
```

</details>

{{< quiz id="aw1" q="Why does items.forEach(async ...) not wait for the work to finish?" options="forEach ignores the promises that the callback returns|forEach is asynchronous|await is not allowed in callbacks" answer="0" explain="forEach calls the callback and discards the returned promise, so the code after it continues at once." >}}

**Further reading**

- [MDN: async function](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/async_function)
- [MDN: await](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/await)
- [Node.js documentation: Diagnostics, async stack traces](https://nodejs.org/en/learn/diagnostics/user-journey)
