---
title: 'Built-in objects'
description: 'Learn the built-in functions and names Python gives you without an import, see the most useful ones, and avoid shadowing them by accident.'
linkTitle: 'Built-in objects'
weight: 3
---

{{< part "concept" "Why builtins" >}}

Some names work everywhere without `import`: `len`, `print`, `sorted`, `zip`, `list`. They live in the **builtins** module. Knowing the built-ins well saves you code and imports. Using their names for your own variables (`list`, `id`, `type`) causes bugs that are hard to see.

{{< part "code" "Useful built-ins" >}}

```python {output=auto}
import builtins

prices = [12.5, 8.0, 20.0]
names = ["tea", "cake", "soup"]

print(sorted(zip(names, prices), key=lambda p: p[1]))
print(sum(prices), min(prices), max(prices), any(p > 15 for p in prices), all(p > 5 for p in prices))
print(list(enumerate(names, start=1)))
print(isinstance(3, int), abs(-4), round(2.675, 2), divmod(17, 5))
print(builtins.len is len, len(dir(builtins)) > 100)
```

```text {filename="Output"}
[('cake', 8.0), ('tea', 12.5), ('soup', 20.0)]
40.5 8.0 20.0 True True
[(1, 'tea'), (2, 'cake'), (3, 'soup')]
True 4 2.67 (3, 2)
True True
```

- `zip` pairs items. `enumerate` adds a counter. `sorted` returns a new sorted list.
- `any` and `all` test a condition for items.
- `import builtins` lets you reach the original name, even if you hide it.

{{< part "ops" "Pitfalls and checks" >}}

- **Shadowing:** a variable named `list` hides the built-in for the rest of that scope:

```python {output=auto}
list = [1, 2, 3]
try:
    list("abc")
except TypeError as error:
    print("TypeError:", error)

import builtins
print(builtins.list("abc"))
```

```text {filename="Output"}
TypeError: 'list' object is not callable
['a', 'b', 'c']
```

- Names to avoid for variables: `list`, `dict`, `set`, `str`, `id`, `type`, `input`, `max`, `min`, `sum`, `filter`, `map`, `file`, `format`.
- A linter (`ruff`, `flake8-builtins`) finds shadowing for you.
- `round(2.675, 2)` gives `2.67`, not `2.68`, because of binary floats. For money, use `decimal`.

{{< part "impact" "What you can do now" >}}

- Use the most useful built-ins instead of writing loops.
- Recognize and avoid shadowing.
- Reach the original built-in with `builtins`.

{{< quiz id="bi1" q="What happens if you name a variable list?" options="It hides the built-in list|Python raises an error|Nothing" answer="1" explain="The built-in `list` is hidden in that scope, and later calls to `list(...)` fail." >}}
