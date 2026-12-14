---
title: "Call Stacks"
linkTitle: "Call Stacks"
description: "Learn how each function call gets a frame, how a traceback is the call stack on paper, and how to avoid stack overflow with loops and explicit stacks."
weight: 2
---

{{< part "concept" "Why you must understand the call stack" >}}

When a function calls another function, the computer must remember **where to come back to**, and the **local variables** of the first function. It stores them in a **frame** and puts the frame on top of the **call stack**.

When the called function returns, its frame is removed, and the caller continues. This is a **stack**: the last call to start is the first to finish.

The call stack explains three everyday things: how **recursion** works, what a **traceback** shows, and why very deep recursion fails.

Frames are pushed on a call and popped on return.

```mermaid
sequenceDiagram
  participant M as main
  participant A as a
  participant B as b
  M->>A: call a()
  A->>B: call b()
  B-->>A: return
  A-->>M: return
```

{{< part "code" "Watch the stack grow and shrink" >}}

```python {output=auto}
import traceback

def level_three() -> list[str]:
    return [frame.name for frame in traceback.extract_stack()]

def level_two() -> list[str]:
    return level_three()

def level_one() -> list[str]:
    return level_two()

print(level_one())               # the stack at the deepest point, oldest call first

def depth_probe(n: int) -> int:
    if n == 0:
        return len(traceback.extract_stack())
    return depth_probe(n - 1)

base = depth_probe(0)
print(depth_probe(10) - base)    # ten more frames than the base case
```

```text {filename="Output"}
['<module>', 'level_one', 'level_two', 'level_three']
10
```

- The list ends with `level_three`: the call that is running now. Before it come its callers.
- Each recursive call adds **one frame**. `depth_probe(10)` is ten frames deeper than `depth_probe(0)`.

A **traceback** is the call stack at the moment of an error:

```python {output=auto}
import traceback

def parse(text: str) -> int:
    return int(text)

def load(text: str) -> int:
    return parse(text)

try:
    load("x")
except ValueError as error:
    frames = traceback.extract_tb(error.__traceback__)
    print([frame.name for frame in frames])
```

```text {filename="Output"}
['<module>', 'load', 'parse']
```

{{< part "ops" "Deep stacks and how to avoid them" >}}

- Python stops at a **recursion limit** (about 1000 frames) to protect itself. Past it, you get `RecursionError`.
- **Read tracebacks from the bottom.** The last line is the error. The line above is where it happened, and the lines above that are the callers.
- **Replace deep recursion with a loop and your own stack** (a list). Your own stack lives on the heap, so it can be as large as memory allows.
- Threads have their own stacks. A very small thread stack makes deep recursion fail earlier.

```python {output=auto}
def sum_to_recursive(n: int) -> int:
    return 0 if n == 0 else n + sum_to_recursive(n - 1)

def sum_to_iterative(n: int) -> int:
    stack = list(range(1, n + 1))       # our own stack lives on the heap
    total = 0
    while stack:
        total += stack.pop()
    return total

try:
    sum_to_recursive(50_000)
except RecursionError:
    print("recursive version: RecursionError")
print("iterative version:", sum_to_iterative(50_000))
```

```text {filename="Output"}
recursive version: RecursionError
iterative version: 1250025000
```

| Symptom | Likely cause | First action |
|---|---|---|
| `RecursionError` on large input | Recursion depth grows with the input | Use a loop, or an explicit stack |
| Traceback is very long | Deep or runaway recursion | Look at the first and the last frames |
| A crash with no Python traceback | Stack overflow inside C code | Check native extensions and thread stack size |

{{< part "impact" "What you can do now" >}}

- Explain what a frame is, and how the call stack changes during a call.
- Read a traceback as a picture of the call stack.
- Convert deep recursion into a loop that uses an explicit stack.

{{< callout type="exercise" title="Exercise: Turn recursive tree depth into a loop" >}}
This function finds the depth of a nested dict, using recursion. Rewrite it as `depth_iterative(tree)` using an explicit stack, so that it works for a structure nested 50,000 levels deep.
```python
def depth(tree):
    if not isinstance(tree, dict) or not tree:
        return 1
    return 1 + max(depth(child) for child in tree.values())
```
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def depth_iterative(tree) -> int:
    best = 0
    stack = [(tree, 1)]
    while stack:
        node, level = stack.pop()
        best = max(best, level)
        if isinstance(node, dict):
            for child in node.values():
                stack.append((child, level + 1))
    return best

assert depth_iterative({}) == 1
assert depth_iterative({"a": {"b": {}}, "c": {}}) == 3

deep: dict = {}
for _ in range(50_000):
    deep = {"next": deep}
assert depth_iterative(deep) == 50_001
```

</details>

{{< quiz id="cs1" q="Where does a traceback show the error itself?" options="At the last line|At the first line|Nowhere" answer="1" explain="The last line names the error. The lines above show the calls that led to it." >}}

**Further reading**

- [Python Library: traceback](https://docs.python.org/3/library/traceback.html)
- [Python Library: inspect, frames and the stack](https://docs.python.org/3/library/inspect.html#the-interpreter-stack)
- [Python Library: sys.setrecursionlimit](https://docs.python.org/3/library/sys.html#sys.setrecursionlimit)
