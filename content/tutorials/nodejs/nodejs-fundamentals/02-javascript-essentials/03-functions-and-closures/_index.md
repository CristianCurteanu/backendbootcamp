---
title: "Functions and Closures"
linkTitle: "Functions and Closures"
description: "Write functions as declarations, expressions and arrow functions, use default and rest parameters, and use closures to keep private state without classes."
weight: 3
---

{{< part "concept" "Why functions are values" >}}

In JavaScript, a **function is a value**, like a number or a string. You can store it in a variable, pass it to another function and return it from a function. This single idea explains callbacks, promises, middleware and most Node.js APIs: you give a function to the runtime, and it calls your function later.

Functions come in three common forms:
- A **declaration**: `function add(a, b) { return a + b; }`. It is hoisted, so you can call it before its line.
- An **expression**: `const add = function (a, b) { ... }`.
- An **arrow function**: `const add = (a, b) => a + b`. It is short, and it takes `this` from the place where it is written. Use it for callbacks and small helpers.

A **closure** is a function together with the variables from the place where it was created. Even after the outer function has returned, the inner function still sees those variables. Closures give you **private state** without classes: the variables cannot be reached except through the functions.

Parameters can have **defaults** (`retries = 3`) and a **rest** form (`...items`) that collects extra arguments into an array. JavaScript does not check the number of arguments, so a missing argument is `undefined`.

{{< part "code" "Functions as values, closures as state" >}}

```js {output=auto}
function declared(a, b) { return a + b; }
const arrow = (a, b = 10) => a + b;
console.log("forms:", declared(1, 2), arrow(1), arrow(1, 2), "| hoisted call before its line works:", early());
function early() { return "yes"; }

const sum = (...numbers) => numbers.reduce((total, n) => total + n, 0);
console.log("rest parameters:", sum(), sum(1, 2, 3), "| spread a list into arguments:", sum(...[4, 5]));

const byLength = (a, b) => a.length - b.length;
console.log("function passed as a value:", ["ccc", "a", "bb"].sort(byLength));

function makeCounter(start = 0) {
  let count = start;                         // private: only the returned functions can reach it
  return {
    next: () => ++count,
    reset: () => { count = start; },
  };
}
const counter = makeCounter(5);
console.log("closure state:", counter.next(), counter.next(), "| count is hidden:", counter.count);
counter.reset();
console.log("after reset:", counter.next());

const multiplier = (factor) => (value) => value * factor;
const triple = multiplier(3);
console.log("function that returns a function:", triple(14));

function memoize(fn) {
  const cache = new Map();
  return (key) => {
    if (!cache.has(key)) cache.set(key, fn(key));
    return cache.get(key);
  };
}
let calls = 0;
const slowSquare = memoize((n) => { calls += 1; return n * n; });
console.log("memoized:", slowSquare(9), slowSquare(9), "| the real function ran", calls, "time");

function whoAmI() { return this === undefined ? "undefined" : typeof this; }
const holder = { name: "holder", regular() { return this.name; }, arrow: () => typeof this };
console.log("this:", holder.regular(), "| detached:", whoAmI(), "| arrow takes this from the module:", holder.arrow());
```

```text {filename="Output"}
forms: 3 11 3 | hoisted call before its line works: yes
rest parameters: 0 6 | spread a list into arguments: 9
function passed as a value: [ 'a', 'bb', 'ccc' ]
closure state: 6 7 | count is hidden: undefined
after reset: 6
function that returns a function: 42
memoized: 81 81 | the real function ran 1 time
this: holder | detached: undefined | arrow takes this from the module: undefined
```

Read the results:
- `makeCounter` returned functions that keep using `count` after `makeCounter` finished. `counter.count` is `undefined`, so the state is private.
- `memoize` wraps a function and remembers results, so the inner function ran once.
- A regular method gets `this` from the **call** (`holder.regular()`). An arrow function gets it from where it was **written**. In a module the top-level `this` is `undefined`.

{{< part "ops" "Function habits for services" >}}

- **Keep functions small and single-purpose.** A function that does one thing is easy to test and to name.
- **Avoid hidden dependencies.** A function that reads a module-level variable behaves differently in different calls. Pass what it needs as parameters.
- **Closures keep memory alive.** A closure holds its variables as long as the closure exists. A long-lived closure (an event listener, a cache) that captures a large object prevents it from being freed. Remove listeners you no longer need.
- **Mutating parameters is a side effect.** `function f(list) { list.push(1); }` changes the caller's array. Copy first, or document it.
- **Do not memoize without limits.** The cache above grows with every new key. In a service, use a size limit or a time-to-live, or you create a memory leak.
- **Use arrow functions for callbacks, regular methods for object behaviour.** Arrow functions cannot be used with `new` and have no own `arguments`.
- **Name your functions.** Anonymous functions give poor stack traces. `const parse = (x) => ...` gets the name `parse`.
- **Pure functions are easiest to test.** Same input, same output, no side effects. Keep I/O at the edges.

| Symptom | Likely cause | First action |
|---|---|---|
| `TypeError: Cannot read properties of undefined (reading 'x')` inside a callback | Lost `this`, or a missing argument | Use an arrow function, or check the arguments |
| Memory grows steadily | Closure or cache that keeps references | Remove listeners, limit caches |
| The caller's data changed unexpectedly | A function mutated its parameter | Copy before changing |
| `NaN` from a function | A missing argument became `undefined` | Add defaults or validate |

{{< part "impact" "What you can do now" >}}

- Write functions in the three forms, with default and rest parameters.
- Use closures to hold private state, and recognise when they keep memory alive.
- Explain how `this` differs between regular and arrow functions.

{{< callout type="exercise" title="Exercise: Build a rate limiter with a closure" >}}
Write `createLimiter(max)` that returns a function `allow(key)`. The first `max` calls for the same key return `true`, and later calls for that key return `false`. Different keys are counted separately. The counts must be **private** to the limiter (not reachable from outside), and two limiters must not share counts. Also return a way to reset a key by adding a method `allow.reset(key)`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function createLimiter(max) {
  const counts = new Map();
  const allow = (key) => {
    const used = counts.get(key) ?? 0;
    if (used >= max) return false;
    counts.set(key, used + 1);
    return true;
  };
  allow.reset = (key) => { counts.delete(key); };
  return allow;
}

const a = createLimiter(2);
assert.deepEqual([a("x"), a("x"), a("x")], [true, true, false]);
assert.equal(a("y"), true);
const b = createLimiter(1);
assert.equal(b("x"), true);
a.reset("x");
assert.equal(a("x"), true);
assert.equal(b("x"), false);
assert.equal(a.counts, undefined);
console.log([a("x"), a("x")]);
```

</details>

{{< quiz id="fn1" q="What is a closure?" options="A function together with the variables from where it was created|A function that returns nothing|A function that runs only once" answer="0" explain="A closure keeps access to the variables of its creation scope, even after the outer function has returned." >}}

**Further reading**

- [MDN: Functions](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Functions)
- [MDN: Arrow function expressions](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Functions/Arrow_functions)
- [MDN: Closures](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Closures)
