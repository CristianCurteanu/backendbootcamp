---
title: "Advanced Lambda Patterns"
linkTitle: "Advanced Lambda Patterns"
description: "Use lambdas for dispatch tables, multi-key sorting, composition and callbacks, and avoid late binding, hidden state and unreadable one-liners."
weight: 6
---

{{< part "concept" "Beyond sort keys" >}}

The previous lesson showed a lambda as a sort key. A lambda is also a **value**: you can store it in a dictionary, return it from a function, pass it to another function, or combine it with another lambda. These uses are called **higher-order** programming, and they replace long `if`/`elif` chains and small helper classes.

Four patterns cover most real uses:

- **Dispatch table.** A dictionary that maps a name to a function. It replaces an `if`/`elif` ladder, and adding a case is one new entry.
- **Key builders.** A lambda that returns a tuple sorts by several fields. Negating a number reverses one field only.
- **Composition.** A function that takes two functions and returns a new one that applies them in order.
- **Pre-bound callbacks.** A lambda with a default argument (`lambda x, n=n: ...`) captures the value of `n` **now**, not when the lambda runs.

A lambda still has one expression, no statements, and the name `<lambda>`. These patterns work because of those limits: each lambda is small enough to read at a glance. When a lambda grows, name it with `def`.

```mermaid
flowchart LR
  I["input value"] --> F1["lambda 1"] --> F2["lambda 2"] --> O["result"]
  C["name from user"] --> T["dispatch table"] --> F1
```

{{< part "code" "Dispatch tables, keys and composition" >}}

### A dispatch table

A dictionary of lambdas replaces an `if`/`elif` chain. Looking up an unknown name fails with a clear error.

```python {output=auto}
operations = {
    "add": lambda a, b: a + b,
    "sub": lambda a, b: a - b,
    "mul": lambda a, b: a * b,
    "div": lambda a, b: a / b if b else float("nan"),
}

def calculate(name, a, b):
    try:
        operation = operations[name]
    except KeyError:
        raise ValueError(f"unknown operation: {name!r}") from None
    return operation(a, b)

print(calculate("add", 2, 3), calculate("div", 9, 3), calculate("div", 1, 0))
try:
    calculate("pow", 2, 3)
except ValueError as error:
    print(error)
```

### Sorting by several keys

A tuple key compares field by field. Negate a number to reverse that field only, and use `reverse=True` when all fields go the same way.

```python {cont=true}
people = [
    {"name": "Zed", "age": 30, "city": "Oslo"},
    {"name": "Ann", "age": 30, "city": "Rome"},
    {"name": "Bob", "age": 25, "city": "Oslo"},
]
by_age_desc_then_name = sorted(people, key=lambda p: (-p["age"], p["name"]))
print([p["name"] for p in by_age_desc_then_name])

by_city_casefold = sorted(people, key=lambda p: (p["city"].casefold(), p["name"]))
print([p["name"] for p in by_city_casefold])
```

### Compose and pipe functions

`compose` returns a new function, so a lambda that calls `f(g(x))` becomes reusable. `reduce` generalizes this to any number of functions.

```python {cont=true}
from functools import reduce

compose = lambda f, g: lambda x: f(g(x))
strip_then_title = compose(str.title, str.strip)
print(strip_then_title("  hello world  "))

def pipe(*functions):
    return lambda value: reduce(lambda acc, fn: fn(acc), functions, value)

clean = pipe(str.strip, str.lower, lambda s: s.replace(" ", "-"))
print(clean("  Hello Big World "))
```

```text {filename="Output"}
5 3.0 nan
unknown operation: 'pow'
['Ann', 'Zed', 'Bob']
['Bob', 'Zed', 'Ann']
Hello World
hello-big-world
```

### Capture values at definition time

Lambdas look up variables when they **run**. A default argument captures the value when the lambda is **created**.

```python {output=auto}
late = [lambda: i for i in range(3)]
print([f() for f in late])

early = [lambda i=i: i for i in range(3)]
print([f() for f in early])

from functools import partial
fixed = [partial(lambda n, i: n + i, i=i) for i in range(3)]
print([f(10) for f in fixed])
```

```text {filename="Output"}
[2, 2, 2]
[0, 1, 2]
[10, 11, 12]
```

### Callbacks with the standard library

`functools.cmp_to_key` adapts an old two-argument comparison, and `operator` replaces the simplest lambdas.

```python {output=auto}
from functools import cmp_to_key
from operator import itemgetter, methodcaller

def compare_length_then_alpha(a, b):
    return (len(a) > len(b)) - (len(a) < len(b)) or (a > b) - (a < b)

words = ["pear", "fig", "apple", "kiwi", "date"]
print(sorted(words, key=cmp_to_key(compare_length_then_alpha)))
print(sorted(words, key=lambda w: (len(w), w)))      # same result, simpler

rows = [("b", 2), ("a", 2), ("c", 1)]
print(sorted(rows, key=itemgetter(1, 0)))
print(list(map(methodcaller("upper"), words)))
```

```text {filename="Output"}
['fig', 'date', 'kiwi', 'pear', 'apple']
['fig', 'date', 'kiwi', 'pear', 'apple']
[('c', 1), ('a', 2), ('b', 2)]
['PEAR', 'FIG', 'APPLE', 'KIWI', 'DATE']
```

{{< part "ops" "Keeping lambdas safe and readable" >}}

- **Late binding is the number one lambda bug.** Lambdas made in a loop share the loop variable. Bind with `lambda i=i: ...` or `functools.partial`, and test with a loop of at least two items.
- **Do not hide state in a lambda.** A lambda that changes a list or a dictionary with `append` is hard to review and to test. Return a new value instead.
- **Validate dispatch names.** A dispatch table is safe because you choose the functions. Never build the name into code with `eval`, and never let a user supply the function itself.
- **Give long pipelines names.** If a `pipe` has more than three steps, name each step with `def`, so a traceback shows which step failed.
- **Check the cost of `sorted` keys.** A key function runs once per item. Reading a file or calling a service inside the key makes sorting slow, so prepare the values first.
- **Prefer `operator` for plain access.** `itemgetter("age")` is faster and clearer than `lambda p: p["age"]`, and it pickles for use with `multiprocessing`, which lambdas do not.

| Symptom | Likely cause | First action |
|---|---|---|
| All callbacks return the last value | Late binding of a loop variable | `lambda i=i: i` or `partial` |
| `PicklingError` with `multiprocessing` | Lambdas cannot be pickled | Use a module-level `def` or `operator` |
| `TypeError` in a sort key | Mixed types, such as `None` and `int`, in the key | Map missing values to a safe default in the key |
| `KeyError` in the dispatch table | Unknown name | Catch it and raise a clear `ValueError` |

{{< part "impact" "What you can do now" >}}

- Replace an `if`/`elif` chain with a dispatch table of small functions.
- Sort by several fields, in mixed directions, with a tuple key.
- Compose functions, and bind values safely at definition time.
- Know when to switch from a lambda to `def`, `partial` or `operator`.

{{< callout type="exercise" title="Exercise: A small text pipeline" >}}
Write `make_pipeline(steps)` where `steps` is a list of step names such as `["strip", "lower", "dashes"]`. A dictionary of lambdas maps each name to a function: `strip` removes outer spaces, `lower` lowercases, `dashes` replaces spaces with `-`. The function returns one function that applies the steps in order. An unknown step name raises `ValueError`. Then write `top_words(text, n)` that returns the `n` most common words, sorted by count (high to low), then alphabetically.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from collections import Counter
from functools import reduce

STEPS = {
    "strip": lambda s: s.strip(),
    "lower": lambda s: s.lower(),
    "dashes": lambda s: s.replace(" ", "-"),
}

def make_pipeline(steps):
    functions = []
    for name in steps:
        if name not in STEPS:
            raise ValueError(f"unknown step: {name}")
        functions.append(STEPS[name])
    return lambda text: reduce(lambda acc, fn: fn(acc), functions, text)

def top_words(text, n):
    counts = Counter(text.lower().split())
    return sorted(counts, key=lambda w: (-counts[w], w))[:n]

pipeline = make_pipeline(["strip", "lower", "dashes"])
assert pipeline("  Big Red Fox ") == "big-red-fox"
assert make_pipeline([])("same") == "same"
try:
    make_pipeline(["shout"])
except ValueError:
    pass
else:
    raise AssertionError("expected ValueError")
assert top_words("b a b c a b", 2) == ["b", "a"]
assert top_words("", 3) == []
```

</details>

{{< quiz id="lam2" q="Why does [lambda: i for i in range(3)] give three functions that all return 2?" options="Lambdas look up i when they run, after the loop ended|range changes its values|Lambdas cannot read loop variables" answer="0" explain="A lambda reads the variable when it is called, so all three see the final value. A default argument such as lambda i=i: i captures the value at creation." >}}

{{< quiz id="lam3" q="Which tool lets you use an old two-argument comparison function as a sort key?" options="functools.cmp_to_key|operator.itemgetter|functools.partial" answer="0" explain="cmp_to_key wraps a function that compares two items and returns a key that sorted accepts." >}}

**Further reading**

- [Python Library: functools](https://docs.python.org/3/library/functools.html)
- [Python Library: operator](https://docs.python.org/3/library/operator.html)
- [Python Sorting HOW TO](https://docs.python.org/3/howto/sorting.html)
