---
title: "Why TypeScript"
linkTitle: "Why TypeScript"
description: "See what TypeScript adds to JavaScript, which bugs a type checker finds before the code runs, and why types disappear when Node.js runs the program."
weight: 1
---

{{< part "concept" "Why add types" >}}

JavaScript finds many mistakes only when the code **runs**: a misspelled property gives `undefined`, a string where a number was expected gives `NaN`, and a function called with the wrong arguments fails in production on the one path that no test covered.

**TypeScript** is JavaScript with a **type system**. You describe the shape of your data (`number`, `{ name: string }`, `"paid" | "pending"`), and a tool called the **type checker** (`tsc`) reads your code **before it runs** and reports places where the shapes do not fit. It finds typos, missing cases and wrong arguments in the editor, while you type.

Remember three facts:
1. **Types exist only at development time.** The checker is a separate step. When code runs, the types are **erased**, and what runs is plain JavaScript. A type cannot protect you from data that arrives at run time (a request body, a file). You still validate that.
2. **TypeScript adds no run-time behaviour** to the types themselves. A value of type `number` can still be `NaN`.
3. **You can adopt it step by step.** Every JavaScript file is valid TypeScript. Turn on `strict` mode for new code, and tighten the rest later.

The payoff in a backend: better editor help, safer refactoring (rename a field and the compiler lists every place that breaks), and documentation that cannot go stale.

{{< part "code" "What the checker finds, and what runs" >}}

The same function is first used wrongly. The compiler messages come from `tsc` 5.9 with `--strict`. They are shown as text, because a type error stops the checker, not Node.js. The second block runs the corrected code with Node.js, which strips the types.

```ts {tsc=error norun=true}
function total(prices: number[]): number {
  return prices.reduce((sum, price) => sum + price, 0);
}

total(["1", "2"]);
const user = { name: "Ada" };
console.log(user.nam);
let id: string = 42;
```

```text
error TS2322: Type 'string' is not assignable to type 'number'.     (the first "1")
error TS2322: Type 'string' is not assignable to type 'number'.     (the second "2")
error TS2551: Property 'nam' does not exist on type '{ name: string; }'. Did you mean 'name'?
error TS2322: Type 'number' is not assignable to type 'string'.
```

All four are real mistakes, and all four were found without running the program. Now the corrected version, which Node.js runs directly:

```ts {tsc=ok output=auto}
function total(prices: number[]): number {
  return prices.reduce((sum, price) => sum + price, 0);
}

const user = { name: "Ada" };
const id: number = 42;
console.log(total([1, 2]), user.name, id);

// Types are erased: at run time this is JavaScript, and the checker cannot see the data that arrives later.
const fromNetwork: unknown = JSON.parse('{"prices": ["1", "2"]}');
const prices = (fromNetwork as { prices: number[] }).prices;
console.log("a lie in the types still runs:", total(prices));
```

```text {filename="Output"}
3 Ada 42
a lie in the types still runs: 012
```

Read the results:
- The checker rejected wrong argument types, a misspelled property and a wrong assignment.
- The last line shows the limit. The assertion `as { prices: number[] }` told the compiler something the data did not satisfy, so the sum became the text `"012"` instead of a number. **Validate untrusted data at run time**, then let the types describe the validated result.

{{< part "ops" "Using TypeScript in a team" >}}

- **Turn on `strict`.** It enables `strictNullChecks` and other options. Without it, TypeScript misses the most common bug in JavaScript: `undefined` where a value was expected.
- **Run the type checker in CI.** `tsc --noEmit` checks types and writes no files. It is separate from running or building the code, so it needs its own step.
- **Avoid `any`.** It switches the checker off for that value, and the error appears later and farther away. Use `unknown` for values you do not know yet, and narrow them (a later lesson).
- **Avoid type assertions (`as`)** unless you have just checked the value. An assertion is a promise to the compiler, not a check.
- **Types do not validate input.** Combine them with run-time validation (a schema library, or your own checks) at every boundary: HTTP bodies, queues, files, environment variables.
- **Keep the TypeScript version fixed in `package.json`.** A new compiler version can find new errors in old code. Update on purpose.
- **Prefer inferred types for locals** and explicit types for function parameters and exported results. It keeps the code short and the public contracts clear.
- **Pay attention to build time on big projects.** Use `incremental` builds, and avoid very complex conditional types in hot paths.

| Symptom | Likely cause | First action |
|---|---|---|
| The code compiles, but fails at run time with the wrong data | The type described data that was never validated | Validate at the boundary |
| `Object is possibly 'undefined'` everywhere after enabling `strict` | The old code ignored missing values | Handle the missing case, or use `?.` and `??` |
| Types differ between editor and CI | Different TypeScript versions | Use the project's version (`npx tsc`) |
| `any` spreads through the code | One untyped input | Type the source, or use `unknown` |

{{< part "impact" "What you can do now" >}}

- Explain what a type checker finds, and why types are erased at run time.
- Read basic compiler errors, and tell a type error from a run-time error.
- Plan a safe adoption: strict mode, `tsc --noEmit` in CI, and validation at boundaries.

{{< callout type="exercise" title="Exercise: Add types to an untyped function" >}}
Write `applyDiscount(price, percent)` in TypeScript, with parameter types `number` and a return type `number`. It must return the price after a percentage discount, rounded to two decimals, and **throw a `RangeError`** when `percent` is outside 0 to 100 or `price` is negative. Include a check that `tsc` rejects a call with a string argument (as a `tsc=error` block), and a runnable block with assertions.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```ts {tsc=error norun=true}
declare function applyDiscount(price: number, percent: number): number;
applyDiscount("100", 10);
```

```ts {tsc=ok check=true}
import assert from "node:assert/strict";

function applyDiscount(price: number, percent: number): number {
  if (price < 0 || percent < 0 || percent > 100) {
    throw new RangeError("price must be >= 0 and percent between 0 and 100");
  }
  return Math.round(price * (1 - percent / 100) * 100) / 100;
}

assert.equal(applyDiscount(100, 15), 85);
assert.equal(applyDiscount(19.99, 10), 17.99);
assert.throws(() => applyDiscount(10, 101), RangeError);
assert.throws(() => applyDiscount(-1, 10), RangeError);
console.log(applyDiscount(80, 25));
```

</details>

{{< quiz id="ts1" q="What happens to TypeScript types when the program runs?" options="They are erased, and plain JavaScript runs|They validate every value|They make the code faster" answer="0" explain="Types exist only for the checker. At run time there is only JavaScript, so untrusted data still needs validation." >}}

**Further reading**

- [TypeScript Handbook: The Basics](https://www.typescriptlang.org/docs/handbook/2/basic-types.html)
- [Node.js documentation: Running TypeScript natively](https://nodejs.org/api/typescript.html)
- [TypeScript documentation: TSConfig reference, strict](https://www.typescriptlang.org/tsconfig/#strict)
