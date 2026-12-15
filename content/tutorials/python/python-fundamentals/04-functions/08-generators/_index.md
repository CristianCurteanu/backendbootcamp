---
title: "Generators and yield"
linkTitle: "Generators and yield"
description: "Write generator functions with yield, understand lazy evaluation and paused state, and process large or endless data with constant memory."
weight: 8
---

{{< part "concept" "Functions that pause" >}}

A **generator function** looks like a normal function, but it uses `yield` instead of `return`. Calling it does **not** run the body. It returns a **generator object**, which is an iterator. Each time you ask for the next item, the body runs until the next `yield`, hands that value out, and **pauses** with all local variables kept.

Why use generators:
- **Low memory.** A generator makes one item at a time. A list of ten million numbers takes hundreds of megabytes, but a generator over them takes a few hundred bytes.
- **Lazy work.** Items are computed only when needed. If you stop after the first match, the rest is never computed.
- **Clear code.** A generator replaces an iterator class (see the previous lesson) with a short function. Python keeps the state for you.
- **Endless sequences.** A generator can have a `while True` loop, because the consumer decides when to stop.

A generator is **used up** after its last item, just like any iterator. `return` inside a generator ends it.

```mermaid
flowchart LR
  A["call generator function"] --> B["generator object (body not run)"]
  B -- "next()" --> C["run to yield, pause, give value"]
  C -- "next()" --> C
  C -- "body ends" --> D["StopIteration"]
```

{{< part "code" "From yield to useful generators" >}}

### Your first generator

Nothing prints until you ask for items. Watch the order of the output: the body runs in steps.

```python {output=auto}
def count_up(limit):
    print("start")
    for n in range(1, limit + 1):
        print(f"about to yield {n}")
        yield n
    print("done")

gen = count_up(2)
print(type(gen).__name__)
print("first:", next(gen))
print("second:", next(gen))
try:
    next(gen)
except StopIteration:
    print("finished")
```

```text {filename="Output"}
generator
start
about to yield 1
first: 1
about to yield 2
second: 2
done
finished
```

### Use a generator in a for loop

A `for` loop calls `next` for you and stops quietly at the end.

```python {output=auto}
def evens(limit):
    for n in range(0, limit, 2):
        yield n

for value in evens(7):
    print(value, end=" ")
print()
print(sum(evens(101)), list(evens(5)))
```

```text {filename="Output"}
0 2 4 6 
2550 [0, 2, 4]
```

### An endless generator

`fibonacci()` never ends. The consumer takes only what it needs with `islice` or a `break`.

```python {output=auto}
from itertools import islice

def fibonacci():
    a, b = 0, 1
    while True:
        yield a
        a, b = b, a + b

print(list(islice(fibonacci(), 10)))

for number in fibonacci():
    if number > 50:
        print("first above 50:", number)
        break
```

```text {filename="Output"}
[0, 1, 1, 2, 3, 5, 8, 13, 21, 34]
first above 50: 55
```

### Read a big file lazily

A generator that reads a file line by line keeps memory flat, whatever the file size.

```python {output=auto}
import tempfile
from pathlib import Path

def read_lines(path):
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            yield line.rstrip("\n")

def only_errors(lines):
    for line in lines:
        if "ERROR" in line:
            yield line

with tempfile.TemporaryDirectory() as folder:
    log = Path(folder) / "app.log"
    log.write_text("INFO start\nERROR disk full\nINFO ok\nERROR timeout\n", encoding="utf-8")
    for line in only_errors(read_lines(log)):
        print(line)
```

```text {filename="Output"}
ERROR disk full
ERROR timeout
```

### Memory: list against generator

The same numbers take very different space.

```python {output=auto}
import sys

squares_list = [n * n for n in range(100_000)]
squares_gen = (n * n for n in range(100_000))
print(sys.getsizeof(squares_list) > 100_000, sys.getsizeof(squares_gen) < 300)
print(sum(squares_gen) == sum(squares_list))
```

```text {filename="Output"}
True True
True
```

{{< part "ops" "Using generators well" >}}

- **A generator can be read once.** If code needs two passes (for example a total and then a share of that total), store a list, or call the generator function again.
- **Errors appear late.** Bad arguments to a generator function are only noticed at the first `next()`, not at the call. Validate arguments in a normal wrapper function if early errors matter.
- **Close resources.** A generator with `with open(...)` keeps the file open while it is paused. Loop to the end, call `gen.close()`, or use `contextlib.closing`, so the file is released.
- **Do not use a generator when you need length or indexing.** `len(gen)` and `gen[0]` do not work. Use a list in that case.
- **Debug with `list()` on a small input.** To see the items, run `list(islice(gen, 5))` on a sample.
- **`return` ends a generator and gives no item.** In `return x`, the value `x` is not part of the loop: it is only stored in `StopIteration.value`. Use `yield` for every value the loop must see.

| Symptom | Likely cause | First action |
|---|---|---|
| The second loop is empty | The generator is used up | Create a new generator, or use a list |
| `TypeError: object of type 'generator' has no len()` | Generators have no length | Use `sum(1 for _ in gen)` or a list |
| A file stays open | A paused generator holds it | Finish the loop or call `close()` |
| Nothing printed at the call | The body runs only on `next()` | Iterate the generator |

{{< part "impact" "What you can do now" >}}

- Write generator functions with `yield`, and explain when the body runs.
- Process large files and endless sequences with constant memory.
- Combine small generators, and stop endless ones with `islice` or `break`.
- Choose between a list and a generator for a given task.

{{< callout type="exercise" title="Exercise: Chunks and primes" >}}
Write a generator `chunks(items, size)` that yields lists of `size` items from any iterable (the last list may be shorter), and raises `ValueError` if `size` is less than 1. Write a generator `primes()` that yields prime numbers forever (2, 3, 5, 7, ...). Check `list(chunks("abcde", 2))` is `[["a", "b"], ["c", "d"], ["e"]]` and that the first 6 primes are `[2, 3, 5, 7, 11, 13]`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from itertools import islice

def chunks(items, size):
    if size < 1:
        raise ValueError("size must be at least 1")
    batch = []
    for item in items:
        batch.append(item)
        if len(batch) == size:
            yield batch
            batch = []
    if batch:
        yield batch

def primes():
    found = []
    candidate = 2
    while True:
        if all(candidate % p for p in found if p * p <= candidate):
            found.append(candidate)
            yield candidate
        candidate += 1

assert list(chunks("abcde", 2)) == [["a", "b"], ["c", "d"], ["e"]]
assert list(chunks([], 3)) == []
assert list(islice(primes(), 6)) == [2, 3, 5, 7, 11, 13]
try:
    list(chunks([1], 0))
except ValueError:
    pass
else:
    raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="gen1" q="What happens when you call a generator function?" options="It returns a generator object without running the body|It runs the whole body at once|It returns a list of all values" answer="0" explain="The body runs only when you ask for items with next() or a for loop." >}}

{{< quiz id="gen2" q="Which task suits a generator best?" options="Reading a 10 GB log file line by line|Looking up the third item by index|Getting the length of the data" answer="0" explain="A generator makes one item at a time with constant memory. It has no length and no indexing." >}}

**Further reading**

- [Python Tutorial: Generators](https://docs.python.org/3/tutorial/classes.html#generators)
- [Python Glossary: generator](https://docs.python.org/3/glossary.html#term-generator)
- [Python Library: itertools.islice](https://docs.python.org/3/library/itertools.html#itertools.islice)
