---
title: "Big-O Time Complexity"
linkTitle: "Big-O Time Complexity"
description: "Learn to describe how the running time of code grows with input size, recognize the common growth classes, and measure them by counting operations."
weight: 1
---

{{< part "concept" "Why measure growth, not seconds" >}}

"This code takes 2 seconds" depends on your computer, and on the data you tried. A better question: **what happens to the work when the input gets 10 times larger?**

**Big-O notation** answers this. It describes how the number of steps grows with the input size `n`. It ignores constants and small parts, so `3n + 20` steps is just `O(n)`.

The common classes, from slow growth to fast growth:

| Class | Name | Example |
|---|---|---|
| `O(1)` | constant | read `list[i]`, look up a dict key |
| `O(log n)` | logarithmic | binary search |
| `O(n)` | linear | one loop over the data |
| `O(n log n)` | linearithmic | good sorting |
| `O(n²)` | quadratic | a loop inside a loop |
| `O(2ⁿ)` | exponential | trying every subset |

Big-O describes the **trend for large inputs**. It does not tell you which code is faster for 10 items.

How the number of steps grows as the input size n grows.

```mermaid
flowchart LR
  A["O(1) constant"] --> B["O(log n) halving"] --> C["O(n) one pass"] --> D["O(n log n) good sorts"] --> E["O(n²) nested loops"] --> F["O(2ⁿ) all subsets"]
```

{{< part "code" "Count the steps" >}}

Instead of a stopwatch, count the comparisons. The numbers are exact, and they are the same on every computer.

```python {output=auto}
def linear_search(items: list[int], target: int) -> int:
    steps = 0
    for item in items:
        steps += 1
        if item == target:
            break
    return steps

def binary_search_steps(items: list[int], target: int) -> int:
    low, high, steps = 0, len(items) - 1, 0
    while low <= high:
        steps += 1
        mid = (low + high) // 2
        if items[mid] == target:
            break
        if items[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return steps

def count_pairs(n: int) -> int:
    steps = 0
    for i in range(n):
        for j in range(n):
            steps += 1
    return steps

for n in (1_000, 1_000_000):
    data = list(range(n))
    print(f"n={n:>9,}  linear: {linear_search(data, n - 1):>9,}  binary: {binary_search_steps(data, n - 1):>3}")

print([count_pairs(n) for n in (10, 20, 40)])     # n doubles, steps x4
```

```text {filename="Output"}
n=    1,000  linear:     1,000  binary:  10
n=1,000,000  linear: 1,000,000  binary:  20
[100, 400, 1600]
```

- A thousand times more data makes linear search a thousand times slower, but binary search only about **2 times** slower (10 to 20 steps).
- The nested loops do `n × n` steps. Doubling `n` makes the work **4 times** larger.

{{< part "ops" "How Big-O meets real programs" >}}

- **Worst, average and best case:** `linear_search` finds the item in 1 step at best and `n` steps at worst. Quote the case you care about. Backend code usually plans for the worst case.
- **Constants matter for small `n`.** An `O(n²)` method with a tiny constant can beat an `O(n log n)` method for 20 items.
- **Hidden costs:** `x in some_list` is `O(n)`. `x in some_set` is `O(1)`. A loop that uses `in list` inside is secretly `O(n²)`.
- **Measure after you reason.** Use `timeit` to confirm, and a profiler to find the slow part.

```python {output=auto}
def has_duplicate_list(items: list[int]) -> bool:
    seen: list[int] = []
    for item in items:
        if item in seen:                 # O(n) inside an O(n) loop
            return True
        seen.append(item)
    return False

def has_duplicate_set(items: list[int]) -> bool:
    seen: set[int] = set()
    for item in items:
        if item in seen:                 # O(1)
            return True
        seen.add(item)
    return False

data = list(range(2000))
print(has_duplicate_list(data), has_duplicate_set(data))
```

```text {filename="Output"}
False False
```

Both functions give the same answer. With millions of items, the first one becomes unusable.

| Symptom | Likely cause | First action |
|---|---|---|
| Code is fast on test data, slow in production | Quadratic behavior hidden behind `in list` or nested loops | Count operations at 10x data |
| Time doubles every time `n` grows by one | Exponential algorithm | Find a smarter approach, or cache results |

{{< part "impact" "What you can do now" >}}

- Name the growth class of a loop, a nested loop and a halving algorithm.
- Predict what happens to the work when the input grows 10 times.
- Spot hidden `O(n)` operations inside loops.

{{< callout type="exercise" title="Exercise: Count the comparisons of two duplicate checks" >}}
Write `duplicate_check_steps(items)` that returns the number of **comparisons** a naive double loop makes before it can say that there are no duplicates (compare each pair once). For `n` distinct items the answer must be `n * (n - 1) / 2`. Then show how a single pass with a set needs only `n` look-ups.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def duplicate_check_steps(items: list) -> int:
    steps = 0
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            steps += 1
            if items[i] == items[j]:
                return steps
    return steps

def set_check_lookups(items: list) -> int:
    seen, lookups = set(), 0
    for item in items:
        lookups += 1
        if item in seen:
            break
        seen.add(item)
    return lookups

for n in (10, 100, 1000):
    data = list(range(n))
    assert duplicate_check_steps(data) == n * (n - 1) // 2
    assert set_check_lookups(data) == n
```

</details>

{{< quiz id="bo1" q="What happens to the work of an O(n squared) algorithm when n doubles?" options="It doubles|It becomes four times larger|It stays the same" answer="2" explain="Quadratic growth means doubling n makes the work 2 times 2 = 4 times larger." >}}

**Further reading**

- [Python Wiki: Time Complexity](https://wiki.python.org/moin/TimeComplexity)
- [Wikipedia: Big O notation](https://en.wikipedia.org/wiki/Big_O_notation)
- [Python Library: timeit](https://docs.python.org/3/library/timeit.html)
