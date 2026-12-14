---
title: "Destructuring, Spread and Rest"
linkTitle: "Destructuring, Spread and Rest"
description: "Unpack objects and arrays with destructuring, combine them with spread, collect arguments with rest, and use these tools to write clear functions and options."
weight: 5
---

{{< part "concept" "Why these three tools exist" >}}

Backend code handles records all day: a request has a `method`, a `url` and `headers`; a function receives an options object. Before ES2015 you wrote `const method = request.method; const url = request.url;` again and again. **Destructuring** takes values out of an object or array in one line. **Spread** (`...x`) copies the items of an object or array into a new one. **Rest** (`...x` in a parameter or a pattern) collects the remaining items.

The same three dots mean two opposite things, depending on the position:
- **On the right** or in a call, `...` **spreads** items out: `{ ...defaults, ...options }`.
- **On the left** or in a parameter list, `...` **gathers** the rest: `const [first, ...others] = list`.

A very common use is the **options object**: a function takes one object, and destructuring gives each option a name and a default. Callers then pass options by name, in any order, and can leave out the ones they do not need.

{{< part "code" "Unpack, merge and gather" >}}

```js {output=auto}
const request = { method: "POST", url: "/orders?limit=5", headers: { "content-type": "application/json", "x-id": "7" }, body: '{"qty":2}' };

const { method, url, headers: { "x-id": requestId }, missing = "default value" } = request;
console.log("object destructuring:", method, url, requestId, missing);

const { body, ...withoutBody } = request;
console.log("rest in an object:", Object.keys(withoutBody).join(","), "| body kept apart:", body);

const [first, , third = "none", ...others] = ["a", "b", undefined, "d", "e"];
console.log("array destructuring:", first, third, others);

let x = 1;
let y = 2;
[x, y] = [y, x];
console.log("swap without a temporary variable:", x, y);

const defaults = { retries: 3, timeout: 1000, verbose: false };
const options = { timeout: 250, verbose: undefined };
console.log("spread merge, later keys win:", { ...defaults, ...options });
console.log("undefined overwrites a default when spread:", { ...defaults, ...options }.verbose === undefined);

function connect({ host, port = 5432, ssl = false, ...rest } = {}) {
  return `${host}:${port} ssl=${ssl} extra=${JSON.stringify(rest)}`;
}
console.log("options object:", connect({ host: "db", ssl: true, application: "api" }));
console.log("no argument at all:", connect());

const parts = ["b", "c"];
console.log("spread arrays:", ["a", ...parts, "d"], "| copy:", [...parts] !== parts);
console.log("spread a string and a Set:", [..."hey"], [...new Set([1, 1, 2])], "| Math.max:", Math.max(...[3, 9, 4]));

for (const [key, value] of Object.entries({ a: 1, b: 2 })) console.log("loop pattern:", key, value);
try {
  const { inner } = null;
} catch (error) {
  console.log("destructuring null:", error.name);
}
```

```text {filename="Output"}
object destructuring: POST /orders?limit=5 7 default value
rest in an object: method,url,headers | body kept apart: {"qty":2}
array destructuring: a none [ 'd', 'e' ]
swap without a temporary variable: 2 1
spread merge, later keys win: { retries: 3, timeout: 250, verbose: undefined }
undefined overwrites a default when spread: true
options object: db:5432 ssl=true extra={"application":"api"}
no argument at all: undefined:5432 ssl=false extra={}
spread arrays: [ 'a', 'b', 'c', 'd' ] | copy: true
spread a string and a Set: [ 'h', 'e', 'y' ] [ 1, 2 ] | Math.max: 9
loop pattern: a 1
loop pattern: b 2
destructuring null: TypeError
```

Read the results:
- `headers: { "x-id": requestId }` reached into a nested object and **renamed** the value.
- `{ ...defaults, ...options }` merged two objects. Later keys win, even when their value is `undefined`, which removed the default for `verbose`.
- `connect()` works without an argument because the parameter has the default `= {}`.
- Destructuring `null` or `undefined` throws a `TypeError`.

{{< part "ops" "Where these tools help and where they hurt" >}}

- **Use an options object when a function has more than two or three parameters.** `connect({ host, port })` is clearer than `connect("db", 5432, false, true)`, and you can add options later without breaking callers.
- **Always default the whole parameter** (`= {}`), or the function throws when called without arguments.
- **Spread copies only one level.** Nested objects are still shared (see the previous lesson). Do not use it as a deep copy.
- **Order matters in a merge.** Put the defaults first and the caller's values last. Beware of `undefined` values that overwrite defaults, and filter them out when you build options from untrusted input.
- **Do not spread untrusted objects into your own.** `{ ...userInput }` copies every key the caller sent, including fields such as `isAdmin`. Pick the fields you accept: `const { name, email } = input`. This prevents **mass assignment** vulnerabilities.
- **Spread into function calls has a limit.** `Math.max(...hugeArray)` can throw a `RangeError` for arrays with hundreds of thousands of items. Use `reduce` or a loop.
- **Spread in a loop is slow.** `acc = { ...acc, [k]: v }` inside `reduce` copies the object each time (quadratic cost). Mutate an accumulator you own.
- **Keep patterns readable.** A pattern with four levels of nesting and renames is harder to read than two simple lines.

| Symptom | Likely cause | First action |
|---|---|---|
| `Cannot destructure property 'x' of undefined` | The value is `undefined` or `null` | Add `= {}` or check first |
| A default option is ignored | The caller passed `undefined` explicitly and you spread it | Filter undefined values, or use destructuring defaults |
| Extra fields reach the database | Spreading request data | Whitelist the fields |
| `RangeError: Maximum call stack size exceeded` | Spreading a huge array into a call | Use `reduce` or a loop |

{{< part "impact" "What you can do now" >}}

- Unpack objects and arrays, rename and default values, and swap without a temporary.
- Merge options safely, and know that spread copies one level.
- Design functions around an options object and avoid mass assignment.

{{< callout type="exercise" title="Exercise: Safe options and picking fields" >}}
Write `pick(object, keys)` that returns a **new** object with only the listed keys that exist on `object` (missing keys are left out). Then write `withDefaults(options)` that merges `{ retries: 3, timeout: 1000 }` with `options`, but **ignores options whose value is `undefined`**. Neither function may change its input.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function pick(object, keys) {
  const result = {};
  for (const key of keys) {
    if (Object.hasOwn(object, key)) result[key] = object[key];
  }
  return result;
}

function withDefaults(options = {}) {
  const defined = Object.fromEntries(Object.entries(options).filter(([, value]) => value !== undefined));
  return { retries: 3, timeout: 1000, ...defined };
}

const input = Object.freeze({ name: "Ada", email: "ada@example.org", isAdmin: true });
assert.deepEqual(pick(input, ["name", "email", "phone"]), { name: "Ada", email: "ada@example.org" });
assert.deepEqual(withDefaults({ timeout: 250, retries: undefined }), { retries: 3, timeout: 250 });
assert.deepEqual(withDefaults(), { retries: 3, timeout: 1000 });
console.log(pick(input, ["name"]), withDefaults({ retries: 0 }));
```

</details>

{{< quiz id="spread1" q="What does { ...defaults, ...options } do when both have the same key?" options="The value from options wins|The value from defaults wins|It throws an error" answer="0" explain="With spread, later keys overwrite earlier ones, so the caller's options replace the defaults." >}}

**Further reading**

- [MDN: Destructuring assignment](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/Destructuring_assignment)
- [MDN: Spread syntax](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/Spread_syntax)
- [MDN: Rest parameters](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Functions/rest_parameters)
