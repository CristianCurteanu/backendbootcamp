---
title: "Advanced Generators"
linkTitle: "Advanced Generators"
description: "Delegate with yield from, send values into generators, close and throw into them, and write generator-based context managers and coroutines."
weight: 10
---

{{< part "concept" "Generators that talk back" >}}

A generator is more than a source of values. It is a **paused function** that you can also talk to. Four tools extend `yield`:

- **`yield from other`** hands control to another iterable or generator. Its items pass straight through, and its `return` value becomes the result of the `yield from` expression. It is the clean way to join generators and to walk trees.
- **`gen.send(value)`** resumes the generator and makes `value` the result of the paused `yield` expression. This turns a generator into a small **coroutine**: it receives data as well as giving data.
- **`gen.close()`** stops the generator by raising `GeneratorExit` at the paused `yield`, so `finally` blocks and `with` blocks clean up.
- **`gen.throw(error)`** raises an exception inside the generator at the paused `yield`, so it can handle it or clean up.

Two related ideas:
- A generator can **`return value`**. The value is stored in `StopIteration.value`, and `yield from` receives it.
- `contextlib.contextmanager` turns a generator with one `yield` into a context manager for the `with` statement.

Note: for concurrent I/O, modern Python uses `async` and `await`. Generators with `send` are a good way to understand the idea, and they are still used for stateful helpers and `@contextmanager`.

```mermaid
flowchart LR
  C["caller"] -- "send(value)" --> G["generator paused at yield"]
  G -- "yield result" --> C
  C -- "close() / throw(e)" --> G
```

{{< part "code" "yield from, send, close and throw" >}}

### Delegate with yield from

`yield from` replaces a `for` loop that only re-yields items, and it also passes back the inner generator's return value.

```python {output=auto}
def numbers():
    yield 1
    yield 2
    return "done"

def wrapper():
    result = yield from numbers()
    print("inner returned:", result)
    yield 3

print(list(wrapper()))
```

```text {filename="Output"}
inner returned: done
[1, 2, 3]
```

### Walk a tree recursively

Recursion with `yield from` is the shortest way to flatten nested data.

```python {output=auto}
def flatten(value):
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from flatten(item)
    else:
        yield value

print(list(flatten([1, [2, [3, 4]], (5, [6]), 7])))
```

```text {filename="Output"}
[1, 2, 3, 4, 5, 6, 7]
```

### Send values into a generator

The first `next()` runs to the first `yield`. After that, `send(x)` makes `x` the value of the `yield` expression.

```python {output=auto}
def running_average():
    total = 0.0
    count = 0
    average = None
    while True:
        value = yield average
        total += value
        count += 1
        average = total / count

avg = running_average()
next(avg)                      # prime: run to the first yield
print(avg.send(10), avg.send(20), avg.send(30))
```

```text {filename="Output"}
10.0 15.0 20.0
```

### Close and clean up

`close()` raises `GeneratorExit` at the paused `yield`. A `finally` block runs, so resources are released.

```python {output=auto}
def reader():
    print("open")
    try:
        for n in range(100):
            yield n
    finally:
        print("close resource")

gen = reader()
print(next(gen), next(gen))
gen.close()
print("closed")
```

```text {filename="Output"}
open
0 1
close resource
closed
```

### Throw an error into a generator

`throw()` raises an exception at the paused `yield`. The generator may catch it and continue.

```python {output=auto}
def resilient():
    while True:
        try:
            value = yield
            print("got", value)
        except ValueError as error:
            print("recovered from", error)

gen = resilient()
next(gen)
gen.send("a")
gen.throw(ValueError("bad input"))
gen.send("b")
gen.close()
```

```text {filename="Output"}
got a
recovered from bad input
got b
```

### A generator as a context manager

`@contextmanager` runs the code before `yield` on entry and the code after it on exit, even when an error occurs.

```python {output=auto}
from contextlib import contextmanager
from time import perf_counter

@contextmanager
def timer(label):
    start = perf_counter()
    try:
        yield
    finally:
        elapsed = perf_counter() - start
        print(f"{label} took {'< 1 s' if elapsed < 1 else '>= 1 s'}")

with timer("sum"):
    total = sum(range(1000))
print(total)
```

```text {filename="Output"}
sum took < 1 s
499500
```

{{< part "ops" "Use the advanced tools carefully" >}}

- **Prime a coroutine.** A generator that uses `send` must run to its first `yield` with `next(gen)` before the first `send(value)`, otherwise Python raises `TypeError: can't send non-None value to a just-started generator`. A small decorator can do this for you.
- **Always make cleanup explicit.** Put resource release in `try`/`finally` inside the generator. Callers that stop early should call `close()`, which also happens when the generator is garbage collected.
- **Do not `yield` inside `finally` during `close()`.** A generator that yields while closing raises `RuntimeError: generator ignored GeneratorExit`.
- **Do not swallow `GeneratorExit`.** If you catch `BaseException` or use a bare `except:`, the generator cannot be closed.
- **Keep `send` coroutines small.** A generator that both gives and receives values is hard to follow. For concurrent code use `asyncio` with `async` and `await`. For plain pipelines, prefer simple generators.
- **A `@contextmanager` function must yield exactly once.** Zero or two yields give a `RuntimeError`. Use `try`/`finally` around the `yield` so cleanup runs after an error.
- **Deep recursion has a limit.** A recursive `yield from` over a tree deeper than the recursion limit (about 1000) raises `RecursionError`. For deep trees use an explicit stack.

| Symptom | Likely cause | First action |
|---|---|---|
| `can't send non-None value to a just-started generator` | The generator was not primed | Call `next(gen)` first |
| `RuntimeError: generator ignored GeneratorExit` | A `yield` in the `finally` or `except` of a closing generator | Remove the `yield` there |
| `RuntimeError: generator didn't yield` | A `@contextmanager` function with no `yield` on that path | Make sure it yields exactly once |
| `RecursionError` in a tree walk | The tree is too deep | Use an explicit stack |

{{< part "impact" "What you can do now" >}}

- Join and flatten generators with `yield from`, and use the inner return value.
- Write a small coroutine with `send`, and prime it.
- Close and throw into generators, and make cleanup reliable with `try`/`finally`.
- Build a context manager from a generator with `@contextmanager`.

{{< callout type="exercise" title="Exercise: A chunk collector and a safe folder change" >}}
Write a coroutine `collector(size)` that receives items with `send` and returns a list of `size` items each time the batch is full, and `None` otherwise. Then write a context manager `temporary_value(mapping, key, value)` with `@contextmanager` that sets `mapping[key]` to `value` inside the `with` block and restores the old state afterwards (even after an error), including when the key did not exist before.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from contextlib import contextmanager

def collector(size):
    batch = []
    result = None
    while True:
        item = yield result
        result = None
        batch.append(item)
        if len(batch) == size:
            result = batch
            batch = []

@contextmanager
def temporary_value(mapping, key, value):
    missing = object()
    old = mapping.get(key, missing)
    mapping[key] = value
    try:
        yield mapping
    finally:
        if old is missing:
            del mapping[key]
        else:
            mapping[key] = old

c = collector(2)
next(c)
assert c.send("a") is None
assert c.send("b") == ["a", "b"]
assert c.send("c") is None
assert c.send("d") == ["c", "d"]

config = {"mode": "prod"}
with temporary_value(config, "mode", "test"):
    assert config["mode"] == "test"
assert config == {"mode": "prod"}
try:
    with temporary_value(config, "debug", True):
        assert config["debug"] is True
        raise RuntimeError("boom")
except RuntimeError:
    pass
assert config == {"mode": "prod"}
```

</details>

{{< quiz id="adv1" q="What must you do before the first send(value) call on a new generator?" options="Call next(gen) to run it to the first yield|Call gen.close()|Nothing, send works at once" answer="0" explain="A just-started generator can only receive None. Calling next() runs it to the first yield, and after that send(value) works." >}}

{{< quiz id="adv2" q="What does yield from inner() give you besides the inner items?" options="The return value of inner()|The length of inner()|A copy of the items in a list" answer="0" explain="The return value of the inner generator becomes the value of the yield from expression." >}}

**Further reading**

- [Python Reference: Yield expressions](https://docs.python.org/3/reference/expressions.html#yield-expressions)
- [PEP 380: Syntax for delegating to a subgenerator](https://peps.python.org/pep-0380/)
- [Python Library: contextlib.contextmanager](https://docs.python.org/3/library/contextlib.html#contextlib.contextmanager)
