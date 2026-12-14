---
title: "Variable Scope"
linkTitle: "Variable Scope"
description: "Learn where a name can be seen in Python with the LEGB rule, how global and nonlocal work, and how closures capture values and cause late-binding surprises."
weight: 4
---

{{< part "concept" "Why scope matters" >}}

**Scope** is the part of a program where a name can be used. If every name was visible everywhere, any code could change any value, and big programs would be impossible to understand. Scope limits who can see and change what.

Python looks up a name in four places, in this order, the **LEGB rule**:
1. **L**ocal: inside the current function.
2. **E**nclosing: in the functions that contain this function.
3. **G**lobal: at the top level of the module (the file).
4. **B**uilt-in: names such as `len` and `print`.

Rules that follow from this:
- **Assigning** to a name inside a function creates a **local** variable, even if a global with the same name exists (it **shadows** it).
- To **change** a global from inside a function, you must declare `global name`. To change a variable of an enclosing function, use `nonlocal name`. **Reading** needs no declaration.
- A **closure** is an inner function that remembers variables of its enclosing function, even after the outer function has returned.
- Variables created in a **loop or an `if`** are **not** in a new scope. Only functions (and classes, comprehensions) create scopes.

Python looks a name up in four scopes, from the inside out (LEGB).

```mermaid
flowchart LR
  L["Local"] --> E["Enclosing function"] --> G["Global (module)"] --> B["Built-in"] --> N["NameError"]
```

{{< part "code" "Local, global and closures" >}}

```python {output=auto}
counter = 0                                 # a global

def read_counter():
    return counter                           # reading a global needs no declaration

def broken_increment():
    try:
        counter += 1                         # this makes "counter" local, so reading it fails
    except UnboundLocalError as error:
        return f"UnboundLocalError: {error}"

def increment():
    global counter
    counter += 1

print(read_counter(), broken_increment())
increment()
print(read_counter())

def outer():
    message = "from outer"                   # enclosing scope
    def inner():
        return message                       # found by the E in LEGB
    return inner()

print(outer())

def shadow():
    len = 3                                  # a local name that hides the built-in
    return len

print(shadow(), len("abc"))                  # the built-in still works outside

for index in range(3):
    pass
print("loop variable is still visible:", index)
```

```text {filename="Output"}
0 UnboundLocalError: cannot access local variable 'counter' where it is not associated with a value
1
from outer
3 3
loop variable is still visible: 2
```

Closures remember values. The `nonlocal` keyword lets them change one:

```python {output=auto}
def make_counter(start=0):
    count = start
    def next_value():
        nonlocal count                       # change the enclosing variable
        count += 1
        return count
    return next_value

first = make_counter()
second = make_counter(100)
print(first(), first(), second(), first())   # each closure has its own state

functions = [lambda: i for i in range(3)]    # all closures share the same variable i
print([f() for f in functions])

functions = [lambda i=i: i for i in range(3)]   # bind the current value as a default
print([f() for f in functions])
```

```text {filename="Output"}
1 2 101 3
[2, 2, 2]
[0, 1, 2]
```

- The first list shows the **late binding** surprise: the closures look up `i` when they are **called**, and by then the loop has finished, so `i` is 2 for all of them.

{{< part "ops" "Scope in real programs" >}}

- **Avoid changing globals.** `global` makes functions depend on hidden state, which makes them hard to test and not safe for several threads or requests. Pass values in as arguments and return results.
- **Global constants are fine.** Names in `UPPER_CASE` that never change (`MAX_RETRIES = 3`) are a normal way to share settings. Read configuration at start-up, and pass it on.
- **Module-level state is shared by everything that imports the module**, and in a web server it is shared by all requests. A global list that grows with every request is a memory leak, and a global that stores one user's data is a security bug.
- **Do not shadow built-ins** such as `list`, `dict`, `id`, `type`, `input` or `len`. The code that follows will fail in a confusing way.
- **Closures are a clean way to hold small state** (counters, configuration, decorators). If the state grows, use a class (module 7).
- **Beware of late binding** when you create functions in a loop, for example callbacks. Bind the value with a default argument, or with `functools.partial`.
- **Reading is free, writing needs a decision.** If you find yourself writing `global` a lot, the design needs a rethink.

| Symptom | Likely cause | First action |
|---|---|---|
| `UnboundLocalError: cannot access local variable ...` | Assigning to a name makes it local for the whole function | Use `global` or `nonlocal`, or better, pass a parameter |
| `TypeError: 'int' object is not callable` | A built-in name was shadowed by a variable | Rename the variable |
| All callbacks use the last loop value | Closure late binding | Bind the value with a default argument |
| A global changes between requests | Shared module state | Keep request data in local variables |

{{< part "impact" "What you can do now" >}}

- Predict which variable a name refers to with LEGB, and use `global` and `nonlocal` correctly.
- Build closures that hold state, and avoid the late-binding trap.
- Avoid hidden global state, and name variables so that they do not shadow built-ins.

{{< callout type="exercise" title="Exercise: Counters that do not share state" >}}
Write `make_counter(start=0, step=1)` that returns a function. Each call of that function returns the next number (`start`, then `start + step`, and so on) using `nonlocal`. Two counters must not share state. Then write `make_adders(numbers)` that returns a list of functions, where the function at index `i` adds `numbers[i]` to its argument. It must not suffer from the late-binding problem.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def make_counter(start: int = 0, step: int = 1):
    current = start - step
    def next_value() -> int:
        nonlocal current
        current += step
        return current
    return next_value

def make_adders(numbers: list[int]):
    return [lambda x, n=n: x + n for n in numbers]

a, b = make_counter(), make_counter(10, 5)
assert [a(), a(), a()] == [0, 1, 2]
assert [b(), b()] == [10, 15]
assert a() == 3
adders = make_adders([1, 10, 100])
assert [add(5) for add in adders] == [6, 15, 105]
print("counters and adders are independent")
```

</details>

{{< quiz id="scope1" q="Inside a function you write count += 1 and count is a global. What happens without a global declaration?" options="UnboundLocalError|The global changes|A new global is created" answer="0" explain="The assignment makes count local, so reading it before it has a value fails." >}}

**Further reading**

- [Python Tutorial: Python scopes and namespaces](https://docs.python.org/3/tutorial/classes.html#python-scopes-and-namespaces)
- [Python Language Reference: Naming and binding](https://docs.python.org/3/reference/executionmodel.html#naming-and-binding)
- [Python FAQ: Rules for local and global variables](https://docs.python.org/3/faq/programming.html#what-are-the-rules-for-local-and-global-variables-in-python)
