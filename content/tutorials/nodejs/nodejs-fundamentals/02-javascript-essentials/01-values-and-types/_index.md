---
title: "Values and Types"
linkTitle: "Values and Types"
description: "Learn the JavaScript types, how typeof, equality and type coercion behave, and why null, undefined, NaN and floating-point numbers cause real backend bugs."
weight: 1
---

{{< part "concept" "Why types matter in a language that hides them" >}}

JavaScript is **dynamically typed**: a variable has no type, but every **value** does. The language converts values between types on its own, which is convenient and a source of surprising bugs. A backend receives text from the network and must decide, for each value, what it really is.

JavaScript has seven **primitive** types and one structured type:
- `string`, `number`, `boolean`, `bigint`, `symbol`, `undefined` and `null` are primitives. They are **immutable** values.
- `object` covers everything else: plain objects, arrays, functions, dates, maps. Objects are compared by **reference**, not by content.

Three facts explain most surprises:
1. All ordinary numbers are **64-bit floating-point**. `0.1 + 0.2` is not `0.3`, and integers above `2^53 - 1` lose precision. Use `bigint` for large integers, and integer cents for money.
2. **`==` converts types, `===` does not.** Use `===` and `!==` always.
3. **`undefined` means "no value was given" and `null` means "there is deliberately no value".** The operator `??` treats both as missing, and `||` treats every **falsy** value (`0`, `""`, `false`, `NaN`) as missing, which is often a bug.

{{< part "code" "Types, equality and truthiness in practice" >}}

```js {output=auto}
const samples = [42, "42", true, null, undefined, 10n, Symbol("id"), { a: 1 }, [1], () => 0];
console.log(samples.map((value) => typeof value).join(" "));
console.log("null is an object?", typeof null, "| use Array.isArray:", Array.isArray([1]), Array.isArray({}));

console.log("== vs ===:", 1 == "1", 1 === "1", null == undefined, null === undefined);
console.log("floats:", 0.1 + 0.2, 0.1 + 0.2 === 0.3, Math.abs(0.1 + 0.2 - 0.3) < Number.EPSILON);
console.log("big integers:", Number.MAX_SAFE_INTEGER + 2, 9007199254740993n);
console.log("NaN:", Number("abc"), NaN === NaN, Number.isNaN(NaN), Number.isNaN("abc"));
console.log("falsy values:", [0, "", false, null, undefined, NaN].map(Boolean).join(" "), "| [] and {} are truthy:", Boolean([]), Boolean({}));

const limit = 0;
console.log("|| vs ??:", limit || 10, limit ?? 10, null ?? "default");

const a = { id: 1 };
const b = { id: 1 };
console.log("objects compare by reference:", a === b, a === a, JSON.stringify(a) === JSON.stringify(b));
console.log("parsing text:", Number("42"), Number(""), Number("4 2"), parseInt("42px", 10), Number.parseFloat("3.5kg"));
```

```text {filename="Output"}
number string boolean object undefined bigint symbol object object function
null is an object? object | use Array.isArray: true false
== vs ===: true false true false
floats: 0.30000000000000004 false true
big integers: 9007199254740992 9007199254740993n
NaN: NaN false true false
falsy values: false false false false false false | [] and {} are truthy: true true
|| vs ??: 10 0 default
objects compare by reference: false true true
parsing text: 42 0 NaN 42 3.5
```

Read the results:
- `typeof null` is `"object"`, a historical mistake that cannot be fixed. Check for `null` explicitly.
- `0.1 + 0.2` gives `0.30000000000000004`. Compare floats with a tolerance, never with `===`.
- `Number("")` is `0` and `Number("4 2")` is `NaN`. Validate input before you convert it.
- `||` replaced the valid value `0` with `10`. `??` kept it.

{{< part "ops" "Type problems in production" >}}

- **Validate at the boundary.** Everything from JSON, query strings, headers and environment variables is text or unknown. Convert and check it once, at the edge, and work with known types inside.
- **Use `===` and `!==`.** Treat `==` as a code-review finding.
- **Money is not a float.** Store integer cents (or a decimal library) and format at the edge. `0.1 + 0.2` in an invoice is a real incident.
- **Large IDs lose precision.** A 64-bit database ID sent as a JSON number can change after `JSON.parse`. Send big IDs as strings, or parse them as `bigint`. `JSON.stringify` cannot serialise a `bigint` and throws.
- **Use `Number.isNaN` and `Number.isInteger`, not the global `isNaN`.** The global one converts first, so `isNaN("abc")` is `true` for the wrong reason.
- **Dates are objects with traps.** Store times in UTC, as ISO 8601 text (`2025-03-14T12:00:00Z`).
- **Beware prototype pollution.** Never merge untrusted objects with keys such as `__proto__` into your own. Use `Object.create(null)` or a `Map` for dictionaries of user keys.
- **Add types where it helps.** TypeScript (a later module) checks these rules before the code runs.

| Symptom | Likely cause | First action |
|---|---|---|
| `NaN` in a result | Arithmetic on a missing or non-numeric value | Validate and convert input first |
| `"1" + 2` gives `"12"` | `+` concatenates when one side is a string | Convert with `Number()` explicitly |
| Cents are off by one | Floating-point money | Use integer cents |
| An ID changes after parsing | Number above `2^53 - 1` | Transport the ID as a string |

{{< part "impact" "What you can do now" >}}

- Name the types, and predict what `typeof`, `==` and `===` return.
- Explain floating-point and large-integer limits, and choose a safer representation.
- Convert and validate input at the boundary of a service.

{{< callout type="exercise" title="Exercise: Parse a quantity" >}}
Write `parseQuantity(text)` that returns an **integer** from `1` to `999` when `text` is a string of digits only (surrounding spaces allowed), and otherwise returns `null`. It must reject `""`, `"0"`, `"1.5"`, `"12abc"`, `"-3"`, `"1000"` and non-strings. Do not use `parseInt` alone, because `parseInt("12abc")` is `12`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function parseQuantity(text) {
  if (typeof text !== "string") return null;
  const trimmed = text.trim();
  if (!/^\d+$/.test(trimmed)) return null;
  const value = Number(trimmed);
  return value >= 1 && value <= 999 ? value : null;
}

assert.equal(parseQuantity(" 12 "), 12);
assert.equal(parseQuantity("999"), 999);
for (const bad of ["", "0", "1.5", "12abc", "-3", "1000", null, 7, undefined]) {
  assert.equal(parseQuantity(bad), null, String(bad));
}
console.log(parseQuantity("42"), parseQuantity("42x"));
```

</details>

{{< quiz id="js1" q="What does 0" options="|10 evaluate to?|10|0|null" answer="0" explain="The OR operator replaces any falsy value, including 0. Use ?? when only null and undefined mean missing." >}}

**Further reading**

- [MDN: JavaScript data types and data structures](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Data_structures)
- [MDN: Equality comparisons and sameness](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Equality_comparisons_and_sameness)
- [ECMAScript Language Specification](https://tc39.es/ecma262/)
