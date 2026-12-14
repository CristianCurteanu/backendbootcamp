---
title: "Lambda Functions"
linkTitle: "Lambda Functions"
description: "Learn what lambda expressions are, where they fit best as sort keys and small callbacks, and when a named function, partial or itemgetter is clearer."
weight: 5
---

{{< part "concept" "Why lambdas exist" >}}

A **lambda** is a small anonymous function written as a single expression: `lambda x: x * 2`. It is the same kind of object as a function made with `def`, but it has **no name**, and its body is **one expression** with an implicit `return`.

Lambdas are useful when you need a tiny function **right there**, as an argument. The best-known case is the `key=` argument of `sorted`, `min`, `max` and `list.sort`: it tells Python what to compare.

The limits are on purpose:
- Only **one expression**. No statements such as `if` blocks, loops, assignments or `return`. (A conditional **expression** `a if c else b` is allowed.)
- No docstring, and in a traceback it shows as `<lambda>`, so errors are harder to trace.

Rule of thumb: if the function is simple and used once, in place, use a lambda. If you give it a name or it needs more than one line, use `def`. The standard library also has `operator.itemgetter`, `operator.attrgetter` and `functools.partial`, which replace the most common lambdas with clearer code.

{{< part "code" "Lambdas as keys and callbacks" >}}

```python {output=auto}
square = lambda x: x * x
add = lambda a, b=1: a + b
print(square(5), add(2), add(2, 3), square.__name__)

users = [
    {"name": "cy", "score": 70},
    {"name": "ann", "score": 90},
    {"name": "bob", "score": 90},
]
by_score = sorted(users, key=lambda user: user["score"], reverse=True)
print([u["name"] for u in by_score])
by_score_then_name = sorted(users, key=lambda user: (-user["score"], user["name"]))
print([u["name"] for u in by_score_then_name])

best = max(users, key=lambda user: user["score"])
print(best["name"])

numbers = [1, 2, 3, 4, 5, 6]
print(list(map(lambda n: n * 10, numbers)))
print(list(filter(lambda n: n % 2 == 0, numbers)))
print([n * 10 for n in numbers if n % 2 == 0])           # a comprehension is often clearer

label = lambda n: "even" if n % 2 == 0 else "odd"        # a conditional expression is allowed
print(label(4), label(7))
```

```text {filename="Output"}
25 3 5 <lambda>
['ann', 'bob', 'cy']
['ann', 'bob', 'cy']
ann
[10, 20, 30, 40, 50, 60]
[2, 4, 6]
[20, 40, 60]
even odd
```

The standard library replaces many lambdas with something more readable:

```python {output=auto}
from functools import partial, reduce
from operator import attrgetter, itemgetter

users = [{"name": "cy", "score": 70}, {"name": "ann", "score": 90}]
print(sorted(users, key=itemgetter("name")))             # instead of lambda u: u["name"]

class Item:
    def __init__(self, name, price):
        self.name, self.price = name, price

items = [Item("pen", 3), Item("ink", 1)]
print([i.name for i in sorted(items, key=attrgetter("price"))])

power = lambda base, exponent: base ** exponent
square = partial(power, exponent=2)                      # fix one argument
print(square(7))

print(reduce(lambda total, n: total + n, [1, 2, 3, 4]))  # works, but sum() is clearer
print(sum([1, 2, 3, 4]))
```

```text {filename="Output"}
[{'name': 'ann', 'score': 90}, {'name': 'cy', 'score': 70}]
['ink', 'pen']
49
10
10
```

{{< part "ops" "Using lambdas wisely" >}}

- **Name anything that is used twice.** `square = lambda x: x * x` is not what lambdas are for. PEP 8 says: use `def square(x): return x * x`, because the function then has a real name in tracebacks.
- **Keep them tiny.** If a lambda needs a second thought to read, write a named function. Readers and reviewers will thank you.
- **Beware of late binding.** Lambdas created in a loop capture the variable, not its current value (see the scope lesson). Use `lambda i=i: ...` or `partial`.
- **Prefer comprehensions to `map` and `filter` with lambdas.** `[n * 10 for n in numbers if n % 2 == 0]` is shorter and clearer than `map` and `filter` together.
- **Sorting keys are called once per item** (not once per comparison), so a simple key is cheap. A key that does slow work (a database call or file access) makes sorting slow. Calculate such values first.
- **Errors in lambdas are hard to read** because the name is `<lambda>`. When a callback fails in production, a named function is easier to find in the logs.
- **Never use `eval` or user text to build a lambda.** That is code injection. Build behaviour from fixed functions that you choose by name (a dictionary of functions).

| Symptom | Likely cause | First action |
|---|---|---|
| `SyntaxError` in a lambda | A statement such as `if` or `=` in the body | Use `def`, or a conditional expression |
| Callbacks all use the same value | Late binding in a loop | Bind with `lambda i=i: ...` |
| A traceback shows only `<lambda>` | An anonymous function | Use a named function |

{{< part "impact" "What you can do now" >}}

- Write lambdas for sort keys and short callbacks, and know their limits.
- Replace lambdas with `itemgetter`, `attrgetter`, `partial` or a comprehension when that is clearer.
- Choose between a lambda and a named function by readability.

{{< callout type="exercise" title="Exercise: Sort by several keys" >}}
Write `rank_players(players)` where each player is a dictionary with `"name"` and `"points"`. Return the **names** ordered by points from high to low, and by name (A to Z) when the points are equal. Use `sorted` with a `key`. Then write `dispatch(commands)` that takes a dictionary like `{"double": lambda x: x * 2, "negate": lambda x: -x}` and returns a function `run(name, value)` that calls the right one, and raises `KeyError` with a clear message for an unknown name.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def rank_players(players: list[dict]) -> list[str]:
    ordered = sorted(players, key=lambda p: (-p["points"], p["name"]))
    return [p["name"] for p in ordered]

def dispatch(commands: dict):
    def run(name, value):
        if name not in commands:
            raise KeyError(f"unknown command: {name}")
        return commands[name](value)
    return run

players = [{"name": "zed", "points": 5}, {"name": "ann", "points": 9}, {"name": "bob", "points": 9}, {"name": "cy", "points": 1}]
assert rank_players(players) == ["ann", "bob", "zed", "cy"]
assert rank_players([]) == []
run = dispatch({"double": lambda x: x * 2, "negate": lambda x: -x})
assert run("double", 4) == 8 and run("negate", 4) == -4
try:
    run("explode", 1)
except KeyError as error:
    print("KeyError:", error)
else:
    raise AssertionError("expected KeyError")
```

</details>

{{< quiz id="lam1" q="Which is the best use of a lambda?" options="A short key function passed to sorted|A long function with loops|A function used in many places" answer="0" explain="Lambdas fit small one-expression functions that are used once, in place, such as a sort key." >}}

**Further reading**

- [Python Tutorial: Lambda expressions](https://docs.python.org/3/tutorial/controlflow.html#lambda-expressions)
- [Python Library: operator.itemgetter](https://docs.python.org/3/library/operator.html#operator.itemgetter)
- [Python Library: functools.partial](https://docs.python.org/3/library/functools.html#functools.partial)
