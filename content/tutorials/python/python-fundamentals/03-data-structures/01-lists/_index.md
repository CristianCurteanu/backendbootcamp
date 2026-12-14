---
title: "Lists"
linkTitle: "Lists"
description: "Learn how to create, read, slice and change Python lists, which list methods to use, and how to avoid the copy, aliasing and slow-lookup traps."
weight: 1
---

{{< part "concept" "Why lists" >}}

Most programs handle **collections**: the items in a cart, the rows of a file, the users in a group. The **list** is Python's general-purpose collection. It is **ordered** (items keep their position), **mutable** (you can change it), and it can hold values of any type, also mixed.

What you need to know:
- Create with `[1, 2, 3]`, `list(...)`, or a comprehension. Positions start at **0**, and negative indexes count from the end (`items[-1]` is the last).
- A **slice** `items[start:stop:step]` gives a new list. The stop is not included.
- Common methods: `append`, `extend`, `insert`, `pop`, `remove`, `sort`, `reverse`, `index`, `count`.
- `sorted(items)` returns a **new** sorted list. `items.sort()` sorts **in place** and returns `None`.

Under the hood a list is a dynamic array of references. Reading by index and adding at the end are fast. **Searching** (`x in items`) and **inserting or removing at the start** need to look at or move many items, so they get slower as the list grows.

{{< part "code" "Create, change and slice" >}}

```python {output=auto}
items = [10, 20, 30]
items.append(40)                 # add at the end
items.extend([50, 60])           # add several
items.insert(0, 5)               # add at a position (slow for big lists)
print(items)

print(items[0], items[-1], items[1:4], items[::2], items[::-1])
last = items.pop()               # remove and return the last item
items.remove(20)                 # remove the first item with that value
print(last, items, len(items))

words = ["pear", "fig", "apple", "kiwi"]
print(sorted(words), sorted(words, key=len), sorted(words, reverse=True))
words.sort()
print(words, words.index("kiwi"), words.count("fig"))

squares = [n * n for n in range(6)]
evens = [n for n in squares if n % 2 == 0]
print(squares, evens)

a, b, *rest = [1, 2, 3, 4]       # unpacking
print(a, b, rest)
```

```text {filename="Output"}
[5, 10, 20, 30, 40, 50, 60]
5 60 [10, 20, 30] [5, 20, 40, 60] [60, 50, 40, 30, 20, 10, 5]
60 [5, 10, 30, 40, 50] 5
['apple', 'fig', 'kiwi', 'pear'] ['fig', 'pear', 'kiwi', 'apple'] ['pear', 'kiwi', 'fig', 'apple']
['apple', 'fig', 'kiwi', 'pear'] 2 1
[0, 1, 4, 9, 16, 25] [0, 4, 16]
1 2 [3, 4]
```

Now the two classic traps, **sharing** and **repeating**:

```python {output=auto}
original = [1, 2, 3]
alias = original                 # not a copy
copy = original.copy()           # a shallow copy
alias.append(4)
print(original, copy)

grid_wrong = [[0] * 3] * 2       # two references to the same row
grid_wrong[0][0] = 9
print(grid_wrong)

grid_right = [[0] * 3 for _ in range(2)]
grid_right[0][0] = 9
print(grid_right)

nested = [[1, 2], [3, 4]]
shallow = nested.copy()
shallow[0].append(99)            # the inner list is shared
print(nested)

numbers = [2, 4, 6, 8, 1]
for n in numbers[:]:             # loop over a copy while changing the original
    if n % 2 == 0:
        numbers.remove(n)
print(numbers)
```

```text {filename="Output"}
[1, 2, 3, 4] [1, 2, 3]
[[9, 0, 0], [9, 0, 0]]
[[9, 0, 0], [0, 0, 0]]
[[1, 2, 99], [3, 4]]
[1]
```

- `[[0] * 3] * 2` repeats the **same** inner list, so changing one row changes both. Use a comprehension to build independent rows.
- `.copy()` and `list(x)` are **shallow**: the inner lists are still shared. Use `copy.deepcopy` for a fully independent copy.

{{< part "ops" "Lists in real programs" >}}

- **Lookups in big lists are slow.** `if user_id in ids` checks items one by one. For many checks, turn the list into a `set` or use a `dict`.
- **Do not add or remove at the front of a large list** (`insert(0, x)`, `pop(0)`): every item moves. For a queue, use `collections.deque`.
- **Memory.** A list holds references to all its items. A million-item list is fine, but a list of ten million objects can use gigabytes. Process data in streams where you can.
- **`sort()` returns `None`.** The common bug is `items = items.sort()`, which sets `items` to `None`.
- **Sorting is stable**: equal items keep their order, so you can sort by several keys by sorting in steps, or use a tuple as the key: `sorted(users, key=lambda u: (u.country, u.name))`.
- **Do not change a list while looping over it.** Loop over a copy, or build a new list.
- **Shared lists in functions.** A function that receives a list and changes it, changes the caller's list too. Document it, or work on a copy.
- **Mixed types** make code harder to reason about. A list that contains one kind of thing is easier to check, and type hints (`list[int]`) help tools to find mistakes.

| Symptom | Likely cause | First action |
|---|---|---|
| `items` is `None` after sorting | `items = items.sort()` | Call `items.sort()` alone, or use `sorted()` |
| Rows of a grid change together | `[[0] * n] * m` | Use a comprehension |
| `in` is slow on large data | Linear search | Use a `set` or `dict` |
| `IndexError: list index out of range` | Index beyond the length | Check `len(items)`, or loop over the items |

{{< part "impact" "What you can do now" >}}

- Create, index, slice, change and sort lists, and use comprehensions.
- Explain aliasing, shallow copies and the repeated-list trap, and avoid them.
- Know which list operations are slow, and when to choose a set, dict or deque.

{{< callout type="exercise" title="Exercise: Top scores and unique items" >}}
Write `top_n(scores, n)` that returns the `n` highest scores, highest first, **without changing** the input list. Write `dedupe(items)` that removes duplicates but keeps the first occurrence and the original order (use a `set` for the lookup, so it stays fast).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def top_n(scores: list[int], n: int) -> list[int]:
    return sorted(scores, reverse=True)[:n]

def dedupe(items: list) -> list:
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result

scores = [70, 95, 82, 95, 60]
assert top_n(scores, 3) == [95, 95, 82]
assert scores == [70, 95, 82, 95, 60]
assert top_n(scores, 10) == [95, 95, 82, 70, 60]
assert dedupe([3, 1, 3, 2, 1, 4]) == [3, 1, 2, 4]
assert dedupe([]) == []
print(top_n(scores, 2), dedupe(["b", "a", "b"]))
```

</details>

{{< quiz id="list1" q="What does items = items.sort() do?" options="Sets items to None, because sort changes the list in place and returns None|Returns a sorted copy|Sorts twice" answer="0" explain="The sort method returns None. Use sorted(items) when you want a new list." >}}

**Further reading**

- [Python Tutorial: More on lists](https://docs.python.org/3/tutorial/datastructures.html#more-on-lists)
- [Python Library: Common sequence operations](https://docs.python.org/3/library/stdtypes.html#common-sequence-operations)
- [Python Wiki: TimeComplexity](https://wiki.python.org/moin/TimeComplexity)
