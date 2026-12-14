---
title: "Sets"
linkTitle: "Sets"
description: "Learn how sets store unique values, how union, intersection and difference answer real questions, and why membership tests on sets are fast."
weight: 4
---

{{< part "concept" "Why sets" >}}

A **set** is an unordered collection of **unique** values. Adding a value that is already inside does nothing. This gives you two things that are hard with lists:

- **Removing duplicates** in one step: `set(items)`.
- **Very fast membership tests.** `x in some_set` takes about the same time for 10 or 10 million items, because a set is a hash table. For a list, Python checks one item after another.

Sets also match the way we talk about groups. Given two sets, you can ask:
- **Union** `a | b`: everything that is in either.
- **Intersection** `a & b`: what is in both.
- **Difference** `a - b`: what is in `a` but not in `b`.
- **Symmetric difference** `a ^ b`: what is in exactly one of them.

Typical backend questions: which users have both roles, which permissions were removed, which ids are new, which tags are shared. Elements must be **hashable** (numbers, strings, tuples), and a set has **no order and no indexing**.

{{< part "code" "Create and compare" >}}

```python {output=auto}
numbers = {3, 1, 2, 3, 1}
print(sorted(numbers), len(numbers))

empty_set = set()                 # {} would make an empty dictionary
print(type({}).__name__, type(empty_set).__name__)

tags = ["python", "sql", "python", "docker", "sql"]
print(sorted(set(tags)))

admins = {"ann", "bob"}
editors = {"bob", "cy", "dee"}
print(sorted(admins | editors))
print(sorted(admins & editors))
print(sorted(admins - editors))
print(sorted(admins ^ editors))
print(admins <= {"ann", "bob", "cy"}, admins.isdisjoint({"zed"}))

seen = set()
seen.add("a")
seen.add("a")
seen.discard("missing")          # no error if absent; remove() would raise KeyError
print(sorted(seen))

lengths = {len(word) for word in ["a", "bb", "cc", "ddd"]}     # a set comprehension
print(sorted(lengths))
```

```text {filename="Output"}
[1, 2, 3] 3
dict set
['docker', 'python', 'sql']
['ann', 'bob', 'cy', 'dee']
['bob']
['ann']
['ann', 'cy', 'dee']
True True
['a']
[1, 2, 3]
```

Membership in a set does not depend on its size, which you can see by counting the work. Here a list needs to look at each item, and a set needs one step:

```python {output=auto}
ids_list = list(range(100_000))
ids_set = set(ids_list)

def steps_in_list(items, target):
    steps = 0
    for item in items:
        steps += 1
        if item == target:
            break
    return steps

print("list steps to find the last id:", steps_in_list(ids_list, 99_999))
print("set lookup:", 99_999 in ids_set, "(one hash lookup)")

old = {"read", "write", "delete"}
new = {"read", "write", "share"}
print("added:", sorted(new - old), "removed:", sorted(old - new))

frozen = frozenset({1, 2})        # an immutable set: it can be a dictionary key or a set member
print({frozen: "ok"}[frozenset({2, 1})])
```

```text {filename="Output"}
list steps to find the last id: 100000
set lookup: True (one hash lookup)
added: ['share'] removed: ['delete']
ok
```

{{< part "ops" "Using sets in real programs" >}}

- **Sets have no order.** Do not rely on the order of a set. For strings, the order can **change from one run to the next** because of hash randomisation. Use `sorted(...)` for output, logs and tests.
- **Use a set for repeated membership tests.** If you test many values against a big collection, convert that collection to a set **once**, before the loop. Converting inside the loop is slower than the list search.
- **Remove duplicates but keep order** with a `dict` (`list(dict.fromkeys(items))`) or the `dedupe` pattern from the lists lesson. A plain `set()` loses the order.
- **Hashable only.** A set cannot contain a list or a dictionary. Convert them to tuples or frozensets first.
- **Permissions and tags are sets.** Comparing "what a user has" with "what is required" is `required <= granted`. It is shorter and less error-prone than loops.
- **Memory.** A set uses more memory than a list of the same items. For a few items it does not matter. For very large sets of numbers, consider specialised structures such as bitmaps, or a database index.
- **`set()` is not `{}`.** The literal `{}` is an empty dictionary.

| Symptom | Likely cause | First action |
|---|---|---|
| Output order differs between runs | Printing a set of strings | Sort before printing |
| `TypeError: unhashable type: 'list'` | A list was added to a set | Use a tuple |
| `KeyError` from `remove` | The item is not in the set | Use `discard` |
| A permission check is slow | A list is searched for each request | Keep permissions in a set |

{{< part "impact" "What you can do now" >}}

- Create sets, remove duplicates and use the four set operations to answer real questions.
- Choose a set for fast membership tests, and know that sets have no order.
- Compare old and new states, such as permissions, with set difference.

{{< callout type="exercise" title="Exercise: Compare two permission sets" >}}
Write `diff_permissions(old, new)` that returns a tuple `(added, removed, kept)`, which are sets of permissions. Write `can_access(granted, required)` that returns `True` only if **all** required permissions are granted (use a subset test). An empty `required` set means that no permission is needed.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def diff_permissions(old: set[str], new: set[str]) -> tuple[set[str], set[str], set[str]]:
    return new - old, old - new, old & new

def can_access(granted: set[str], required: set[str]) -> bool:
    return required <= granted

added, removed, kept = diff_permissions({"read", "write"}, {"read", "share"})
assert added == {"share"} and removed == {"write"} and kept == {"read"}
assert diff_permissions(set(), set()) == (set(), set(), set())
assert can_access({"read", "write"}, {"read"}) is True
assert can_access({"read"}, {"read", "write"}) is False
assert can_access(set(), set()) is True
print(sorted(added), sorted(removed), sorted(kept))
```

</details>

{{< quiz id="set1" q="Which expression creates an empty set?" options="set()|{}|[]" answer="0" explain="The literal {} creates an empty dictionary. Use set() for an empty set." >}}

**Further reading**

- [Python Tutorial: Sets](https://docs.python.org/3/tutorial/datastructures.html#sets)
- [Python Library: set types](https://docs.python.org/3/library/stdtypes.html#set-types-set-frozenset)
- [Python Wiki: TimeComplexity](https://wiki.python.org/moin/TimeComplexity)
