---
title: "Pointers vs References"
linkTitle: "Pointers vs References"
description: "Learn the difference between a raw memory address and a safe reference, how Python names point to objects, and what that means for functions and copies."
weight: 1
---

{{< part "concept" "Why this difference matters" >}}

A **pointer** is a variable that stores a **memory address**. In C and C++, you can read the address, do arithmetic on it, and use it to read or change memory. This is powerful, and also the source of many serious bugs and security problems.

A **reference** is a safer idea: it **refers to** an object, and the language manages it. You cannot do arithmetic on it, and you cannot point to freed memory.

In **Python**, every name is a reference to an object. Assignment (`b = a`) copies the **reference**, not the object. Understanding this explains the most common "why did my data change?" bugs.

Two names can point to the same object, so a change through one is visible through the other.

```mermaid
flowchart LR
  a["name a"] --> o["list [1, 2]"]
  b["name b"] --> o
```

{{< part "code" "References in Python, and a real pointer with ctypes" >}}

```python {output=auto}
a = [1, 2, 3]
b = a                       # a second name for the same list
b.append(4)
print(a, a is b, id(a) == id(b))

c = list(a)                 # a new list with the same items
c.append(5)
print(a, c, a is c)

def rebind(items: list) -> None:
    items = [99]            # only the local name now points to a new list

def mutate(items: list) -> None:
    items.append(99)        # changes the object the caller also sees

data = [1]
rebind(data); print(data)
mutate(data); print(data)

import copy
nested = [[1], [2]]
shallow = copy.copy(nested)
deep = copy.deepcopy(nested)
nested[0].append("x")
print(shallow[0], deep[0])
```

```text {filename="Output"}
[1, 2, 3, 4] True True
[1, 2, 3, 4] [1, 2, 3, 4, 5] False
[1]
[1, 99]
[1, 'x'] [1]
```

- Python **passes the reference by value**: the function receives its own name that points to the same object. Changing the object is visible to the caller. Pointing the local name at a new object is not.
- A **shallow** copy copies the outer list only. Inner lists are still shared. A **deep** copy copies everything.

A **real pointer**, with the `ctypes` module that talks to C types:

```python {output=auto}
import ctypes

number = ctypes.c_int(5)
pointer = ctypes.pointer(number)       # stores the address of `number`
pointer.contents.value = 9             # write through the pointer
print(number.value)
print(isinstance(ctypes.addressof(number), int))   # a raw address is just an integer
```

```text {filename="Output"}
9
True
```

{{< part "ops" "Bugs caused by sharing" >}}

- **Accidental aliasing:** two names refer to one mutable object, and a change through one name surprises the other.
- **Mutable default arguments** are one shared object (see *Functions and Scope*).
- **`is` vs `==`:** `is` asks "same object?". `==` asks "equal value?". Use `is` only for `None`.
- **Pointer bugs in other languages:** a dangling pointer (to freed memory), a null pointer, a buffer overflow. Python prevents these, but `ctypes` and C extensions can bring them back.

```python {output=auto}
row = [0, 0]
grid_wrong = [row] * 3               # three references to the SAME row
grid_wrong[0][0] = 1
print(grid_wrong)

grid_right = [[0, 0] for _ in range(3)]
grid_right[0][0] = 1
print(grid_right)
```

```text {filename="Output"}
[[1, 0], [1, 0], [1, 0]]
[[1, 0], [0, 0], [0, 0]]
```

| Symptom | Likely cause | First action |
|---|---|---|
| Changing one item changes several | `[row] * n` or a shared default | Create separate objects (comprehension) |
| A copy still changes with the original | Shallow copy of nested data | Use `copy.deepcopy` |
| `is` gives unexpected results for numbers or strings | Used `is` for value comparison | Use `==` |

{{< part "impact" "What you can do now" >}}

- Explain the difference between a pointer and a reference.
- Predict what a function can and cannot change in its caller's data.
- Create independent copies of nested data, and avoid the shared-row bug.

{{< callout type="exercise" title="Exercise: Empty the caller's list" >}}
Write `clear_in_place(items)` that removes **all items from the list the caller passed in** (the caller's variable must now be an empty list), and write `clear_wrong(items)` that only rebinds the local name. Show the difference with asserts.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def clear_in_place(items: list) -> None:
    items.clear()                 # changes the shared object

def clear_wrong(items: list) -> None:
    items = []                    # rebinds the local name only

a = [1, 2, 3]
clear_wrong(a)
assert a == [1, 2, 3]
clear_in_place(a)
assert a == []

b = [1, 2]
alias = b
clear_in_place(b)
assert alias == []
```

</details>

{{< quiz id="ptr1" q="What does b = a copy when a is a list?" options="The reference|The whole list|Nothing" answer="1" explain="Assignment copies the reference. Both names point to the same list." >}}

**Further reading**

- [Python FAQ: How do I write a function with output parameters?](https://docs.python.org/3/faq/programming.html#how-do-i-write-a-function-with-output-parameters-call-by-reference)
- [Python Library: ctypes](https://docs.python.org/3/library/ctypes.html)
- [Python Library: copy](https://docs.python.org/3/library/copy.html)
