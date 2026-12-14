---
title: "Trees"
linkTitle: "Trees"
description: "Learn how trees model parent-child data, how binary search trees keep items sorted, how to traverse them, and why balance matters."
weight: 2
---

{{< part "concept" "Why trees" >}}

Many things have a **parent-child shape**: folders and files, a web page's HTML, a company's org chart, a database index. A **tree** is a structure of **nodes**. There is one **root** at the top. Each node can have **children**. A node with no children is a **leaf**.

A **binary tree** allows at most two children per node. A **binary search tree (BST)** adds a rule: for every node, keys in the **left** subtree are smaller, and keys in the **right** subtree are larger. This makes search fast: at each step you ignore half of the tree, so a balanced tree needs about `log₂ n` steps (`O(log n)`).

Every node has one parent, and a binary search tree keeps smaller keys on the left.

```mermaid
flowchart TD
  R["8"] --> L["3"]
  R --> RR["10"]
  L --> LL["1"]
  L --> LR["6"]
  RR --> RRR["14"]
```

{{< part "code" "Build a BST and walk it" >}}

```python {output=auto}
class Node:
    def __init__(self, key) -> None:
        self.key = key
        self.left: Node | None = None
        self.right: Node | None = None

def insert(root: Node | None, key) -> Node:
    if root is None:
        return Node(key)
    if key < root.key:
        root.left = insert(root.left, key)
    elif key > root.key:
        root.right = insert(root.right, key)
    return root

def contains(root: Node | None, key) -> bool:
    while root:
        if key == root.key:
            return True
        root = root.left if key < root.key else root.right
    return False

def inorder(root: Node | None) -> list:                 # left, node, right
    return inorder(root.left) + [root.key] + inorder(root.right) if root else []

def height(root: Node | None) -> int:
    return 1 + max(height(root.left), height(root.right)) if root else 0

root = None
for key in (50, 30, 70, 20, 40, 60, 80):
    root = insert(root, key)

print(inorder(root))              # sorted output
print(contains(root, 60), contains(root, 65))
print("height:", height(root))
```

```text {filename="Output"}
[20, 30, 40, 50, 60, 70, 80]
True False
height: 3
```

- **In-order traversal** (left, node, right) of a BST gives the keys **in sorted order**.
- `height` is the number of levels. Search, insert and delete cost `O(height)`.
- Other traversals: **pre-order** (node first, used to copy a tree), **post-order** (node last, used to delete a tree), **level-order** (row by row, uses a queue).

{{< part "ops" "Balance, recursion and real systems" >}}

A BST is fast **only if it is balanced**. If you insert keys that are already sorted, every node has only a right child, and the tree becomes a linked list: `O(n)`.

```python {output=auto}
import sys

class Node:
    def __init__(self, key) -> None:
        self.key, self.left, self.right = key, None, None

def insert(root, key):
    if root is None:
        return Node(key)
    if key < root.key:
        root.left = insert(root.left, key)
    elif key > root.key:
        root.right = insert(root.right, key)
    return root

def height(root) -> int:
    return 1 + max(height(root.left), height(root.right)) if root else 0

def build(keys):
    root = None
    for key in keys:
        root = insert(root, key)
    return root

balanced = build((50, 30, 70, 20, 40, 60, 80))
degenerate = build((20, 30, 40, 50, 60, 70, 80))
print(height(balanced), height(degenerate))
print("recursion limit:", sys.getrecursionlimit())
```

```text {filename="Output"}
3 7
recursion limit: 1000
```

- **Self-balancing trees** (AVL, red-black, B-trees) repair the shape on every insert. Databases use **B-trees** for indexes. In Python, `sortedcontainers` (third party) or `bisect` on a sorted list give sorted-order lookups without writing a tree.
- Recursive code on a very deep tree hits Python's **recursion limit** (`RecursionError`). Use a loop with an explicit stack for very large trees.

| Symptom | Likely cause | First action |
|---|---|---|
| Search is slow after many inserts | Tree is unbalanced | Use a self-balancing structure, or shuffle the input |
| `RecursionError` | Tree is very deep | Convert recursion to a loop with a stack |

{{< part "impact" "What you can do now" >}}

- Explain root, leaf, height and the BST rule.
- Insert into, search in and traverse a BST.
- Explain why balance matters, and why databases use balanced trees.

{{< callout type="exercise" title="Exercise: Sum the keys in a range" >}}
Using the `Node` class and the `insert` function from the lesson, write `range_sum(root, low, high)`. It returns the sum of all keys `k` with `low <= k <= high`. It must use the BST rule to **skip** subtrees that cannot contain keys in the range.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class Node:
    def __init__(self, key) -> None:
        self.key = key
        self.left = None
        self.right = None

def insert(root, key):
    if root is None:
        return Node(key)
    if key < root.key:
        root.left = insert(root.left, key)
    elif key > root.key:
        root.right = insert(root.right, key)
    return root

def range_sum(root, low, high) -> int:
    if root is None:
        return 0
    if root.key < low:
        return range_sum(root.right, low, high)      # left subtree is all smaller
    if root.key > high:
        return range_sum(root.left, low, high)       # right subtree is all larger
    return root.key + range_sum(root.left, low, high) + range_sum(root.right, low, high)

root = None
for key in (50, 30, 70, 20, 40, 60, 80):
    root = insert(root, key)

assert range_sum(root, 30, 60) == 30 + 40 + 50 + 60
assert range_sum(root, 0, 100) == sum((50, 30, 70, 20, 40, 60, 80))
assert range_sum(root, 81, 90) == 0
assert range_sum(None, 0, 10) == 0
```

</details>

{{< quiz id="tr1" q="What does in-order traversal of a BST give?" options="Keys in sorted order|Keys level by level|Keys in insertion order" answer="1" explain="Left, node, right visits the keys from smallest to largest." >}}

**Further reading**

- [Wikipedia: Binary search tree](https://en.wikipedia.org/wiki/Binary_search_tree)
- [Wikipedia: Tree traversal](https://en.wikipedia.org/wiki/Tree_traversal)
- [Python Library: bisect](https://docs.python.org/3/library/bisect.html)
