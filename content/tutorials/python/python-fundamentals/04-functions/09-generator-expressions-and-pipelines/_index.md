---
title: "Generator Expressions and Pipelines"
linkTitle: "Generator Expressions and Pipelines"
description: "Use generator expressions and itertools to build lazy data pipelines that filter, transform, group and batch large data with constant memory."
weight: 9
---

{{< part "concept" "Lazy one-liners and pipelines" >}}

A **generator expression** is a comprehension in parentheses: `(n * n for n in numbers)`. It looks like a list comprehension, but it builds **no list**. It makes a generator that computes one item at a time.

When a generator expression is the **only argument** of a function, the extra parentheses can go: `sum(n * n for n in numbers)`.

Chain several lazy steps and you get a **pipeline**: read, filter, transform, summarize. Each item flows through all steps before the next item is read, so memory stays small, and work stops as soon as the consumer stops (for example `any()` ends at the first match).

The `itertools` module in the standard library gives you ready-made lazy building blocks: `islice` (take a part), `chain` (join), `groupby` (group sorted items), `takewhile`, `batched` (Python 3.12+), and more.

Rule of thumb:
- Need to loop **once**, or feed a function like `sum`, `max`, `any`, `join`? Use a **generator expression**.
- Need to loop **many times**, index, or know the length? Use a **list**.

```mermaid
flowchart LR
  S["source (file, range)"] --> F["filter"] --> T["transform"] --> A["aggregate (sum, max, list)"]
```

{{< part "code" "Build a pipeline step by step" >}}

### Generator expression or list comprehension

The brackets decide: `[...]` builds a list now, `(...)` builds a generator that works later.

```python {output=auto}
numbers = range(1, 6)
as_list = [n * n for n in numbers]
as_gen = (n * n for n in numbers)
print(as_list, type(as_gen).__name__)
print(sum(n * n for n in numbers), max(len(w) for w in ["a", "abc", "ab"]))
print(next(as_gen), next(as_gen), list(as_gen))
```

```text {filename="Output"}
[1, 4, 9, 16, 25] generator
55 3
1 4 [9, 16, 25]
```

### Lazy search: stop at the first match

`any`, `all` and `next` stop early, so a generator avoids needless work.

```python {output=auto}
checked = []

def is_big(n):
    checked.append(n)
    return n > 3

print(any(is_big(n) for n in range(10)), checked)
checked.clear()
print(all(is_big(n) for n in range(10)), checked)

first_long = next((w for w in ["a", "to", "tree", "forest"] if len(w) > 3), None)
print(first_long)
```

```text {filename="Output"}
True [0, 1, 2, 3, 4]
False [0]
tree
```

### A pipeline of small generators

Each step is a generator that takes an iterable. The steps run together, one line at a time.

```python {output=auto}
sample = """name,amount
ann,10
bob,x
cy,25
dee,-5
eli,40
"""

def parse(lines):
    for line in lines:
        name, _, amount = line.partition(",")
        yield name, amount

def valid(rows):
    for name, amount in rows:
        try:
            value = int(amount)
        except ValueError:
            continue
        if value > 0:
            yield name, value

rows = valid(parse(sample.splitlines()[1:]))
print(list(rows))
total = sum(value for _, value in valid(parse(sample.splitlines()[1:])))
print(total)
```

```text {filename="Output"}
[('ann', 10), ('cy', 25), ('eli', 40)]
75
```

### Group, batch and join with itertools

`groupby` needs sorted input, `batched` makes fixed-size groups, and `chain` joins iterables without copying.

```python {output=auto}
from itertools import chain, groupby, islice, takewhile

words = ["apple", "avocado", "banana", "blueberry", "cherry"]
for letter, group in groupby(words, key=lambda w: w[0]):
    print(letter, list(group))

print(list(chain([1, 2], (3, 4), range(5, 7))))
print(list(takewhile(lambda n: n < 4, range(10))))
print(list(islice(range(100), 2, 8, 2)))

from itertools import batched          # Python 3.12 and later
print(list(batched("abcdefg", 3)))
```

```text {filename="Output"}
a ['apple', 'avocado']
b ['banana', 'blueberry']
c ['cherry']
[1, 2, 3, 4, 5, 6]
[0, 1, 2, 3]
[2, 4, 6]
[('a', 'b', 'c'), ('d', 'e', 'f'), ('g',)]
```

### Count items without a list

When you only need a count or a total, do not build a list first.

```python {output=auto}
from collections import Counter

text = "to be or not to be"
print(sum(1 for word in text.split() if word == "be"))
print(Counter(word for word in text.split()).most_common(2))
print(",".join(str(n) for n in range(5)))
```

```text {filename="Output"}
2
[('to', 2), ('be', 2)]
0,1,2,3,4
```

{{< part "ops" "Pipelines in real programs" >}}

- **One pass only.** Every step in a pipeline is a generator, so the pipeline can be read once. To run it again, build it again, usually by calling a function that returns the pipeline.
- **Errors surface at the end.** A bad row raises when the consumer reaches it, possibly far from where the pipeline was built. Handle bad rows inside a step (`try`/`except` and `continue`), as `valid` does above, and count what you skip.
- **Keep each step small and named.** A function per step is easy to test with a short list, because every step takes any iterable.
- **`groupby` needs sorted input.** It groups only **neighbouring** equal keys. Sort first, or use a dictionary or `Counter` instead. Also read each group before moving to the next, because groups share the underlying iterator.
- **`itertools.batched` needs Python 3.12 or later.** On an older version, write a small `chunks` generator.
- **Do not wrap huge generators in `list()` by habit.** That brings back the memory use you wanted to avoid.
- **Prefer a plain loop when the expression grows.** Two `for` clauses and an `if` in one expression is the limit. Beyond that, a named generator function reads better.

| Symptom | Likely cause | First action |
|---|---|---|
| The pipeline result is empty the second time | The generator was used up | Call the function that builds it again |
| `groupby` gives many small groups | The input is not sorted by the key | `sorted(items, key=...)` first |
| `ImportError: cannot import name 'batched'` | Python older than 3.12 | Write a `chunks` generator |
| Memory grows during the run | A step builds a list | Make the step a generator |

{{< part "impact" "What you can do now" >}}

- Choose between a list comprehension and a generator expression.
- Build a pipeline of small, testable generator steps.
- Use `itertools` to take, join, group and batch items lazily.
- Stop work early with `any`, `all` and `next`.

{{< callout type="exercise" title="Exercise: A log summary pipeline" >}}
You get an iterable of log lines such as `"2024-05-01 ERROR db timeout"`. Write `errors_by_day(lines)` as a pipeline that ignores lines that are not `ERROR` lines and returns a dictionary that maps each date to the number of its errors. Write it so that it reads the lines only once and builds no list of lines. Check it on a short list that contains `INFO` lines and two days.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from collections import Counter

def parse(lines):
    for line in lines:
        parts = line.split(maxsplit=2)
        if len(parts) >= 2:
            yield parts[0], parts[1]

def errors_by_day(lines):
    errors = (day for day, level in parse(lines) if level == "ERROR")
    return dict(Counter(errors))

lines = iter([
    "2024-05-01 ERROR db timeout",
    "2024-05-01 INFO started",
    "2024-05-02 ERROR disk full",
    "2024-05-01 ERROR retry failed",
    "bad",
])
assert errors_by_day(lines) == {"2024-05-01": 2, "2024-05-02": 1}
assert errors_by_day([]) == {}
```

</details>

{{< quiz id="gx1" q="What is the difference between [n for n in data] and (n for n in data)?" options="The first builds a list now, the second makes a lazy generator|They are the same|The second is faster to read twice" answer="0" explain="Square brackets build the whole list in memory. Parentheses make a generator that computes one item at a time, and it can be read once." >}}

{{< quiz id="gx2" q="What must you do before using itertools.groupby on a list of records?" options="Sort it by the grouping key|Convert it to a set|Reverse it" answer="0" explain="groupby groups only neighbouring items with equal keys, so unsorted input gives several small groups for the same key." >}}

**Further reading**

- [Python Reference: Generator expressions](https://docs.python.org/3/reference/expressions.html#generator-expressions)
- [Python Library: itertools](https://docs.python.org/3/library/itertools.html)
- [Python HOWTO: Functional programming](https://docs.python.org/3/howto/functional.html)
