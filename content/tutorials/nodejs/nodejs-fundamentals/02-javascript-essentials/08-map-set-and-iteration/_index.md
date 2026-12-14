---
title: "Map, Set and Iteration"
linkTitle: "Map, Set and Iteration"
description: "Choose Map and Set over plain objects and arrays when keys or uniqueness matter, and use iterators and generators to process data one item at a time."
weight: 8
---

{{< part "concept" "Why more than objects and arrays" >}}

Objects work as dictionaries, but they have limits: keys are always **strings or symbols**, the object has inherited keys such as `toString`, and you cannot ask how many entries it has without counting. Arrays work as lists, but checking if an item is already there (`includes`) scans the whole array.

Two built-in collections fix this:
- **`Map`** is a dictionary with **any value as a key** (numbers, objects), a `size`, reliable **insertion order**, and fast `get`, `set`, `has` and `delete`.
- **`Set`** is a collection of **unique values** with fast `has`, `add` and `delete`.

Both are **iterable**: you can loop over them with `for...of`, spread them, and pass them to `Array.from`. An **iterator** is an object that gives out values one at a time, and a **generator** (`function*`) is the simplest way to write one. A generator produces values **lazily**: the code runs only when the next value is asked for. This lets you describe a sequence of a million items, or an endless one, without holding it in memory.

{{< part "code" "Dictionaries, unique values and lazy sequences" >}}

```js {output=auto}
const hits = new Map();
for (const path of ["/a", "/b", "/a", "/a"]) hits.set(path, (hits.get(path) ?? 0) + 1);
console.log("Map:", hits, "| size:", hits.size, "| has /b:", hits.has("/b"));
console.log("sorted entries:", [...hits].sort((a, b) => b[1] - a[1]));

const user = { id: 1 };
const sessions = new Map([[user, "session-1"]]);
console.log("objects as keys:", sessions.get(user), "| a copy is a different key:", sessions.get({ id: 1 }));

const objectKeys = { 1: "number", "1": "string wins" };
console.log("object keys are text:", Object.keys(objectKeys), "| Map keeps types:", new Map([[1, "a"], ["1", "b"]]).size);

const unique = new Set([3, 1, 3, 2, 1]);
console.log("Set:", unique, [...unique], "| size:", unique.size);
const a = new Set([1, 2, 3]);
const b = new Set([2, 3, 4]);
console.log("set algebra:", [...a.intersection(b)], [...a.union(b)], [...a.difference(b)], a.isSubsetOf(new Set([1, 2, 3, 4])));

function* range(start, end, step = 1) {
  for (let n = start; n < end; n += step) yield n;
}
console.log("generator:", [...range(0, 10, 3)]);

function* naturals() {
  let n = 1;
  while (true) yield n++;                        // endless, but lazy
}
function* take(iterable, count) {
  if (count <= 0) return;
  for (const value of iterable) {
    yield value;
    if (--count <= 0) return;
  }
}
console.log("first five of an endless sequence:", [...take(naturals(), 5)]);

const lazy = (function* () { console.log("  (generator body starts)"); yield 1; })();
console.log("creating a generator runs nothing yet");
console.log("first value:", lazy.next().value);

const iterator = [10, 20][Symbol.iterator]();
console.log("manual iteration:", iterator.next(), iterator.next(), iterator.next());

console.log("iterator helpers:", naturals().filter((n) => n % 2 === 0).map((n) => n * n).take(3).toArray());
```

```text {filename="Output"}
Map: Map(2) { '/a' => 3, '/b' => 1 } | size: 2 | has /b: true
sorted entries: [ [ '/a', 3 ], [ '/b', 1 ] ]
objects as keys: session-1 | a copy is a different key: undefined
object keys are text: [ '1' ] | Map keeps types: 2
Set: Set(3) { 3, 1, 2 } [ 3, 1, 2 ] | size: 3
set algebra: [ 2, 3 ] [ 1, 2, 3, 4 ] [ 1 ] true
generator: [ 0, 3, 6, 9 ]
first five of an endless sequence: [ 1, 2, 3, 4, 5 ]
creating a generator runs nothing yet
  (generator body starts)
first value: 1
manual iteration: { value: 10, done: false } { value: 20, done: false } { value: undefined, done: true }
iterator helpers: [ 4, 16, 36 ]
```

Read the results:
- The `Map` counted visits with `get`/`set`, and an object worked as a key because `Map` compares keys by reference.
- The object turned the number key `1` into the text `"1"`, and one entry overwrote the other. The `Map` kept both.
- `Set` removed duplicates and kept the first-seen order. The set methods (`union`, `intersection`, `difference`) exist in Node.js 22.
- The generator body does not run when you create it. It runs step by step on `next()`.

{{< part "ops" "Choosing a collection" >}}

- **Use a `Map` for dictionaries with changing or untrusted keys,** such as session IDs, user IDs or request paths. It avoids the prototype pollution and inherited-key problems of plain objects.
- **Use a plain object for fixed records** with known field names, and for data that you send as JSON. `JSON.stringify` does not serialise a `Map` or a `Set` (it gives `{}`), so convert with `Object.fromEntries` and `[...set]`.
- **Use a `Set` to deduplicate and to test membership.** `set.has(x)` is far faster than `array.includes(x)` on large data.
- **Caches need limits.** A `Map` used as a cache grows without bound. Add a maximum size (delete the oldest key: `map.keys().next().value`) or an expiry, or you create a memory leak.
- **Keys of `WeakMap` and `WeakSet` are held weakly.** Use them to attach data to objects without keeping those objects alive.
- **Do not change a collection while looping over it,** except to delete the current item from a `Map` or `Set`. Build a new collection when you can.
- **Generators save memory.** Reading a large file line by line, paging through an API, or producing rows can be a generator, and the consumer decides how many items to take.
- **Always close what a generator opens.** If a loop exits early with `break`, JavaScript calls the generator's `return()`, so a `try`/`finally` inside the generator runs and cleans up.
- **Async generators (`async function*`) with `for await`** do the same for data that arrives over time. You will use them with streams.

| Symptom | Likely cause | First action |
|---|---|---|
| `JSON.stringify(map)` gives `{}` | Maps and Sets do not serialise | Convert to an object or array first |
| Memory grows in a long-running service | A `Map` or `Set` used as an unbounded cache | Add a size limit or expiry |
| Duplicate users in a list | An array of objects, compared by reference | Key a `Map` by user ID |
| `Cannot read properties of undefined` after `map.get(key)` | The key is missing | Check with `has`, or use `??` |

{{< part "impact" "What you can do now" >}}

- Choose between an object, an array, a `Map` and a `Set` for a given task.
- Write generators and use iteration to process data lazily.
- Avoid unbounded caches and serialisation surprises.

{{< callout type="exercise" title="Exercise: An LRU cache" >}}
Write a class `LruCache` with a constructor `(limit)`, methods `get(key)` and `set(key, value)`, and a getter `size`. When the cache holds more than `limit` entries, it removes the **least recently used** entry. Reading with `get` counts as a use. `get` returns `undefined` for a missing key. Use a `Map`, whose insertion order helps you.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

class LruCache {
  #limit;
  #entries = new Map();

  constructor(limit) {
    if (!Number.isInteger(limit) || limit < 1) throw new RangeError("limit must be a positive integer");
    this.#limit = limit;
  }

  get size() {
    return this.#entries.size;
  }

  get(key) {
    if (!this.#entries.has(key)) return undefined;
    const value = this.#entries.get(key);
    this.#entries.delete(key);
    this.#entries.set(key, value);              // move to the most recent position
    return value;
  }

  set(key, value) {
    this.#entries.delete(key);
    this.#entries.set(key, value);
    if (this.#entries.size > this.#limit) {
      const oldest = this.#entries.keys().next().value;
      this.#entries.delete(oldest);
    }
  }
}

const cache = new LruCache(2);
cache.set("a", 1);
cache.set("b", 2);
assert.equal(cache.get("a"), 1);                // a is now the most recent
cache.set("c", 3);                              // evicts b
assert.equal(cache.get("b"), undefined);
assert.equal(cache.get("a"), 1);
assert.equal(cache.get("c"), 3);
assert.equal(cache.size, 2);
assert.throws(() => new LruCache(0), RangeError);
console.log(cache.size);
```

</details>

{{< quiz id="map1" q="Why is Map better than a plain object for user-supplied keys?" options="It has no inherited keys and accepts any value as a key|It is always faster to create|It serialises to JSON automatically" answer="0" explain="A Map avoids prototype pollution and inherited keys, and its keys can be any value. It does not serialise to JSON on its own." >}}

**Further reading**

- [MDN: Keyed collections](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Keyed_collections)
- [MDN: Iterators and generators](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Iterators_and_generators)
- [MDN: Set](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Set)
