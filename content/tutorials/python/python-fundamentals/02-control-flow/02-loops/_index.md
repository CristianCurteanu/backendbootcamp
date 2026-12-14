---
title: "Loops"
linkTitle: "Loops"
description: "Learn how for and while loops repeat work, how to loop over data with range, enumerate and zip, and how to avoid infinite loops and slow nested loops."
weight: 2
---

{{< part "concept" "Why loops matter" >}}

Computers are good at doing the same thing many times. A **loop** repeats a block of code. You use it to process every row of a file, every item in an order, or every request in a queue.

Python has two loops:
- **`for`** goes through the items of any **iterable** (a list, a string, a file, a `range`). You use it when you know what to loop over.
- **`while`** repeats **as long as a condition is true**. You use it when you do not know how many times, for example: until the user answers correctly, or until a queue is empty.

Useful helpers:
- `range(n)` gives `0 ... n-1`. `enumerate(items)` gives `(index, item)` pairs. `zip(a, b)` walks two sequences together.
- A **comprehension** builds a list in one line: `[x * x for x in numbers if x > 0]`. It is a loop and a filter in one expression.

A `while` loop needs something inside it that **eventually makes the condition false**. If nothing does, the loop runs forever.

A loop repeats its body until the condition fails or the items run out.

```mermaid
flowchart TD
  S["Start"] --> C{"More items or condition true?"}
  C -->|yes| B["Run the loop body"] --> C
  C -->|no| E["Leave the loop"]
```

{{< part "code" "for, while and comprehensions" >}}

```python {output=auto}
total = 0
for price in [4.5, 10.0, 2.25]:
    total += price
print("total:", total)

for index, name in enumerate(["ann", "bob", "cy"], start=1):
    print(index, name)

names = ["ann", "bob", "cy"]
scores = [90, 72, 85]
for name, score in zip(names, scores):
    print(f"{name}: {score}")

for number in range(10, 0, -3):               # start, stop (not included), step
    print(number, end=" ")
print()

attempts = 0
balance = 100
while balance < 160:                          # unknown number of rounds
    balance = balance * 1.2
    attempts += 1
print("rounds:", attempts, "balance:", round(balance, 2))

squares = [n * n for n in range(1, 8) if n % 2 == 1]
lengths = {name: len(name) for name in names}
print(squares, lengths)
```

```text {filename="Output"}
total: 16.75
1 ann
2 bob
3 cy
ann: 90
bob: 72
cy: 85
10 7 4 1 
rounds: 3 balance: 172.8
[1, 9, 25, 49] {'ann': 3, 'bob': 3, 'cy': 2}
```

Nested loops multiply the work. For each outer item, the whole inner loop runs again:

```python {output=auto}
users = ["ann", "bob", "cy"]
pairs = []
steps = 0
for first in users:
    for second in users:
        steps += 1
        if first < second:
            pairs.append((first, second))
print(pairs)
print("inner steps:", steps)          # 3 * 3 = 9: it grows as n * n
```

```text {filename="Output"}
[('ann', 'bob'), ('ann', 'cy'), ('bob', 'cy')]
inner steps: 9
```

{{< part "ops" "Loops in real programs" >}}

- **Infinite loops.** `while True:` is normal when there is a `break` inside. A `while` with a condition that never changes stops the whole program, so always know what ends the loop. For network or job loops, add a **maximum number of attempts** and a **time-out**.
- **Do not change a list while you loop over it.** Removing items skips elements. Build a new list (`[x for x in items if keep(x)]`), or loop over a copy.
- **Cost grows with nesting.** One loop over `n` items does `n` steps. A loop inside a loop does `n × n`. For 10,000 items that is 100 million steps. Often a `set` or `dict` lookup replaces the inner loop.
- **Large data.** Do not load a million lines into a list if you only need one at a time. Loop over the **file object** (`for line in file:`) or use a generator, so memory stays small.
- **Use the right tool.** `sum(...)`, `max(...)`, `any(...)` and `all(...)` replace many manual loops and are clearer. Do not write `for i in range(len(items)):` when `for item in items:` or `enumerate` works.
- **Comprehensions for clarity, not for cleverness.** If a comprehension needs more than one condition and a nested loop, write a normal loop.

| Symptom | Likely cause | First action |
|---|---|---|
| The program never finishes | A `while` condition that never becomes false | Print the loop variable, add a limit |
| Items are skipped when removing | The list changed during iteration | Build a new list instead |
| A job is slow with large input | A loop inside a loop | Replace the inner loop with a `set` or `dict` |

{{< part "impact" "What you can do now" >}}

- Choose between `for` and `while`, and use `range`, `enumerate`, `zip` and comprehensions.
- Recognise when nested loops will be slow, and when a loop can run out of control.
- Process large data one item at a time.

{{< callout type="exercise" title="Exercise: Paginate items" >}}
Write `paginate(items, page_size)` that returns a list of pages, where each page is a list of at most `page_size` items. For example, 7 items with a page size of 3 give pages of 3, 3 and 1 items. Raise `ValueError` if `page_size` is less than 1. Use a loop with `range(start, stop, step)`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def paginate(items: list, page_size: int) -> list[list]:
    if page_size < 1:
        raise ValueError("page_size must be at least 1")
    pages = []
    for start in range(0, len(items), page_size):
        pages.append(items[start:start + page_size])
    return pages

assert paginate([1, 2, 3, 4, 5, 6, 7], 3) == [[1, 2, 3], [4, 5, 6], [7]]
assert paginate([], 5) == []
assert paginate(["a"], 10) == [["a"]]
assert [len(p) for p in paginate(list(range(100)), 25)] == [25, 25, 25, 25]
try:
    paginate([1], 0)
except ValueError:
    print("bad page size rejected")
else:
    raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="loop1" q="When do you choose a while loop over a for loop?" options="When you do not know in advance how many repeats are needed|When you have a list|When you want faster code" answer="0" explain="A while loop repeats until a condition changes, so it fits an unknown number of repeats." >}}

**Further reading**

- [Python Tutorial: for statements](https://docs.python.org/3/tutorial/controlflow.html#for-statements)
- [Python Tutorial: Looping techniques](https://docs.python.org/3/tutorial/datastructures.html#looping-techniques)
- [Python Library: itertools](https://docs.python.org/3/library/itertools.html)
