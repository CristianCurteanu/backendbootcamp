---
title: "Stack vs Heap"
linkTitle: "Stack vs Heap"
description: "Learn the two main memory regions of a running program, what is stored in each, and how Python's references and objects map onto them."
weight: 1
---

{{< part "concept" "Why two kinds of memory" >}}

A running program uses two main regions of memory.

The **stack** holds the data of **function calls**: parameters, local variables and where to return. Each call adds a **frame**. When the function returns, its frame is removed at once. The stack is **fast** and cleans itself, but it is **small** and its data lives only as long as the call.

The **heap** holds data that must **live longer** or has a size that is only known at run time: big lists, objects, text. You ask for heap memory, and something must **free** it later: you (in C), or a **garbage collector** or reference counter (in Python, Java, Go).

In **Python**, all objects live on the heap. The **names** in a function frame are **references** that point to those objects.

Calls live on the stack; objects with a longer life live on the heap.

```mermaid
flowchart LR
  subgraph Stack["Stack: one frame per call"]
    f1["main frame: x, ref to list"]
    f2["helper frame: n, result"]
  end
  subgraph Heap["Heap: objects"]
    o1["list [1, 2, 3]"]
  end
  f1 -.->|"reference"| o1
```

{{< part "code" "See objects, references and lifetime" >}}

```python {output=auto}
import sys
import weakref

class Session:
    pass

def make_session() -> weakref.ref:
    session = Session()              # the object is on the heap
    print("references inside:", sys.getrefcount(session) - 1)    # the name `session`
    return weakref.ref(session)      # a weak reference does not keep it alive

ref = make_session()                 # the frame is gone: no references remain
print("alive after the call:", ref() is not None)

kept = Session()
probe = weakref.ref(kept)
alias = kept                         # a second name for the same object
del kept
print("alive with one name left:", probe() is not None)
del alias
print("alive with no names left:", probe() is not None)

numbers = list(range(1000))
print("list object is small, items add up:", sys.getsizeof(numbers) < 10_000)
```

```text {filename="Output"}
references inside: 1
alive after the call: False
alive with one name left: True
alive with no names left: False
list object is small, items add up: True
```

- A **reference count** is the number of names that point to an object. When it reaches zero, CPython frees the object at once.
- `make_session` has a local name `session`. When the function returns, the frame is removed, the count drops to zero, and the object is freed.
- A **weak reference** lets you check if an object is still alive without keeping it alive.

{{< part "ops" "What this means in running programs" >}}

- **Stack overflow:** too many nested calls fill the stack. In Python this appears as `RecursionError`, and in C as a crash.
- **Heap growth:** the heap grows as you create objects, and shrinks only when objects are freed. A reference that is kept by accident (in a global list, a cache) keeps the object alive.
- **Allocation costs time.** Creating millions of tiny objects is slower than using a compact type such as `array` or NumPy.
- **Language differences:** in C, `int x;` in a function lives on the stack and `malloc` gives heap memory. In Python, `x = 5` makes a name in the frame that points to an `int` object.

```python {output=auto}
import sys

def recurse(n: int) -> int:
    return recurse(n + 1)

try:
    recurse(0)
except RecursionError:
    print("the call stack is full at about", sys.getrecursionlimit(), "frames")

a = [1, 2, 3]
b = a                          # same object, two names
print(a is b, sys.getrefcount(a) - 1 >= 2)
```

```text {filename="Output"}
the call stack is full at about 1000 frames
True True
```

| Symptom | Likely cause | First action |
|---|---|---|
| `RecursionError` | Call stack full | Check the base case, or use a loop |
| Memory does not shrink after work ends | Something still references the objects | Find the reference: a global, a cache, a listener |
| Program is slow with millions of small objects | Allocation and pointer overhead | Use `array`, NumPy, or fewer objects |

{{< part "impact" "What you can do now" >}}

- Explain what the stack and the heap store, and which one grows with recursion and which one with objects.
- Describe how a Python object is freed when its last reference goes away.
- Use a weak reference to test object lifetime.

{{< callout type="exercise" title="Exercise: Prove that an object is freed" >}}
Write `freed_after_last_reference()`. Create an instance of a small class, create a weak reference to it, make a **second name** for the object, delete the first name, check that the object is **still alive**, delete the second name, and check that it is **freed**. Return `(alive_after_first_delete, alive_after_second_delete)`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import weakref

class Thing:
    pass

def freed_after_last_reference() -> tuple[bool, bool]:
    first = Thing()
    probe = weakref.ref(first)
    second = first
    del first
    alive_after_first_delete = probe() is not None
    del second
    alive_after_second_delete = probe() is not None
    return alive_after_first_delete, alive_after_second_delete

assert freed_after_last_reference() == (True, False)
```

</details>

{{< quiz id="sh1" q="Where do Python objects live?" options="On the heap|On the stack|In the CPU" answer="1" explain="All Python objects are on the heap. The stack frames hold names that refer to them." >}}

**Further reading**

- [Python Language Reference: Data model](https://docs.python.org/3/reference/datamodel.html)
- [Python Library: sys, getrefcount and getsizeof](https://docs.python.org/3/library/sys.html#sys.getrefcount)
- [Python Library: weakref](https://docs.python.org/3/library/weakref.html)
