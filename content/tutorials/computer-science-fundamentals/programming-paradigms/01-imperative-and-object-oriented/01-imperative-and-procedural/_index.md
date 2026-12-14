---
title: "Imperative and Procedural Programming"
linkTitle: "Imperative and Procedural Programming"
description: "Learn the style of programs as ordered steps that change state, and how procedures split those steps into named, reusable pieces."
weight: 1
---

{{< part "concept" "Why this style comes first" >}}

**Imperative programming** tells the computer *how* to do something: do this, then that, and change these variables on the way. It matches how a processor works: it runs one instruction after another and changes memory.

**Procedural programming** is imperative programming with **procedures** (functions) that group steps under a name. Instead of one long list of steps, you have small named parts that call each other.

Most beginner code, shell scripts and many backend jobs use this style. It is simple and direct. It gets hard to maintain when the steps share a lot of changing data.

Procedural code is a sequence of steps that change state.

```mermaid
flowchart LR
  A["total = 0"] --> B["for each item: total += price"] --> C["return total"]
```

{{< part "code" "The same task, as one script and as procedures" >}}

Task: read lines like `food,12.50`, and print the total for each category.

```python {output=auto}
lines = ["food,12.50", "travel,40", "food,7.5", "travel,10.25"]

totals = {}
for line in lines:
    category, amount = line.split(",")
    if category not in totals:
        totals[category] = 0.0
    totals[category] += float(amount)

for category in sorted(totals):
    print(category, totals[category])
```

```text {filename="Output"}
food 20.0
travel 50.25
```

This is **imperative**: variables change step by step. Now split it into **procedures**, each with one job:

```python {output=auto}
def parse_line(line: str) -> tuple[str, float]:
    category, amount = line.split(",")
    return category, float(amount)

def total_by_category(lines: list[str]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for line in lines:
        category, amount = parse_line(line)
        totals[category] = totals.get(category, 0.0) + amount
    return totals

def report(totals: dict[str, float]) -> None:
    for category in sorted(totals):
        print(category, totals[category])

report(total_by_category(["food,12.50", "travel,40", "food,7.5", "travel,10.25"]))
```

```text {filename="Output"}
food 20.0
travel 50.25
```

- The output is the same. The structure is better: you can test `parse_line` alone and reuse it.
- `total_by_category` takes its data as a parameter and **returns** a result. It does not touch global variables.

{{< part "ops" "How this style behaves in real programs" >}}

The risk is **shared mutable state**: when many steps change the same variables, you cannot tell which step caused a wrong value.

```python {output=auto}
counter = 0

def add_order() -> None:
    global counter
    counter += 1

def reset() -> None:
    global counter
    counter = 0

add_order(); add_order()
reset()                       # somewhere else in a big program
add_order()
print(counter)                # 1: the earlier orders are lost
```

```text {filename="Output"}
1
```

| Symptom | Likely cause | First action |
|---|---|---|
| A value is wrong and you do not know who changed it | Many functions change a global variable | Pass data in as arguments and return results |
| A function gives different answers for the same input | It reads hidden state | Make the state an explicit parameter |
| A long script is hard to test | No procedures | Extract steps with one job each |

When you debug, print the variable **before and after** each step. The first step where it becomes wrong is the cause.

{{< part "impact" "What you can do now" >}}

- Write a task as ordered steps, then split it into procedures with one job each.
- Spot hidden shared state, and replace it with parameters and return values.
- Explain why this style is easy to start and hard to scale.

{{< callout type="exercise" title="Exercise: Refactor a script into procedures" >}}
This script counts words in a text. Rewrite it as two procedures: `words(text)` returns the lowercase words without punctuation `.,!?`, and `count_words(text)` returns a `dict` with the number of each word. Do not use global variables.
```python
text = "Hello, hello world! World of code."
counts = {}
for raw in text.split():
    word = raw.strip(".,!?").lower()
    counts[word] = counts.get(word, 0) + 1
```
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def words(text: str) -> list[str]:
    return [raw.strip(".,!?").lower() for raw in text.split()]

def count_words(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for word in words(text):
        counts[word] = counts.get(word, 0) + 1
    return counts

assert words("Hello, hello world!") == ["hello", "hello", "world"]
assert count_words("Hello, hello world! World of code.") == {"hello": 2, "world": 2, "of": 1, "code": 1}
```

</details>

{{< quiz id="imp1" q="What is the main risk of shared mutable state?" options="It is slow|You cannot tell which step changed a value|It needs more memory" answer="2" explain="When many steps change the same variable, finding the cause of a wrong value is hard." >}}

**Further reading**

- [Python Tutorial: Defining Functions](https://docs.python.org/3/tutorial/controlflow.html#defining-functions)
- [Wikipedia: Imperative programming](https://en.wikipedia.org/wiki/Imperative_programming)
- [Wikipedia: Procedural programming](https://en.wikipedia.org/wiki/Procedural_programming)
