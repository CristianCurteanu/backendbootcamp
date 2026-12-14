---
title: "Types and Interfaces"
linkTitle: "Types and Interfaces"
description: "Describe data with primitive types, arrays, object types, interfaces and aliases, and use readonly, optional fields, unknown and satisfies."
weight: 2
---

{{< part "concept" "Why describe the shape of data" >}}

A backend moves records: users, orders, configuration. If everyone knows the exact shape of a record, a whole class of mistakes disappears. TypeScript lets you **name** a shape and reuse it.

The main tools are:
- **Primitive types**: `string`, `number`, `boolean`, `bigint`, `null`, `undefined`.
- **Arrays and tuples**: `string[]` is any number of strings, `[number, string]` is exactly a number and a string.
- **Object types**: `{ id: number; name: string }`. Add `?` for an optional field and `readonly` for a field that cannot be reassigned.
- **`interface` and `type`**: two ways to give a shape a name. They overlap heavily. Use `interface` for object shapes that other code implements or extends, and `type` for unions and everything else.
- **Literal types** and **`as const`**: `"paid"` is a type with exactly one value, and `as const` freezes an object's type to its exact literals.
- **`unknown`**: the safe type for a value you know nothing about. Unlike `any`, you must check it before use.

TypeScript uses **structural typing**: a value fits a type if it has the needed fields. It does not matter which class or declaration created it.

{{< part "code" "Shapes, optional fields and unknown input" >}}

```ts {tsc=ok output=auto}
interface User {
  readonly id: number;
  name: string;
  email?: string;                      // optional: string | undefined
}

type Role = "admin" | "editor" | "viewer";
type Account = User & { role: Role };  // intersection: all fields of both

const ada: Account = { id: 1, name: "Ada", role: "admin" };
const contact = (user: User): string => user.email ?? "no email";
console.log(contact(ada), "|", ada.role);

const point: [number, number] = [3, 4];
const [x, y] = point;
console.log("tuple:", Math.hypot(x, y));

// Structural typing: any object with the right fields fits.
const imported = { id: 7, name: "Bo", extra: true };
console.log("structural:", contact(imported));

// 'as const' keeps the exact literals, so the types stay precise.
const STATUS = { paid: "paid", pending: "pending" } as const;
type Status = (typeof STATUS)[keyof typeof STATUS];
const status: Status = STATUS.paid;
console.log("literal type:", status);

// 'satisfies' checks a value against a type without widening it.
const routes = { home: "/", users: "/users" } satisfies Record<string, string>;
console.log("keys stay known:", routes.home, Object.keys(routes));

// 'unknown' forces a check before use.
function describe(value: unknown): string {
  if (typeof value === "string") return `text of length ${value.length}`;
  if (typeof value === "number") return `number ${value.toFixed(1)}`;
  if (Array.isArray(value)) return `array of ${value.length}`;
  if (typeof value === "object" && value !== null && "id" in value) return `object with id ${String(value.id)}`;
  return "something else";
}
console.log([ "hi", 2, [1, 2], { id: 5 }, null ].map(describe));

// An index signature describes a dictionary.
const counts: Record<string, number> = {};
for (const word of ["a", "b", "a"]) counts[word] = (counts[word] ?? 0) + 1;
console.log("record:", counts);
```

```text {filename="Output"}
no email | admin
tuple: 5
structural: no email
literal type: paid
keys stay known: / [ 'home', 'users' ]
[
  'text of length 2',
  'number 2.0',
  'array of 2',
  'object with id 5',
  'something else'
]
record: { a: 2, b: 1 }
```

The compiler also rejects misuse. These errors come from `tsc` 5.9 with `--strict`:

```ts {tsc=error norun=true}
interface User { readonly id: number; name: string; email?: string }
const user: User = { id: 1, name: "Ada" };
user.id = 2;
const email: string = user.email;
const wrong: User = { id: 1, name: "Ada", nickname: "A" };
function size(v: unknown) { return v.length; }
```

```text
error TS2540: Cannot assign to 'id' because it is a read-only property.
error TS2322: Type 'string | undefined' is not assignable to type 'string'.
error TS2353: Object literal may only specify known properties, and 'nickname' does not exist in type 'User'.
error TS18046: 'v' is of type 'unknown'.
```

Read the results:
- `imported` has an extra field and still fits `User`, because typing is structural. A **fresh object literal** with an extra field is rejected (the `nickname` error), which catches typos.
- `user.email` is `string | undefined`, so the compiler forced the missing case.
- `unknown` made you check the type with `typeof`, `Array.isArray` and `in` before you used the value.

{{< part "ops" "Modelling data in real projects" >}}

- **Model the domain, not the database row.** Keep separate types for what comes in (`CreateUserInput`), what is stored, and what you send out. A password hash should not be a property of the type that you serialise.
- **Prefer `unknown` to `any`** for parsed JSON and external data. Then validate and narrow it into a precise type.
- **Use `readonly` and `as const` for data that must not change.** They also help the compiler narrow values.
- **Use string literal unions instead of `enum`.** `"admin" | "editor"` needs no extra run-time code, and it works with Node.js type stripping (the last lesson of the module explains why).
- **Choose `interface` or `type` once per project** and be consistent. Use `type` for unions, tuples and mapped types.
- **Optional is not the same as nullable.** `email?: string` means the key may be missing. `email: string | null` means the key exists and may hold `null`. Pick the one that matches your data and your JSON.
- **Do not duplicate types by hand.** Derive them: `type Status = (typeof STATUS)[keyof typeof STATUS]` stays in sync with the object.
- **Export types from one place.** A `types.ts` (or the module that owns the data) avoids circular imports. Use `import type` for type-only imports.
- **Use `satisfies` for configuration objects.** You get type checking of the values and keep their precise literal types.

| Symptom | Likely cause | First action |
|---|---|---|
| `Property 'x' does not exist on type ...` | A misspelled field, or a wrong type | Fix the name, or widen the type |
| `Type 'string \| undefined' is not assignable to type 'string'` | An optional field used as required | Handle `undefined` with `??` or a check |
| `Object literal may only specify known properties` | An extra field in a fresh literal | Remove it, or add it to the type |
| Types and real data disagree | The data was never validated | Validate at the boundary |

{{< part "impact" "What you can do now" >}}

- Describe records with interfaces, type aliases, optional and readonly fields, and literal types.
- Use `unknown` plus narrowing for untrusted input, and `satisfies` and `as const` for precise configuration.
- Keep input, storage and output models apart.

{{< callout type="exercise" title="Exercise: Model an order" >}}
Define `OrderStatus` as the union `"pending" | "paid" | "shipped"`, an interface `OrderLine` (`sku: string`, `qty: number`, `unitCents: number`) and an interface `Order` (`readonly id: string`, `status: OrderStatus`, `lines: OrderLine[]`, `note?: string`). Write `orderTotalCents(order: Order): number`, and `summary(order: Order): string` that returns `"<id>: <total> cents (<status>)"` followed by ` - <note>` only if there is a note. Include a `tsc=error` block that shows that the type checker rejects the status `"cancelled"`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```ts {tsc=error norun=true}
type OrderStatus = "pending" | "paid" | "shipped";
const status: OrderStatus = "cancelled";
```

```ts {tsc=ok check=true}
import assert from "node:assert/strict";

type OrderStatus = "pending" | "paid" | "shipped";
interface OrderLine { sku: string; qty: number; unitCents: number }
interface Order { readonly id: string; status: OrderStatus; lines: OrderLine[]; note?: string }

function orderTotalCents(order: Order): number {
  return order.lines.reduce((sum, line) => sum + line.qty * line.unitCents, 0);
}

function summary(order: Order): string {
  const base = `${order.id}: ${orderTotalCents(order)} cents (${order.status})`;
  return order.note ? `${base} - ${order.note}` : base;
}

const order: Order = { id: "A1", status: "paid", lines: [{ sku: "pen", qty: 3, unitCents: 150 }, { sku: "ink", qty: 1, unitCents: 425 }] };
assert.equal(orderTotalCents(order), 875);
assert.equal(summary(order), "A1: 875 cents (paid)");
assert.equal(summary({ ...order, note: "gift" }), "A1: 875 cents (paid) - gift");
assert.equal(orderTotalCents({ ...order, lines: [] }), 0);
console.log(summary(order));
```

</details>

{{< quiz id="ts2" q="Why is unknown safer than any?" options="You must check an unknown value before using it|It disables the type checker|It only accepts numbers" answer="0" explain="unknown forces narrowing with checks such as typeof, while any switches the checker off for that value." >}}

**Further reading**

- [TypeScript Handbook: Everyday Types](https://www.typescriptlang.org/docs/handbook/2/everyday-types.html)
- [TypeScript Handbook: Object Types](https://www.typescriptlang.org/docs/handbook/2/objects.html)
- [TypeScript Handbook: Type Compatibility](https://www.typescriptlang.org/docs/handbook/type-compatibility.html)
