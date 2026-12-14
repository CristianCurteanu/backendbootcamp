---
title: "Searching and Sorting"
linkTitle: "Searching and Sorting"
description: "Learn linear and binary search, why sorted data is powerful, how insertion sort and merge sort differ in cost, and what Python's sort does."
weight: 1
---

{{< part "concept" "Why searching and sorting are the basic tools" >}}

Two questions appear everywhere: *Where is this item?* and *Put these items in order.*

**Searching** in unsorted data means checking items one by one (**linear search**, `O(n)`). In **sorted** data you can use **binary search**: look at the middle item, and throw away half of the data each step (`O(log n)`).

**Sorting** pays a one-time cost to make later searches fast. Simple sorts (`insertion sort`) cost `O(n²)`. Good sorts (`merge sort`, and Python's **Timsort**) cost `O(n log n)`.

Never write your own sort for real work. Use `sorted()`. Learn how sorts work to understand their cost and behavior.

Binary search discards half of the remaining items at each step.

```mermaid
flowchart TD
  A["Sorted list, 16 items"] --> B["Check the middle: 8 items remain"]
  B --> C["Check the middle: 4 items remain"]
  C --> D["Check the middle: 2 items remain"]
  D --> E["Found, or absent, after about 4 steps"]
```

{{< part "code" "Binary search, insertion sort and merge sort" >}}

```python {output=auto}
import bisect

def binary_search(items: list[int], target: int) -> int:
    low, high = 0, len(items) - 1
    while low <= high:
        mid = (low + high) // 2
        if items[mid] == target:
            return mid
        if items[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return -1

data = [2, 5, 8, 12, 16, 23, 38, 56]
print(binary_search(data, 23), binary_search(data, 7))
print(bisect.bisect_left(data, 23))            # the standard library does it too

def insertion_sort(items: list[int]) -> tuple[list[int], int]:
    items, comparisons = list(items), 0
    for i in range(1, len(items)):
        j = i
        while j > 0:
            comparisons += 1
            if items[j - 1] <= items[j]:
                break
            items[j - 1], items[j] = items[j], items[j - 1]
            j -= 1
    return items, comparisons

def merge_sort(items: list[int]) -> list[int]:
    if len(items) <= 1:
        return list(items)
    middle = len(items) // 2
    left, right = merge_sort(items[:middle]), merge_sort(items[middle:])
    merged: list[int] = []
    while left and right:
        merged.append(left.pop(0) if left[0] <= right[0] else right.pop(0))
    return merged + left + right

print(insertion_sort([5, 2, 9, 1])[0], merge_sort([5, 2, 9, 1, 7]))
n = 100
print("sorted input:", insertion_sort(list(range(n)))[1], "comparisons")
print("reversed input:", insertion_sort(list(range(n, 0, -1)))[1], "comparisons")
```

```text {filename="Output"}
5 -1
5
[1, 2, 5, 9] [1, 2, 5, 7, 9]
sorted input: 99 comparisons
reversed input: 4950 comparisons
```

- Insertion sort needs about `n` comparisons if the data is already sorted, and `n²/2` if it is in reverse order.
- Merge sort **splits**, sorts the halves and **merges**. It always does about `n log n` work.

{{< part "ops" "What to remember when you sort and search" >}}

- **`sorted(items)` returns a new list. `items.sort()` sorts in place and returns `None`.** Forgetting this gives `None` bugs.
- **Python's sort is stable:** items that compare equal keep their original order. You can sort by one field, then by another.
- **Use `key=`** to sort records: `sorted(users, key=lambda u: (u["age"], u["name"]))`.
- **Binary search needs sorted data.** On unsorted data it returns wrong answers without any error.
- **Sort once, search many times.** If you search often, keep a sorted list and use `bisect`, or use a `dict` or `set`.

```python {output=auto}
def binary_search(items: list[int], target: int) -> int:
    low, high = 0, len(items) - 1
    while low <= high:
        mid = (low + high) // 2
        if items[mid] == target:
            return mid
        low, high = (mid + 1, high) if items[mid] < target else (low, mid - 1)
    return -1

users = [
    {"name": "Cora", "age": 31},
    {"name": "Ana", "age": 25},
    {"name": "Bob", "age": 31},
]
print([u["name"] for u in sorted(users, key=lambda u: (u["age"], u["name"]))])
print(sorted(users, key=lambda u: u["age"])[1]["name"])     # stable: Cora stays before Bob

numbers = [3, 1, 2]
result = numbers.sort()
print(result, numbers)

wrong = [9, 1, 5, 3]                       # NOT sorted
print(binary_search(wrong, 3))             # -1: silently wrong
```

```text {filename="Output"}
['Ana', 'Bob', 'Cora']
Cora
None [1, 2, 3]
-1
```

| Symptom | Likely cause | First action |
|---|---|---|
| A variable is `None` after sorting | Used the result of `list.sort()` | Use `sorted(...)`, or `list.sort()` without assigning |
| Binary search misses items that exist | Data is not sorted | Sort first, or use a set or dict |
| Sorting records gives the wrong order | Wrong `key` | Print the key values for a few items |

{{< part "impact" "What you can do now" >}}

- Choose linear search, binary search, or a hash lookup, and explain the cost of each.
- Predict the cost of insertion sort and merge sort on different input.
- Sort records with `key=`, and avoid the `None` and unsorted-data traps.

{{< callout type="exercise" title="Exercise: Implement binary search and prove its cost" >}}
Write `binary_search(items, target)` that returns `(index, steps)`, with `index = -1` when missing. Show that for a sorted list of 1,000,000 numbers it never needs more than 21 steps.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def binary_search(items: list[int], target: int) -> tuple[int, int]:
    low, high, steps = 0, len(items) - 1, 0
    while low <= high:
        steps += 1
        mid = (low + high) // 2
        if items[mid] == target:
            return mid, steps
        if items[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return -1, steps

data = list(range(1_000_000))
for target in (0, 999_999, 500_000, 123_456, -5, 2_000_000):
    index, steps = binary_search(data, target)
    assert steps <= 21
    assert index == (target if 0 <= target < 1_000_000 else -1)
assert binary_search([], 1) == (-1, 0)
```

</details>

{{< quiz id="ss1" q="What does list.sort() return?" options="The sorted list|None|A copy" answer="2" explain="It sorts in place and returns None. Use sorted() to get a new list." >}}

**Further reading**

- [Python Tutorial: Sorting HOWTO](https://docs.python.org/3/howto/sorting.html)
- [Python Library: bisect](https://docs.python.org/3/library/bisect.html)
- [Python Library: list.sort and sorted](https://docs.python.org/3/library/stdtypes.html#list.sort)
