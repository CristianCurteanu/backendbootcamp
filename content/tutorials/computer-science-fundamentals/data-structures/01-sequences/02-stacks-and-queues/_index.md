---
title: "Stacks and Queues"
linkTitle: "Stacks and Queues"
description: "Learn last-in first-out stacks and first-in first-out queues, where they appear in real systems, and which Python types implement them well."
weight: 2
---

{{< part "concept" "Why restrict how you access data" >}}

A **stack** and a **queue** are sequences with **strict rules** about where you add and remove items. The rules make them simple, fast and easy to reason about.

- A **stack** is **last-in, first-out (LIFO)**. Like a pile of plates: you add and remove at the top. Uses: undo history, the call stack of function calls, checking nested brackets.
- A **queue** is **first-in, first-out (FIFO)**. Like a line at a shop: you join at the back and leave from the front. Uses: job queues, request handling, breadth-first search.

Main operations: stack `push` and `pop`; queue `enqueue` and `dequeue`. Each should be `O(1)`.

A stack removes the newest item; a queue removes the oldest.

```mermaid
flowchart LR
  subgraph Stack["Stack: last in, first out"]
    direction TB
    s1["push 3 (top)"] --- s2["push 2"] --- s3["push 1"]
  end
  subgraph Queue["Queue: first in, first out"]
    direction LR
    q1["enqueue 1 (front)"] --> q2["enqueue 2"] --> q3["enqueue 3 (back)"]
  end
```

{{< part "code" "A stack and a queue in Python" >}}

```python {output=auto}
from collections import deque

stack: list[str] = []
stack.append("open file")
stack.append("edit")
stack.append("delete line")
print(stack.pop(), "<- undo the last action")
print(stack)

queue: deque[str] = deque()
queue.append("job-1")
queue.append("job-2")
queue.append("job-3")
print(queue.popleft(), "<- first in, first out")
print(list(queue))
```

```text {filename="Output"}
delete line <- undo the last action
['open file', 'edit']
job-1 <- first in, first out
['job-2', 'job-3']
```

A stack solves "are the brackets balanced?":

```python {output=auto}
def is_balanced(text: str) -> bool:
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[str] = []
    for char in text:
        if char in "([{":
            stack.append(char)
        elif char in pairs:
            if not stack or stack.pop() != pairs[char]:
                return False
    return not stack

print(is_balanced("f(a[1], {x: 2})"), is_balanced("(]"), is_balanced("(("))
```

```text {filename="Output"}
True False False
```

- Use a **list** as a stack: `append` and `pop` at the end are `O(1)`.
- Use **`collections.deque`** as a queue: `append` and `popleft` are `O(1)`.

{{< part "ops" "What goes wrong" >}}

- **Do not use `list.pop(0)` as a queue.** It moves every item, so it is `O(n)`.
- **Popping an empty stack or queue raises `IndexError`.** Check first, or handle the error.
- **Unbounded queues use all memory** when the producer is faster than the consumer. Set `maxlen` or a size limit.
- For **threads**, use `queue.Queue`. It has locks built in. `deque` is fast but you must still be careful when several threads change it.

```python {output=auto}
from collections import deque

recent = deque(maxlen=3)          # a bounded queue: keeps only the last 3
for number in range(1, 6):
    recent.append(number)
print(list(recent))

try:
    [].pop()
except IndexError as error:
    print("IndexError:", error)
```

```text {filename="Output"}
[3, 4, 5]
IndexError: pop from empty list
```

| Symptom | Likely cause | First action |
|---|---|---|
| Queue processing slows down as the queue grows | `list.pop(0)` | Switch to `deque.popleft()` |
| Memory keeps growing | Queue with no limit | Add `maxlen` or back-pressure |
| `IndexError: pop from empty` | Missing check | Test `if stack:` before `pop()` |

{{< part "impact" "What you can do now" >}}

- Choose a stack or a queue from the order in which work must be done.
- Use `list` as a stack and `deque` as a queue with `O(1)` operations.
- Check nested structures with a stack.

{{< callout type="exercise" title="Exercise: Evaluate a postfix expression" >}}
In postfix notation, `3 4 + 2 *` means `(3 + 4) * 2`. Write `eval_postfix(text)`. Split the text on spaces. Numbers go on a stack. An operator (`+ - * /`) pops two numbers, calculates, and pushes the result. Return the final number. Raise `ValueError` if there are too few operands.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def eval_postfix(text: str) -> float:
    stack: list[float] = []
    for token in text.split():
        if token in "+-*/":
            if len(stack) < 2:
                raise ValueError("not enough operands")
            right, left = stack.pop(), stack.pop()
            stack.append({"+": left + right, "-": left - right, "*": left * right, "/": left / right}[token])
        else:
            stack.append(float(token))
    if len(stack) != 1:
        raise ValueError("bad expression")
    return stack[0]

assert eval_postfix("3 4 + 2 *") == 14
assert eval_postfix("10 2 8 * + 3 -") == 23
assert eval_postfix("9 3 /") == 3
try:
    eval_postfix("1 +")
except ValueError:
    pass
else:
    raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="stq1" q="Which structure removes the item that was added most recently?" options="Queue|Stack|Both" answer="2" explain="A stack is last-in, first-out." >}}

**Further reading**

- [Python Tutorial: Using Lists as Stacks](https://docs.python.org/3/tutorial/datastructures.html#using-lists-as-stacks)
- [Python Library: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque)
- [Python Library: queue](https://docs.python.org/3/library/queue.html)
