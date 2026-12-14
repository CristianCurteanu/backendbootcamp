---
title: "Hash Maps and Sets"
linkTitle: "Hash Maps and Sets"
description: "Learn how hashing gives near-instant lookup, how collisions are handled, which keys are allowed, and when dicts and sets are the right tool."
weight: 1
---

{{< part "concept" "Why hashing is useful" >}}

Finding an item in a list means checking items one by one: `O(n)`. A **hash map** (in Python, a `dict`) finds an item in **about the same time, however large it is** (`O(1)` on average).

How: a **hash function** turns a key into a number. The number picks a **bucket** (a slot) in an internal array. To find a key, the map calculates the hash, goes to the bucket and looks there.

Two keys can end in the same bucket. This is a **collision**. The map handles it, for example by keeping a short list in each bucket, or by probing the next slots.

A **set** is a hash map that stores only keys. It answers "is this item in the group?" and removes duplicates.

A hash function turns a key into a bucket index; collisions share a bucket.

```mermaid
flowchart LR
  K1["key: apple"] --> H["hash function"]
  K2["key: pear"] --> H
  H --> B0["bucket 0: apple"]
  H --> B1["bucket 1: empty"]
  H --> B2["bucket 2: pear, plum (collision)"]
```

{{< part "code" "A tiny hash map, then dict and set" >}}

```python {output=auto}
class TinyMap:
    def __init__(self, buckets: int = 8) -> None:
        self._buckets: list[list[tuple]] = [[] for _ in range(buckets)]

    def _bucket(self, key) -> list[tuple]:
        return self._buckets[hash(key) % len(self._buckets)]

    def put(self, key, value) -> None:
        bucket = self._bucket(key)
        for i, (existing, _) in enumerate(bucket):
            if existing == key:
                bucket[i] = (key, value)
                return
        bucket.append((key, value))

    def get(self, key, default=None):
        for existing, value in self._bucket(key):
            if existing == key:
                return value
        return default

users = TinyMap()
users.put("ana", 31)
users.put("bob", 25)
users.put("ana", 32)
print(users.get("ana"), users.get("bob"), users.get("eve", "missing"))

ages = {"ana": 31, "bob": 25}
ages["cora"] = 40
print(ages["ana"], "bob" in ages, ages.get("eve"))

visited = {3, 1, 3, 2, 1}
print(sorted(visited), 2 in visited)
print(sorted({1, 2, 3} & {2, 3, 4}), sorted({1, 2} | {2, 3}))
```

```text {filename="Output"}
32 25 missing
31 True None
[1, 2, 3] True
[2, 3] [1, 2, 3]
```

- `dict` stores key-value pairs. `in` on a dict or set is `O(1)` on average.
- Sets remove duplicates, and support `&` (both), `|` (either) and `-` (difference).
- Since Python 3.7, a `dict` keeps the **insertion order**.

{{< part "ops" "Rules and risks" >}}

- **Keys must be hashable:** their hash must not change while they are in the map. Numbers, strings and tuples of those work. Lists and dicts do not.
- **A bad hash function ruins speed.** If many keys land in one bucket, lookup becomes `O(n)`. Attackers can use this (**hash flooding**), so Python randomizes string hashes in each run.
- **Maps use more memory** than lists. Do not use a dict when a list would do.
- **Do not depend on the order of a set.** It has none.

```python {output=auto}
try:
    {[1, 2]: "value"}
except TypeError as error:
    print("TypeError:", error)

points = {(0, 0): "origin", (1, 2): "A"}
print(points[(1, 2)])

words = ["b", "a", "b", "c", "a"]
count: dict[str, int] = {}
for word in words:
    count[word] = count.get(word, 0) + 1
print(count)
```

```text {filename="Output"}
TypeError: unhashable type: 'list'
A
{'b': 2, 'a': 2, 'c': 1}
```

| Symptom | Likely cause | First action |
|---|---|---|
| `TypeError: unhashable type: 'list'` | A list used as a key | Convert to a tuple, or use another key |
| `KeyError: 'x'` | Key not present | Use `.get(key, default)` or `in` |
| Lookup in a custom class is slow | Poor `__hash__` | Hash the same fields that `__eq__` compares |

{{< part "impact" "What you can do now" >}}

- Explain buckets, hash functions and collisions.
- Replace slow list searches with `dict` or `set` lookups.
- Pick valid keys, and avoid the unhashable and missing-key errors.

{{< callout type="exercise" title="Exercise: Two numbers that add up to a target" >}}
Write `two_sum(numbers, target)`. Return the indexes `(i, j)` with `i < j` of two numbers whose sum is `target`, or `None`. It must go through the list **once**, using a dict, not two nested loops.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def two_sum(numbers: list[int], target: int):
    seen: dict[int, int] = {}                 # value -> index
    for j, number in enumerate(numbers):
        i = seen.get(target - number)
        if i is not None:
            return (i, j)
        seen[number] = j
    return None

assert two_sum([2, 7, 11, 15], 9) == (0, 1)
assert two_sum([3, 2, 4], 6) == (1, 2)
assert two_sum([1, 2, 3], 100) is None
```

</details>

{{< quiz id="hm1" q="What happens when two keys get the same bucket?" options="A collision, which the map handles|The map crashes|The first key is deleted" answer="1" explain="A collision is normal. The map keeps both keys by chaining or probing." >}}

**Further reading**

- [Python Library: Mapping Types, dict](https://docs.python.org/3/library/stdtypes.html#mapping-types-dict)
- [Python Language Reference: object.__hash__](https://docs.python.org/3/reference/datamodel.html#object.__hash__)
- [Python Library: Set Types](https://docs.python.org/3/library/stdtypes.html#set-types-set-frozenset)
