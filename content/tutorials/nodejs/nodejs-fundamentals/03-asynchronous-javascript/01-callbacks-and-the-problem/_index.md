---
title: "Callbacks and the Problem They Solve"
linkTitle: "Callbacks and the Problem They Solve"
description: "Understand why Node.js code is asynchronous, how error-first callbacks work, why nested callbacks become unmanageable, and how promisify bridges to promises."
weight: 1
---

{{< part "concept" "Why code waits without blocking" >}}

Reading a file takes milliseconds, a network call may take seconds. A program that stops and waits wastes all of that time, and in Node.js it would also stop every other request, because there is only one JavaScript thread. So Node.js APIs are **asynchronous**: you start an operation, give it a function, and continue. When the operation ends, the runtime calls your function. That function is a **callback**.

Node.js uses one convention for callbacks, the **error-first callback**: the first parameter is the error (or `null`), and the result comes second: `(error, result) => { ... }`. You must check the error before you use the result.

Callbacks work for one step. For several steps in order, each callback is placed **inside** the previous one, and the code drifts to the right in a "pyramid" (callback hell). Error handling is repeated at every level, and loops and parallel work are awkward. There is a deeper problem too: with a callback you hand control of your code to someone else, and you trust them to call it **once**, **later**, and with the right arguments. Promises, the next lesson, fix these problems. You still need callbacks, because many Node.js APIs and older libraries use them, and `util.promisify` converts them.

Nested callbacks drift to the right and make errors hard to handle, which is why promises were added.

```mermaid
flowchart TD
  A["readFile(a, cb)"] --> B["inside cb: readFile(b, cb)"] --> C["inside cb: readFile(c, cb)"] --> D["Error handling repeated at every level"]
```

{{< part "code" "Callbacks, their problems, and the bridge to promises" >}}

```js {output=auto}
import { readFile, writeFile, mkdtemp } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { promisify } from "node:util";
import { setTimeout as sleep } from "node:timers/promises";

mkdtemp(join(tmpdir(), "cb-"), (error, dir) => {
  if (error) return console.error("mkdtemp failed", error);
  const file = join(dir, "data.txt");
  writeFile(file, "hello callbacks", (error) => {
    if (error) return console.error("write failed", error);
    readFile(file, "utf8", (error, text) => {
      if (error) return console.error("read failed", error);
      console.log("nested three levels deep:", text);
      readFile(join(dir, "missing.txt"), "utf8", (error) => {
        console.log("error-first: code =", error.code, "| result is undefined");
        afterCallbacks();
      });
    });
  });
});

console.log("this line runs first, before any callback");

async function afterCallbacks() {
  const readFileAsync = promisify(readFile);
  try {
    await readFileAsync("/definitely/not/here.txt", "utf8");
  } catch (error) {
    console.log("promisify turns the callback into a promise:", error.code);
  }

  // Callback problems in one place:
  const calls = [];
  const buggyApi = (done) => { done(null, "first"); done(null, "second"); };
  buggyApi((error, value) => calls.push(value));
  console.log("a callback that is called twice, runs your code twice:", calls);

  process.once("uncaughtException", (error) => console.log("an error thrown inside a callback escapes try/catch:", error.message));
  try {
    setTimeout(() => { throw new Error("thrown inside a callback"); }, 0);
  } catch {
    console.log("never reached");
  }
  await sleep(10);
}
```

```text {filename="Output"}
this line runs first, before any callback
nested three levels deep: hello callbacks
error-first: code = ENOENT | result is undefined
promisify turns the callback into a promise: ENOENT
a callback that is called twice, runs your code twice: [ 'first', 'second' ]
an error thrown inside a callback escapes try/catch: thrown inside a callback
```

Read the results:
- The line after `mkdtemp(...)` ran **first**. The callbacks ran later, one inside another.
- The missing file gave an error with `code` set to `ENOENT`, and the result was not defined.
- `promisify` turned a callback function into one that returns a promise, so `await` and `try`/`catch` work.
- A callback that is called twice, runs your logic twice. A `try`/`catch` around the *start* of an operation cannot catch an error that is thrown *later*, inside the callback. Without a handler, that error ends the process.

{{< part "ops" "Working with callbacks safely" >}}

- **Check the error first, every time.** `if (error) return handle(error)` at the top of each callback. Forgetting it turns a failure into a confusing `undefined`.
- **Call the callback exactly once.** Return right after you call it, so that code below does not call it a second time.
- **Be consistent: always asynchronous or always synchronous.** A function that sometimes calls the callback immediately and sometimes later (for example with a cache hit) causes ordering bugs. Use `queueMicrotask` or `process.nextTick` to make early results asynchronous.
- **Do not throw inside a callback.** The exception cannot reach the caller's `try`/`catch`, and in Node.js an uncaught exception ends the process. Pass the error to the callback instead.
- **Prefer the promise APIs.** Use `node:fs/promises`, `node:timers/promises` and friends. Use `promisify` only for older callback code.
- **Flatten with named functions.** If you must use callbacks, give each step a name and avoid indentation levels.
- **Do not use the synchronous variants in servers.** `readFileSync` blocks the event loop for every user. They are fine for start-up code and scripts.
- **Callbacks keep the event loop alive.** A pending operation stops the process from exiting. A timer that you no longer need should be cleared or `unref()`'d.

| Symptom | Likely cause | First action |
|---|---|---|
| `TypeError: Cannot read properties of undefined` in a callback | The error was not checked, so `result` is `undefined` | Check `error` first |
| Code runs twice | The callback was called twice | Return after the first call |
| Process crashes with an uncaught exception | A throw inside a callback | Pass errors to the callback |
| Items processed out of order | Callbacks inside a loop finish at different times | Use promises with `await` |

{{< part "impact" "What you can do now" >}}

- Write and read error-first callbacks, and explain why the code after the call runs first.
- Recognise callback hell and the risks of unreliable callbacks.
- Convert a callback API to promises with `promisify`.

{{< callout type="exercise" title="Exercise: Promisify by hand" >}}
Write `promisify(fn)` that takes a function whose **last argument** is an error-first callback, and returns a function that returns a promise instead. The promise rejects with the error, or resolves with the result. Test it with a fake function that calls its callback asynchronously (with `setImmediate`), once with success and once with an error.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function promisify(fn) {
  return (...args) =>
    new Promise((resolve, reject) => {
      fn(...args, (error, result) => {
        if (error) reject(error);
        else resolve(result);
      });
    });
}

const divide = (a, b, callback) => {
  setImmediate(() => {
    if (b === 0) callback(new RangeError("division by zero"));
    else callback(null, a / b);
  });
};

const divideAsync = promisify(divide);
assert.equal(await divideAsync(10, 4), 2.5);
await assert.rejects(divideAsync(1, 0), { name: "RangeError", message: "division by zero" });
console.log(await divideAsync(9, 3));
```

</details>

{{< quiz id="cb1" q="In an error-first callback, what is the first parameter?" options="The error, or null|The result|The next callback" answer="0" explain="Node.js passes the error first, and the result second, so you check the error before using the result." >}}

**Further reading**

- [Node.js documentation: Asynchronous flow control](https://nodejs.org/en/learn/asynchronous-work/javascript-asynchronous-programming-and-callbacks)
- [Node.js documentation: util.promisify](https://nodejs.org/api/util.html#utilpromisifyoriginal)
- [Node.js documentation: fs callback API](https://nodejs.org/api/fs.html#callback-api)
