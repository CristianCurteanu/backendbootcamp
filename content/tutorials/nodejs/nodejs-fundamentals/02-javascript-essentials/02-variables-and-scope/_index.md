---
title: "Variables and Scope"
linkTitle: "Variables and Scope"
description: "Use const and let correctly, understand block and function scope, hoisting and the temporal dead zone, and avoid the bugs that var and shared state cause."
weight: 2
---

{{< part "concept" "Why scope rules exist" >}}

A **variable** is a name for a value. **Scope** is the part of the code where that name is visible. If a name is visible too widely, any code can change it, and a bug in one place appears in another. The fewer places that can see a variable, the easier the program is to understand.

Modern JavaScript has three declarations:
- **`const`** creates a name that cannot be **reassigned**. Use it by default. (It does not freeze the value: a `const` object can still change its properties.)
- **`let`** creates a name that you can reassign, for counters and accumulators.
- **`var`** is the old form. It has function scope instead of block scope, and it is hoisted with the value `undefined`. Do not use it in new code.

`const` and `let` have **block scope**: a name exists only between the braces `{ }` where it is declared. They also have a **temporal dead zone**: using the name before its declaration line throws a `ReferenceError`, which is better than the silent `undefined` of `var`.

In an ES module, top-level variables belong to the **module**, not to a global object. Two files can use the same variable name without clashing.

{{< part "code" "See each rule fail or succeed" >}}

```js {output=auto}
const user = { name: "Ada" };
user.name = "Grace";                      // allowed: the object changes, the binding does not
console.log("const object can change:", user.name);

try {
  eval("const fixed = 1; fixed = 2;");
} catch (error) {
  console.log("reassigning const:", error.name);
}

{
  let inner = "visible only inside the block";
  var leaky = "var ignores the block";
  console.log(inner);
}
console.log("var leaks:", leaky, "| let does not:", typeof inner);

function useBeforeDeclaration() {
  try {
    console.log(late);
  } catch (error) {
    console.log("temporal dead zone:", error.name);
  }
  let late = 1;
  return late;
}
useBeforeDeclaration();
console.log("var is hoisted as undefined:", (() => { var result = typeof hoistedInside; var hoistedInside = 1; return result; })());

const callbacksVar = [];
for (var i = 0; i < 3; i += 1) callbacksVar.push(() => i);
const callbacksLet = [];
for (let j = 0; j < 3; j += 1) callbacksLet.push(() => j);
console.log("var loop captures one shared i:", callbacksVar.map((f) => f()));
console.log("let loop gets a new j each time:", callbacksLet.map((f) => f()));

console.log("module scope is not global:", typeof globalThis.user);
```

```text {filename="Output"}
const object can change: Grace
reassigning const: TypeError
visible only inside the block
var leaks: var ignores the block | let does not: undefined
temporal dead zone: ReferenceError
var is hoisted as undefined: undefined
var loop captures one shared i: [ 3, 3, 3 ]
let loop gets a new j each time: [ 0, 1, 2 ]
module scope is not global: undefined
```

Read the results:
- `const` protects the **name**, not the object. To freeze an object, use `Object.freeze` (a shallow freeze).
- `var` escaped its block. `let` did not.
- In the loop, all `var` callbacks see the same variable, which ended at `3`. Each `let` iteration has its own copy.
- The `user` variable is not a property of `globalThis`, so modules do not pollute each other.

{{< part "ops" "Scope habits that prevent bugs" >}}

- **Default to `const`.** Switch to `let` only when you must reassign. A reader then knows that a `const` name always means the same thing.
- **Keep scopes small.** Declare a variable near its first use, in the smallest block that needs it.
- **Avoid mutable module-level state.** A module is created once per process, so a top-level `let counter` is shared by every request. This is a common source of data leaking between users. Keep request data inside the handler function.
- **Never create accidental globals.** In ES modules (always strict mode), assigning to an undeclared name throws a `ReferenceError`. In old scripts it silently created a global.
- **Do not shadow names without a reason.** An inner `const user` hides an outer `user`, which confuses readers. Linters (`no-shadow`) catch it.
- **`const` is not immutability.** For configuration that must not change, use `Object.freeze`, and remember that it is shallow.
- **Use a linter.** ESLint rules such as `no-var`, `prefer-const` and `no-undef` enforce these habits automatically.

| Symptom | Likely cause | First action |
|---|---|---|
| `ReferenceError: Cannot access 'x' before initialization` | Use before the `let` or `const` line | Move the declaration up |
| `TypeError: Assignment to constant variable` | Reassigning a `const` | Use `let`, or create a new value |
| Callbacks in a loop all see the last value | `var` in the loop | Use `let` or `const` |
| One user sees another user's data | Request data stored at module level | Move it into the handler |

{{< part "impact" "What you can do now" >}}

- Choose between `const` and `let`, and explain why `var` is avoided.
- Predict which names are visible where, including the temporal dead zone.
- Spot shared module-level state that can leak data between requests.

{{< callout type="exercise" title="Exercise: Counters without shared state" >}}
Write `makeCounters(names)` that returns an object with one function per name; each function increments **its own** count and returns it. Calls must not affect other counters, and a second call to `makeCounters` must start again from zero. Use `const` and `let` only, and no module-level variables.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function makeCounters(names) {
  const counters = {};
  for (const name of names) {
    let count = 0;
    counters[name] = () => {
      count += 1;
      return count;
    };
  }
  return counters;
}

const first = makeCounters(["hits", "misses"]);
assert.equal(first.hits(), 1);
assert.equal(first.hits(), 2);
assert.equal(first.misses(), 1);
const second = makeCounters(["hits"]);
assert.equal(second.hits(), 1);
assert.equal(first.hits(), 3);
console.log(first.hits(), second.hits());
```

</details>

{{< quiz id="scope1" q="Which declaration has block scope and cannot be reassigned?" options="const|var|let" answer="0" explain="const has block scope and a fixed binding. let has block scope but can be reassigned, and var has function scope." >}}

**Further reading**

- [MDN: let](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/let)
- [MDN: const](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Statements/const)
- [MDN: Closures](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Closures)
