---
title: "Unions and Narrowing"
linkTitle: "Unions and Narrowing"
description: "Model alternatives with union types, narrow them with checks and discriminated unions, and let the compiler prove that every case is handled."
weight: 3
---

{{< part "concept" "Why unions are the most useful type" >}}

Real data comes in several forms. An API answer is a success **or** an error. A payment is card **or** bank transfer. A value is present **or** `null`. In many languages you model this with a class hierarchy or with nullable fields that are valid only sometimes. TypeScript has a direct tool: the **union type** `A | B`, a value that is one of several types.

The compiler tracks what you know. When you check which alternative you have, TypeScript **narrows** the type inside that branch: after `typeof value === "string"`, `value` is a `string`. Narrowing works with `typeof`, `instanceof`, `in`, equality, truthiness checks, and your own **type predicates** (`value is User`).

The strongest pattern is the **discriminated union**: every alternative has a field with a distinct literal value (the **discriminant**), such as `kind: "circle"`. A `switch` on that field narrows each branch to one alternative. If you add a new alternative and forget a branch, the compiler reports an error through the **exhaustiveness check**: assign the leftover value to `never`.

{{< part "code" "Discriminated unions and exhaustiveness" >}}

```ts {tsc=ok output=auto}
type Result<T> = { ok: true; value: T } | { ok: false; error: string };

function parsePort(text: string): Result<number> {
  const port = Number(text);
  return Number.isInteger(port) && port >= 1 && port <= 65535
    ? { ok: true, value: port }
    : { ok: false, error: `invalid port: ${JSON.stringify(text)}` };
}

for (const input of ["8080", "http"]) {
  const result = parsePort(input);
  if (result.ok) console.log("port", result.value.toFixed(0));      // here: { ok: true; value: number }
  else console.log("error:", result.error);                         // here: { ok: false; error: string }
}

type Shape =
  | { kind: "circle"; radius: number }
  | { kind: "rectangle"; width: number; height: number };

function assertNever(value: never): never {
  throw new Error(`unhandled case: ${JSON.stringify(value)}`);
}

function area(shape: Shape): number {
  switch (shape.kind) {
    case "circle": return Math.PI * shape.radius ** 2;
    case "rectangle": return shape.width * shape.height;
    default: return assertNever(shape);                              // compile error if a case is missing
  }
}
console.log("areas:", area({ kind: "circle", radius: 1 }).toFixed(2), area({ kind: "rectangle", width: 2, height: 3 }));

function format(value: string | number | Date | null | undefined): string {
  if (value == null) return "(empty)";                              // narrows away null and undefined
  if (typeof value === "string") return value.toUpperCase();
  if (typeof value === "number") return value.toFixed(2);
  return value.toISOString();                                       // only Date is left
}
console.log([ "hi", 3.14159, new Date(0), null ].map(format));

interface ApiError { code: string; message: string }
function isApiError(value: unknown): value is ApiError {            // a type predicate
  return typeof value === "object" && value !== null && typeof (value as ApiError).code === "string" && typeof (value as ApiError).message === "string";
}
const bodies: unknown[] = [{ code: "E1", message: "nope" }, { id: 1 }, "text"];
console.log("predicate:", bodies.map((body) => (isApiError(body) ? body.code : "not an error")));

try {
  area({ kind: "triangle" } as unknown as Shape);
} catch (error) {
  console.log("at run time the guard still protects:", (error as Error).message);
}
```

```text {filename="Output"}
port 8080
error: invalid port: "http"
areas: 3.14 6
[ 'HI', '3.14', '1970-01-01T00:00:00.000Z', '(empty)' ]
predicate: [ 'E1', 'not an error', 'not an error' ]
at run time the guard still protects: unhandled case: {"kind":"triangle"}
```

What happens if you add a shape and forget the branch? The compiler tells you (`tsc` 5.9, `--strict`):

```ts {tsc=error norun=true}
type Shape =
  | { kind: "circle"; radius: number }
  | { kind: "rectangle"; width: number; height: number }
  | { kind: "triangle"; base: number; height: number };

function assertNever(value: never): never { throw new Error("unhandled"); }

function area(shape: Shape): number {
  switch (shape.kind) {
    case "circle": return Math.PI * shape.radius ** 2;
    case "rectangle": return shape.width * shape.height;
    default: return assertNever(shape);
  }
}
```

```text
error TS2345: Argument of type '{ kind: "triangle"; base: number; height: number; }' is not assignable to parameter of type 'never'.
```

Read the results:
- Inside `if (result.ok)`, the compiler knew `value` exists. In the `else`, it knew `error` exists. Accessing the wrong one would be a compile error.
- `assertNever` gives two protections: a **compile-time** error for a missing case, and a **run-time** error if bad data slips through.
- A type predicate (`value is ApiError`) is a promise that **you** keep. The compiler trusts it, so test the predicate well.

{{< part "ops" "Unions in services" >}}

- **Return a result type instead of throwing for expected failures.** `Result<T>` makes the caller handle the failure, and the compiler checks that they did. Keep exceptions for unexpected problems.
- **Always add an exhaustiveness check** to `switch` statements over a union. The day someone adds a new case, the compiler lists every place that needs an update.
- **Choose a clear discriminant name** (`kind`, `type`, `status`) and use it everywhere. For events and messages, include it in the serialised form, so that the receiver can narrow too.
- **Validate data from the outside before you trust a union.** A message from a queue says `kind: "circle"` only if the sender was right. Check it at run time, then let the types carry the result.
- **Write predicates carefully.** A predicate that returns `true` for the wrong shape produces type errors that appear in other places, or none at all.
- **Prefer `null` or `undefined` handling with `??` and `?.`.** `if (value == null)` checks both at once (one of the few good uses of `==`).
- **Avoid wide unions of primitives** such as `string | number | boolean` as function parameters. They push checks into every function. Convert at the boundary.
- **Do not widen to `any` to silence a union error.** The error shows a missing case. Handle it.

| Symptom | Likely cause | First action |
|---|---|---|
| `Property 'x' does not exist on type 'A \| B'` | Accessing a field that only one alternative has | Narrow first (`kind`, `in`, `typeof`) |
| `Argument ... is not assignable to parameter of type 'never'` | A new union member is not handled in a switch | Add a case |
| A type predicate lies | The check does not match the type | Fix the check, and add tests |
| Switch narrowing does not work | The discriminant is `string`, not a literal | Use literal types, or `as const` |

{{< part "impact" "What you can do now" >}}

- Model alternatives with unions and discriminated unions.
- Narrow with `typeof`, `in`, equality and type predicates.
- Make the compiler enforce that every case is handled.

{{< callout type="exercise" title="Exercise: An exhaustive event handler" >}}
Define a discriminated union `Event` with three variants: `{ type: "login"; user: string }`, `{ type: "purchase"; user: string; cents: number }` and `{ type: "logout"; user: string }`. Write `describe(event: Event): string` that uses a `switch` with an exhaustiveness check (`never`), returning for example `"ada logged in"`, `"ada bought for 12.50"` and `"ada logged out"`. Include a `tsc=error` block that shows the compiler complaining when a fourth variant is added without a case.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```ts {tsc=error norun=true}
type Event =
  | { type: "login"; user: string }
  | { type: "logout"; user: string }
  | { type: "refund"; user: string };

function describe(event: Event): string {
  switch (event.type) {
    case "login": return `${event.user} logged in`;
    case "logout": return `${event.user} logged out`;
    default: {
      const unhandled: never = event;
      return unhandled;
    }
  }
}
```

```ts {tsc=ok check=true}
import assert from "node:assert/strict";

type Event =
  | { type: "login"; user: string }
  | { type: "purchase"; user: string; cents: number }
  | { type: "logout"; user: string };

function describe(event: Event): string {
  switch (event.type) {
    case "login": return `${event.user} logged in`;
    case "purchase": return `${event.user} bought for ${(event.cents / 100).toFixed(2)}`;
    case "logout": return `${event.user} logged out`;
    default: {
      const unhandled: never = event;
      throw new Error(`unhandled event: ${JSON.stringify(unhandled)}`);
    }
  }
}

assert.equal(describe({ type: "login", user: "ada" }), "ada logged in");
assert.equal(describe({ type: "purchase", user: "ada", cents: 1250 }), "ada bought for 12.50");
assert.equal(describe({ type: "logout", user: "ada" }), "ada logged out");
assert.throws(() => describe({ type: "refund" } as unknown as Event), /unhandled event/);
console.log(describe({ type: "purchase", user: "bo", cents: 5 }));
```

</details>

{{< quiz id="ts3" q="What does assigning the leftover value to never in a switch default check?" options="That every union case has been handled|That the value is a number|That the switch is fast" answer="0" explain="If a variant is missing, the leftover type is not never, and the compiler reports an error at that line." >}}

**Further reading**

- [TypeScript Handbook: Narrowing](https://www.typescriptlang.org/docs/handbook/2/narrowing.html)
- [TypeScript Handbook: Everyday Types, Union Types](https://www.typescriptlang.org/docs/handbook/2/everyday-types.html#union-types)
- [TypeScript Handbook: Type Guards and assertion functions](https://www.typescriptlang.org/docs/handbook/2/narrowing.html#using-type-predicates)
