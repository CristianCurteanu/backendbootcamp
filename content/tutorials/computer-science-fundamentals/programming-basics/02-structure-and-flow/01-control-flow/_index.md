---
title: "Control Flow"
linkTitle: "Control Flow"
description: "Learn how programs choose between paths with conditionals, repeat work with loops, and match shapes of data with pattern matching."
weight: 1
---

{{< part "concept" "Why programs need flow control" >}}

Without **control flow**, a program runs the same lines in the same order every time. Real programs must **decide** ("is the password correct?") and **repeat** ("check every item in the order").

Three tools do this. **Conditionals** (`if`) choose a path. **Loops** (`for`, `while`) repeat code. **Pattern matching** (`match`) chooses a path by the *shape* of a value.

Use the simplest tool that fits. A `for` loop over a list is clearer than a `while` loop with a counter.

A program picks a path with conditions and repeats with loops.

```mermaid
flowchart TD
  S["start"] --> C{"condition?"}
  C -->|"true"| T["do work"]
  T --> L{"more items?"}
  L -->|"yes"| T
  L -->|"no"| E["end"]
  C -->|"false"| E
```

{{< part "code" "Conditionals, loops and match" >}}

```python {output=auto}
def describe(temperature: int) -> str:
    if temperature < 0:
        return "freezing"
    elif temperature < 20:
        return "cool"
    else:
        return "warm"

print([describe(t) for t in (-5, 10, 30)])

total = 0
for price in [4.5, 10, 2.5]:
    total += price
print(total)

attempts = 0
while attempts < 3:
    attempts += 1
    if attempts == 2:
        continue                      # skip the rest of this round
    print("attempt", attempts)

for number in [3, 8, 12]:
    if number % 2 == 0:
        print("first even:", number)
        break
else:
    print("no even number")           # runs only if break did not happen
```

```text {filename="Output"}
['freezing', 'cool', 'warm']
17.0
attempt 1
attempt 3
first even: 8
```

- `elif` means "else if". Only the **first** true branch runs.
- `for item in sequence` visits each item. `while condition` repeats while it is true.
- `break` leaves the loop. `continue` jumps to the next round. `for ... else` runs when the loop ended without `break`.

Pattern matching (Python 3.10+) selects by shape:

```python {output=auto}
def handle(event: dict) -> str:
    match event:
        case {"type": "click", "x": x, "y": y}:
            return f"click at {x},{y}"
        case {"type": "key", "key": "q" | "Q"}:
            return "quit"
        case {"type": "key", "key": key}:
            return f"key {key}"
        case _:
            return "unknown event"

print(handle({"type": "click", "x": 3, "y": 9}))
print(handle({"type": "key", "key": "Q"}))
print(handle({"type": "scroll"}))
```

```text {filename="Output"}
click at 3,9
quit
unknown event
```

{{< part "ops" "How control flow fails in practice" >}}

- **Infinite loops:** a `while` loop whose condition never becomes false. Make sure something inside the loop changes the condition, and add a maximum count in code that waits for outside events.
- **Changing a list while looping over it** skips items. Loop over a copy, or build a new list.
- **Off-by-one errors:** `range(5)` gives `0` to `4`. Print the first and last values when a loop is wrong.
- **Missing default case:** a `match` with no `case _` silently does nothing for unknown data.

```python {output=auto}
items = [2, 4, 6, 8, 1]
for item in items:
    if item % 2 == 0:
        items.remove(item)
print(items)                          # 4 and 8 are still there: items were skipped

items = [2, 4, 6, 8, 1]
print([item for item in items if item % 2 != 0])
print(list(range(5)), list(range(1, 4)))
```

```text {filename="Output"}
[4, 8, 1]
[1]
[0, 1, 2, 3, 4] [1, 2, 3]
```

| Symptom | Likely cause | First action |
|---|---|---|
| Program never ends | The loop condition never changes | Print the condition each round, add a limit |
| Some items skipped | List changed during the loop | Build a new list instead |
| Last item missing | Off by one in `range` | Print `range(...)` first |

{{< part "impact" "What you can do now" >}}

- Choose between `if`, `for`, `while` and `match` for a given task.
- Stop loops early with `break` and skip rounds with `continue`.
- Write a `match` that handles known shapes and has a safe default.

{{< callout type="exercise" title="Exercise: Classify HTTP status codes with match" >}}
Write `classify(status)`. Return `"ok"` for 200, `"redirect"` for 301 and 302, `"client error"` for any 400 to 499, `"server error"` for 500 to 599, and `"unknown"` for everything else. Use `match`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def classify(status: int) -> str:
    match status:
        case 200:
            return "ok"
        case 301 | 302:
            return "redirect"
        case code if 400 <= code <= 499:
            return "client error"
        case code if 500 <= code <= 599:
            return "server error"
        case _:
            return "unknown"

assert [classify(s) for s in (200, 301, 302, 404, 503, 100)] == [
    "ok", "redirect", "redirect", "client error", "server error", "unknown",
]
```

</details>

{{< quiz id="cf1" q="When does the else block of a for loop run?" options="After every round|When the loop ends without break|Only when the list is empty" answer="2" explain="The else block runs if the loop finished normally, without hitting break." >}}

**Further reading**

- [Python Tutorial: More Control Flow Tools](https://docs.python.org/3/tutorial/controlflow.html)
- [PEP 636: Structural Pattern Matching Tutorial](https://peps.python.org/pep-0636/)
- [Python Language Reference: Compound statements](https://docs.python.org/3/reference/compound_stmts.html)
