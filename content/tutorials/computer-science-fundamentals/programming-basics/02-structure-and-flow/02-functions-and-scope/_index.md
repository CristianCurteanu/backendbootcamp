---
title: "Functions and Scope"
linkTitle: "Functions and Scope"
description: "Learn how functions package code, how parameters and return values work, where a name is visible, and how closures remember values."
weight: 2
---

{{< part "concept" "Why functions and scope matter" >}}

A **function** is a named block of code that you can run many times with different inputs. It removes repeated code and gives a name to an idea ("calculate tax").

**Scope** decides where a name can be used. A name created inside a function is **local**: the outside cannot see it. This keeps functions independent, so a change in one place does not break another.

A **closure** is a function that remembers the names from the place where it was created. Closures are how you build functions that carry some private state.

Python looks up a name in the local, enclosing, global and built-in scopes, in that order (LEGB).

```mermaid
flowchart LR
  L["Local"] --> E["Enclosing"] --> G["Global"] --> B["Built-in"]
```

{{< part "code" "Parameters, scope and closures" >}}

```python {output=auto}
def price_with_tax(price: float, rate: float = 0.2) -> float:
    total = price * (1 + rate)            # `total` is local
    return round(total, 2)

print(price_with_tax(100), price_with_tax(100, rate=0.1))

rate = 0.5                                # global name
def show() -> float:
    return rate                           # reads the global
print(show())

def broken() -> None:
    try:
        print(local_only)
    except NameError as error:
        print("NameError:", error)
broken()

def make_counter():
    count = 0
    def increment() -> int:
        nonlocal count                    # change the outer name
        count += 1
        return count
    return increment

counter = make_counter()
print(counter(), counter(), counter())
other = make_counter()                    # has its own count
print(other())
```

```text {filename="Output"}
120.0 110.0
0.5
NameError: name 'local_only' is not defined
1 2 3
1
```

- Parameters can have **defaults**. Name an argument to avoid mixing the order: `rate=0.1`.
- Python looks up a name in this order: **L**ocal, **E**nclosing function, **G**lobal, **B**uilt-in.
- `nonlocal` lets an inner function change a variable of the outer function.
- `make_counter` returns a **closure**: `increment` keeps its own `count`.

{{< part "ops" "Where functions surprise you" >}}

Two traps appear in almost every code base.

**1. A mutable default value is shared between calls.** The default is created **once**, when the function is defined.

**2. Closures in loops capture the variable, not its value.** All of them see the last value.

```python {output=auto}
def add_item(item, items=[]):             # bug: one shared list
    items.append(item)
    return items

print(add_item("a"), add_item("b"))

def add_item_fixed(item, items=None):
    items = [] if items is None else items
    items.append(item)
    return items

print(add_item_fixed("a"), add_item_fixed("b"))

late = [lambda: i for i in range(3)]
print([f() for f in late])                # all see the last i

bound = [lambda i=i: i for i in range(3)]
print([f() for f in bound])
```

```text {filename="Output"}
['a', 'b'] ['a', 'b']
['a'] ['b']
[2, 2, 2]
[0, 1, 2]
```

| Symptom | Likely cause | First action |
|---|---|---|
| Data from an earlier call appears | Mutable default argument | Use `None` and create the object inside |
| All closures return the same value | Late binding in a loop | Bind the value: `lambda i=i: ...` |
| `UnboundLocalError` | Assigned to a global name inside a function | Use a parameter, or declare `global` on purpose |

{{< part "impact" "What you can do now" >}}

- Split code into small functions with clear inputs and outputs.
- Predict which name Python will find, using the LEGB order.
- Use closures for small private state, and avoid the two common traps.

{{< callout type="exercise" title="Exercise: A rate limiter with a closure" >}}
Write `make_limiter(max_calls)`. It returns a function `allow()`. The first `max_calls` calls to `allow()` return `True`. Every later call returns `False`. Two limiters must not share their counters.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def make_limiter(max_calls: int):
    calls = 0

    def allow() -> bool:
        nonlocal calls
        calls += 1
        return calls <= max_calls

    return allow

a = make_limiter(2)
b = make_limiter(1)
assert [a(), a(), a()] == [True, True, False]
assert [b(), b()] == [True, False]
```

</details>

{{< quiz id="fn1" q="What is wrong with def f(x, items=[])?" options="The list is shared between calls|It is a syntax error|x must come last" answer="1" explain="The default list is created once, so every call that uses the default changes the same list." >}}

**Further reading**

- [Python Tutorial: Defining Functions](https://docs.python.org/3/tutorial/controlflow.html#defining-functions)
- [Python Tutorial: Python Scopes and Namespaces](https://docs.python.org/3/tutorial/classes.html#python-scopes-and-namespaces)
- [Python FAQ: Why do lambdas defined in a loop with different values all return the same result?](https://docs.python.org/3/faq/programming.html#why-do-lambdas-defined-in-a-loop-with-different-values-all-return-the-same-result)
