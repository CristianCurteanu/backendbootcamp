---
title: "Arrays and Linked Lists"
linkTitle: "Arrays and Linked Lists"
description: "Learn how arrays store items side by side and linked lists connect them with references, and what each costs for access, insertion and memory."
weight: 1
---

{{< part "concept" "Why two ways to store a sequence" >}}

A **sequence** is an ordered group of items. There are two classic ways to keep one in memory.

An **array** stores items **side by side** in one block of memory. The computer finds item number `i` by arithmetic: *start + i × item size*. So reading any item takes the same short time (`O(1)`). Inserting in the middle is slow, because all later items must move (`O(n)`).

A **linked list** stores each item in a small **node** with a **reference** to the next node. Inserting at the front is fast (`O(1)`). Finding item number `i` is slow, because you must walk from the start (`O(n)`).

Python's `list` is a **dynamic array**: an array that grows when it is full.

An array keeps items side by side; a linked list follows pointers.

```mermaid
flowchart LR
  subgraph Array["Array: contiguous memory"]
    direction LR
    a0["10"] --- a1["20"] --- a2["30"]
  end
  subgraph List["Linked list: nodes anywhere in memory"]
    direction LR
    n0["10"] --> n1["20"] --> n2["30"] --> nil["None"]
  end
```

{{< part "code" "An array-like list and a linked list" >}}

```python {output=auto}
import sys

numbers = [10, 20, 30, 40]
print(numbers[2])                 # direct access: O(1)
numbers.append(50)                # usually O(1)
numbers.insert(0, 5)              # O(n): every item shifts right
print(numbers)

sizes = []
data = []
for i in range(17):
    data.append(i)
    sizes.append(sys.getsizeof(data))
print("memory grows in jumps:", len(set(sizes)) < len(sizes))
```

```text {filename="Output"}
30
[5, 10, 20, 30, 40, 50]
memory grows in jumps: True
```

Now a linked list built from nodes:

```python {output=auto}
class Node:
    def __init__(self, value, next_node=None) -> None:
        self.value = value
        self.next = next_node

class LinkedList:
    def __init__(self) -> None:
        self.head: Node | None = None

    def push_front(self, value) -> None:           # O(1)
        self.head = Node(value, self.head)

    def __iter__(self):                             # walk the nodes
        node = self.head
        while node:
            yield node.value
            node = node.next

    def find(self, value) -> int:                   # O(n)
        for index, item in enumerate(self):
            if item == value:
                return index
        return -1

items = LinkedList()
for value in (3, 2, 1):
    items.push_front(value)
print(list(items), items.find(3), items.find(9))
```

```text {filename="Output"}
[1, 2, 3] 2 -1
```

| Operation | Array (Python list) | Linked list |
|---|---|---|
| Read item `i` | O(1) | O(n) |
| Add at the end | O(1) on average | O(n), or O(1) with a tail reference |
| Add at the front | O(n) | O(1) |
| Memory per item | Small | Item plus a reference |

{{< part "ops" "What you see in real programs" >}}

- Arrays are **fast in practice** because items are next to each other in memory, and the CPU reads nearby memory quickly (*cache locality*). Linked lists lose this advantage. In most programs, a plain list beats a hand-made linked list, even for inserts.
- `list.insert(0, x)` and `list.pop(0)` cost `O(n)`. A loop that does this on a big list becomes slow.
- Appending is **amortized** `O(1)`: sometimes Python must allocate a bigger block and copy, but this happens rarely.

```python {output=auto}
def steps_to_insert_front(n: int) -> int:
    data = list(range(n))
    moved = len(data)            # all existing items shift by one place
    data.insert(0, -1)
    return moved

print([steps_to_insert_front(n) for n in (10, 100, 1000)])
```

```text {filename="Output"}
[10, 100, 1000]
```

| Symptom | Likely cause | First action |
|---|---|---|
| A loop over a list gets very slow with more data | `insert(0, ...)` or `pop(0)` inside the loop | Use `collections.deque` (next lesson) |
| High memory use with many small items | One object per item | Use `array` or NumPy for numbers |

{{< part "impact" "What you can do now" >}}

- Explain how arrays and linked lists store data, and why the costs differ.
- Predict which list operations are `O(1)` and which are `O(n)`.
- Implement a simple linked list, and know why a Python `list` is usually the better choice.

{{< callout type="exercise" title="Exercise: Reverse a linked list in place" >}}
Add a method `reverse()` to the `LinkedList` class above. It must reverse the list by changing the `next` references, without creating new nodes and without converting to a Python list.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class Node:
    def __init__(self, value, next_node=None) -> None:
        self.value = value
        self.next = next_node

class LinkedList:
    def __init__(self) -> None:
        self.head = None

    def push_front(self, value) -> None:
        self.head = Node(value, self.head)

    def __iter__(self):
        node = self.head
        while node:
            yield node.value
            node = node.next

    def reverse(self) -> None:
        previous = None
        node = self.head
        while node:
            node.next, previous, node = previous, node, node.next
        self.head = previous

items = LinkedList()
for value in (3, 2, 1):
    items.push_front(value)
first_node = items.head
items.reverse()
assert list(items) == [3, 2, 1]
assert first_node.next is None          # the old head is now the tail: same node object
empty = LinkedList()
empty.reverse()
assert list(empty) == []
```

</details>

{{< quiz id="arr1" q="Which operation is O(1) on an array but O(n) on a linked list?" options="Read item number i|Insert at the front|Delete the head" answer="1" explain="An array finds item i by arithmetic. A linked list must walk from the start." >}}

**Further reading**

- [Python Wiki: Time Complexity](https://wiki.python.org/moin/TimeComplexity)
- [Python FAQ: How are lists implemented in CPython?](https://docs.python.org/3/faq/design.html#how-are-lists-implemented-in-cpython)
- [Python Library: array](https://docs.python.org/3/library/array.html)
