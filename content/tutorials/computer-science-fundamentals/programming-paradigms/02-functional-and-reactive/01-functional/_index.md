---
title: "Functional Programming"
linkTitle: "Functional Programming"
description: "Learn pure functions, immutability and higher-order functions, and how to build programs as pipelines of small transformations."
weight: 1
---

{{< part "concept" "Why functional ideas help" >}}

**Functional programming (FP)** builds programs from **functions that take values and return values**, without changing anything else. The key ideas:

- A **pure function** gives the same output for the same input, and has **no side effects** (it does not change outside data, print, or read the clock).
- **Immutable data** is never changed. You create a new value instead.
- Functions are **values**: you can pass them to other functions (**higher-order functions**) and return them.

Why use it? Pure functions are easy to test, easy to run in parallel (no shared state) and easy to reason about. Real programs still need side effects (databases, network). FP keeps them at the edges.

Pure functions take input and return output, so they can be chained.

```mermaid
flowchart LR
  A["data"] --> B["filter"] --> C["map"] --> D["reduce"] --> E["result"]
```

{{< part "code" "Pure functions, pipelines and composition" >}}

```python {output=auto}
from functools import reduce

def with_tax(price: float, rate: float = 0.2) -> float:        # pure
    return round(price * (1 + rate), 2)

prices = (10, 20, 30)                                          # a tuple: cannot change
taxed = tuple(map(with_tax, prices))
cheap = tuple(p for p in taxed if p < 30)
total = reduce(lambda a, b: a + b, taxed, 0)
print(taxed, cheap, total)

orders = [
    {"id": 1, "paid": True, "amount": 120},
    {"id": 2, "paid": False, "amount": 300},
    {"id": 3, "paid": True, "amount": 80},
]
paid_total = sum(o["amount"] for o in orders if o["paid"])    # one expression
print(paid_total)

def compose(*functions):
    def run(value):
        for function in functions:
            value = function(value)
        return value
    return run

clean = compose(str.strip, str.lower, lambda s: s.replace(" ", "-"))
print(clean("  Hello World  "))
print(sorted(orders, key=lambda o: o["amount"], reverse=True)[0]["id"])
```

```text {filename="Output"}
(12.0, 24.0, 36.0) (12.0, 24.0) 72.0
200
hello-world
2
```

- `map` applies a function to each item. `filter` or a condition in a comprehension keeps some items. `reduce` folds many items into one value.
- A **generator expression** or **comprehension** is often clearer than `map` and `filter` in Python.
- `compose` builds a new function from smaller ones. `key=` and `sorted` are higher-order functions you already use.

{{< part "ops" "Pure code against impure reality" >}}

- A function that **changes its argument** is not pure. This is the most common bug: the caller's data changes without notice.
- Pure functions are easy to **cache** with `functools.lru_cache`, because the same input always gives the same output.
- Do not push FP too far. A chain of five `lambda` functions can be harder to read than a loop. Name the steps.

```python {output=auto}
def add_tag_impure(tags: list[str], tag: str) -> list[str]:
    tags.append(tag)                       # changes the caller's list
    return tags

def add_tag_pure(tags: tuple[str, ...], tag: str) -> tuple[str, ...]:
    return (*tags, tag)                    # a new tuple

original = ["a"]
add_tag_impure(original, "b")
print(original)

frozen = ("a",)
print(add_tag_pure(frozen, "b"), frozen)

from functools import lru_cache

calls = 0

@lru_cache(maxsize=None)
def slow_square(n: int) -> int:
    global calls
    calls += 1
    return n * n

print(slow_square(9), slow_square(9), "computed", calls, "time")
```

```text {filename="Output"}
['a', 'b']
('a', 'b') ('a',)
81 81 computed 1 time
```

| Symptom | Likely cause | First action |
|---|---|---|
| The caller's data changed after a function call | The function mutated its argument | Copy first, or return a new value |
| A cache returns old results | The cached function is not pure | Remove hidden inputs, or do not cache it |
| Code is hard to read | Too many nested lambdas | Give each step a name |

{{< part "impact" "What you can do now" >}}

- Write functions that return new values instead of changing their inputs.
- Process collections with comprehensions, `sum`, `sorted` and `reduce`.
- Combine small functions into a pipeline.

{{< callout type="exercise" title="Exercise: Build compose and use it" >}}
Write `compose(*functions)` that applies the functions **from left to right**. Then use it to build `normalize_email` that strips spaces, lowercases the text, and rejects (raises `ValueError`) text with no `@`. The input list must not be changed.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def compose(*functions):
    def run(value):
        for function in functions:
            value = function(value)
        return value
    return run

def require_at(text: str) -> str:
    if "@" not in text:
        raise ValueError("not an email address")
    return text

normalize_email = compose(str.strip, str.lower, require_at)

assert normalize_email("  Ana@Example.COM ") == "ana@example.com"
try:
    normalize_email("not-an-email")
except ValueError:
    pass
else:
    raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="fp1" q="What makes a function pure?" options="It is short|Same input gives same output, with no side effects|It uses lambda" answer="2" explain="A pure function depends only on its inputs and changes nothing outside." >}}

**Further reading**

- [Python HOWTO: Functional Programming](https://docs.python.org/3/howto/functional.html)
- [Python Library: functools](https://docs.python.org/3/library/functools.html)
- [Python Library: itertools](https://docs.python.org/3/library/itertools.html)
