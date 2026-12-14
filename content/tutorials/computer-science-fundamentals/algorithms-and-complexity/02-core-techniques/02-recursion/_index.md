---
title: "Recursion"
linkTitle: "Recursion"
description: "Learn how a function can solve a problem by calling itself, why every recursion needs a base case, and how to avoid slow or too-deep recursion."
weight: 2
---

{{< part "concept" "Why recursion" >}}

**Recursion** means a function solves a problem by calling **itself** on a smaller version of the same problem. It fits problems that are naturally nested: folders inside folders, nested JSON, trees, splitting data in halves.

Every recursive function needs two parts:
1. A **base case**: an input so small that the answer is direct. It stops the recursion.
2. A **recursive case**: reduce the problem, call yourself, and combine the result.

Without a base case, the function calls itself forever, until Python stops it with an error.

Each call waits for a smaller call, until the base case stops the descent.

```mermaid
flowchart TD
  A["fact(3)"] --> B["3 * fact(2)"]
  B --> C["2 * fact(1)"]
  C --> D["base case: fact(1) = 1"]
  D -->|"returns 1"| C
  C -->|"returns 2"| B
  B -->|"returns 6"| A
```

{{< part "code" "Factorial, nested data and a slow example" >}}

```python {output=auto}
def factorial(n: int) -> int:
    if n <= 1:                      # base case
        return 1
    return n * factorial(n - 1)     # recursive case: a smaller problem

print(factorial(5), factorial(10))

def depth(value) -> int:
    """How deeply are lists nested?"""
    if not isinstance(value, list):
        return 0
    return 1 + max((depth(item) for item in value), default=0)

print(depth([1, [2, [3, [4]]]]), depth([]), depth(7))

calls = 0
def fib(n: int) -> int:
    global calls
    calls += 1
    return n if n < 2 else fib(n - 1) + fib(n - 2)

print(fib(20), "took", calls, "calls")
```

```text {filename="Output"}
120 3628800
4 1 0
6765 took 21891 calls
```

- `factorial(5)` calls `factorial(4)`, which calls `factorial(3)`, and so on, until the base case.
- `depth` handles data of **any** nesting level, which a loop cannot do easily.
- Naive `fib` recomputes the same values again and again: 21,891 calls for `fib(20)`.

{{< part "ops" "Limits and fixes" >}}

- **Python limits recursion depth** (about 1000 by default). A deeper chain raises `RecursionError`. Python does not optimize tail calls.
- **Repeated work** makes some recursions exponential. **Memoization** (`lru_cache`) stores results.
- **Prefer a loop** when the problem is a simple repetition. Use recursion when the data is nested or the problem splits into parts.
- Raising the limit with `sys.setrecursionlimit` can crash Python (a real stack overflow). Convert to a loop instead.

```python {output=auto}
import sys
from functools import lru_cache

def count_down(n: int) -> int:
    return 0 if n == 0 else 1 + count_down(n - 1)

try:
    count_down(100_000)
except RecursionError:
    print("RecursionError at depth beyond", sys.getrecursionlimit())

def count_down_loop(n: int) -> int:
    total = 0
    while n > 0:
        total += 1
        n -= 1
    return total

print(count_down_loop(100_000))

@lru_cache(maxsize=None)
def fast_fib(n: int) -> int:
    return n if n < 2 else fast_fib(n - 1) + fast_fib(n - 2)

print(fast_fib(80))
```

```text {filename="Output"}
RecursionError at depth beyond 1000
100000
23416728348467685
```

| Symptom | Likely cause | First action |
|---|---|---|
| `RecursionError: maximum recursion depth exceeded` | No base case, or input too deep | Check the base case, or switch to a loop |
| Function becomes extremely slow for `n > 30` | Repeated subproblems | Add `@lru_cache`, or use a loop |

{{< part "impact" "What you can do now" >}}

- Write a recursive function with a clear base case and a smaller recursive call.
- Process nested data of any depth.
- Fix too-deep and too-slow recursion with a loop or memoization.

{{< callout type="exercise" title="Exercise: Flatten nested lists" >}}
Write `flatten(value)`. It takes a list that may contain other lists at any depth, and returns one flat list with the non-list items in their original order. Use recursion.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def flatten(value: list) -> list:
    result: list = []
    for item in value:
        if isinstance(item, list):
            result.extend(flatten(item))
        else:
            result.append(item)
    return result

assert flatten([1, [2, [3, [4]], 5], 6]) == [1, 2, 3, 4, 5, 6]
assert flatten([]) == []
assert flatten([[], [[]]]) == []
assert flatten(["a", ["b", ["c"]]]) == ["a", "b", "c"]
```

</details>

{{< quiz id="rec1" q="What does every recursive function need to stop?" options="A base case|A loop|A global variable" answer="1" explain="Without a base case, the function calls itself until Python raises RecursionError." >}}

**Further reading**

- [Python Language Reference: Function definitions](https://docs.python.org/3/reference/compound_stmts.html#function-definitions)
- [Python Library: sys.setrecursionlimit](https://docs.python.org/3/library/sys.html#sys.setrecursionlimit)
- [Python Library: functools.lru_cache](https://docs.python.org/3/library/functools.html#functools.lru_cache)
