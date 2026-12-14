---
title: "Objects and Arrays"
linkTitle: "Objects and Arrays"
description: "Model data with objects and arrays, copy and update them without surprises, and use map, filter, reduce and JSON to transform data the way backend code does."
weight: 4
---

{{< part "concept" "Why objects and arrays are the main tools" >}}

Almost every backend task moves **structured data**: a request body, a database row, a list of orders. JavaScript has two structures for it. An **object** maps names to values (`{ id: 1, name: "Ada" }`). An **array** is an ordered list (`[1, 2, 3]`). JSON, the format of web APIs, is exactly these two structures written as text.

Objects and arrays are **references**. Two variables can point at the same object, and a change through one is visible through the other. This is the root of many bugs, so you must know when you are **copying** and when you are **sharing**.

Arrays have methods that describe what you want, instead of how to loop:
- `map` transforms each item, `filter` keeps some items, `reduce` combines items into one value.
- `find`, `some`, `every` and `includes` answer questions about the items.
- `toSorted`, `toReversed` and `with` (Node.js 20 and later) return changed **copies**, while `sort` and `reverse` change the array in place.

{{< part "code" "Transform data without mutating it" >}}

```js {output=auto}
const orders = [
  { id: 1, customer: "ada", total: 30, status: "paid" },
  { id: 2, customer: "bo", total: 12.5, status: "pending" },
  { id: 3, customer: "ada", total: 20, status: "paid" },
  { id: 4, customer: "cy", total: 7.25, status: "paid" },
];

const paid = orders.filter((order) => order.status === "paid");
const totals = paid.map((order) => order.total);
const revenue = totals.reduce((sum, value) => sum + value, 0);
console.log("paid:", paid.length, "| revenue:", revenue, "| first big order:", orders.find((o) => o.total > 25)?.id);

const perCustomer = Object.groupBy(paid, (order) => order.customer);
console.log("grouped:", Object.entries(perCustomer).map(([name, list]) => `${name}=${list.length}`).join(" "));

const sorted = orders.toSorted((a, b) => b.total - a.total);
console.log("sorted copy:", sorted.map((o) => o.id), "| original untouched:", orders.map((o) => o.id));

const alias = orders[0];
const shallow = { ...orders[0] };
const deep = structuredClone(orders[0]);
alias.status = "refunded";
console.log("alias sees the change:", orders[0].status, "| shallow copy keeps its value:", shallow.status, "| deep copy:", deep.status);

const nested = { id: 9, tags: ["a"] };
const copy = { ...nested };
copy.tags.push("b");
console.log("a shallow copy shares nested data:", nested.tags, "| structuredClone does not:", structuredClone(nested).tags !== nested.tags);

const updated = { ...orders[1], status: "paid", note: undefined };
console.log("update by spread:", updated.status, Object.keys(updated).join(","));
console.log("JSON drops undefined:", JSON.stringify(updated));

const text = JSON.stringify({ id: 1, when: new Date(Date.UTC(2025, 2, 14)), big: 5, skip: () => 1 });
console.log("JSON round trip:", text, "| date is text again:", typeof JSON.parse(text).when);

const lookup = Object.create(null);
console.log("keys, values, entries:", Object.keys({ a: 1, b: 2 }), Object.values({ a: 1, b: 2 }), Object.entries({ a: 1 }), "| in vs hasOwn:", "toString" in {}, Object.hasOwn({}, "toString"), Object.keys(lookup).length);
```

```text {filename="Output"}
paid: 3 | revenue: 57.25 | first big order: 1
grouped: ada=2 cy=1
sorted copy: [ 1, 3, 2, 4 ] | original untouched: [ 1, 2, 3, 4 ]
alias sees the change: refunded | shallow copy keeps its value: paid | deep copy: paid
a shallow copy shares nested data: [ 'a', 'b' ] | structuredClone does not: true
update by spread: paid id,customer,total,status,note
JSON drops undefined: {"id":2,"customer":"bo","total":12.5,"status":"paid"}
JSON round trip: {"id":1,"when":"2025-03-14T00:00:00.000Z","big":5} | date is text again: string
keys, values, entries: [ 'a', 'b' ] [ 1, 2 ] [ [ 'a', 1 ] ] | in vs hasOwn: true false 0
```

Read the results:
- `alias` and `orders[0]` are the same object, so the status changed for both. The spread copy (`{ ...x }`) is **shallow**: top-level values are copied, but nested objects are still shared. `structuredClone` makes a **deep** copy.
- `toSorted` returned a new array. `sort` would have changed `orders`.
- JSON dropped `undefined` and the function, and turned the date into text.

{{< part "ops" "Data-handling habits" >}}

- **Prefer copies to mutation for data that others hold.** Use spread, `toSorted`, `with` and `structuredClone`. When you must mutate, do it on data you created.
- **`structuredClone` cannot copy functions, class instances' methods or DOM nodes,** and it throws for them. For plain data it is the right tool.
- **JSON is lossy.** Dates become strings, `undefined` and functions vanish, `NaN` becomes `null`, `bigint` throws, and cyclic structures throw. Define the wire format deliberately.
- **Do not trust parsed JSON.** `JSON.parse` returns anything. Validate the shape (with a schema library or your own checks) before use. It throws on bad text, so wrap it in `try`/`catch`.
- **Be careful with user-controlled keys.** `obj[userKey] = value` with `__proto__` can change the prototype of all objects. Use a `Map`, or `Object.create(null)`, for dictionaries of untrusted keys, and check with `Object.hasOwn`.
- **Large arrays and chained methods cost memory.** `a.filter(...).map(...)` creates intermediate arrays. For very large data, process in a loop or with streams and iterators.
- **Sort comparators must return numbers.** `[10, 9, 1].sort()` sorts as text and gives `[1, 10, 9]`. Always pass a comparator for numbers.
- **Freeze constants.** `Object.freeze` stops accidental changes to shared configuration (shallowly).

| Symptom | Likely cause | First action |
|---|---|---|
| A change in one place shows up in another | Shared reference | Copy at the point where you take the data |
| `[10, 9, 1].sort()` is wrong | Default sort compares text | Pass `(a, b) => a - b` |
| `Unexpected token` from `JSON.parse` | Not valid JSON | Check the source, catch the error |
| `TypeError: Do not know how to serialize a BigInt` | `bigint` in `JSON.stringify` | Convert to string first |

{{< part "impact" "What you can do now" >}}

- Choose between objects, arrays and later `Map` and `Set`, and know which operations copy.
- Transform lists with `map`, `filter`, `reduce` and `Object.groupBy` without mutating the input.
- Explain what JSON keeps and loses, and why parsed data must be validated.

{{< callout type="exercise" title="Exercise: Summarise orders" >}}
Write `summarise(orders)` for orders shaped like `{ customer, total, status }`. Return an object with `count` (all orders), `paidTotal` (sum of the totals of orders with status `"paid"`, rounded to 2 decimals), and `topCustomer` (the customer with the highest paid total, or `null` if there is no paid order). Do not change the input array or its objects.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function summarise(orders) {
  const paid = orders.filter((order) => order.status === "paid");
  const perCustomer = new Map();
  for (const order of paid) {
    perCustomer.set(order.customer, (perCustomer.get(order.customer) ?? 0) + order.total);
  }
  let topCustomer = null;
  let best = -Infinity;
  for (const [customer, total] of perCustomer) {
    if (total > best) { best = total; topCustomer = customer; }
  }
  const paidTotal = Math.round(paid.reduce((sum, order) => sum + order.total, 0) * 100) / 100;
  return { count: orders.length, paidTotal, topCustomer };
}

const orders = Object.freeze([
  Object.freeze({ customer: "ada", total: 30, status: "paid" }),
  Object.freeze({ customer: "bo", total: 12.5, status: "pending" }),
  Object.freeze({ customer: "ada", total: 20.1, status: "paid" }),
  Object.freeze({ customer: "cy", total: 7.25, status: "paid" }),
]);
assert.deepEqual(summarise(orders), { count: 4, paidTotal: 57.35, topCustomer: "ada" });
assert.deepEqual(summarise([]), { count: 0, paidTotal: 0, topCustomer: null });
console.log(summarise(orders));
```

</details>

{{< quiz id="arr1" q="Which method returns a sorted copy and leaves the original array unchanged?" options="toSorted|sort|reverse" answer="0" explain="toSorted creates a new array. sort and reverse change the array in place." >}}

**Further reading**

- [MDN: Working with objects](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Working_with_objects)
- [MDN: Array](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Array)
- [MDN: structuredClone](https://developer.mozilla.org/en-US/docs/Web/API/Window/structuredClone)
