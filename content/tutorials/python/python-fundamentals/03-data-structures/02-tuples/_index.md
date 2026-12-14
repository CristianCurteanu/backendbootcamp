---
title: "Tuples"
linkTitle: "Tuples"
description: "Learn how tuples store fixed groups of values, how unpacking and named tuples make code clearer, and when a tuple is a better choice than a list."
weight: 2
---

{{< part "concept" "Why tuples" >}}

A **tuple** is an ordered group of values that **cannot be changed** after it is created. It looks like a list with round brackets: `(10, 20)`. The ban on change is the feature:

- A tuple is a good fit for a **record with a fixed shape**: a point `(x, y)`, a date `(2025, 3, 14)`, a database row.
- A tuple is **hashable** (if all its items are), so it can be a **dictionary key** or a **set** member. A list cannot.
- A function that **returns several values** really returns one tuple, and the caller **unpacks** it.
- Readers know that a tuple will not change, so it is safer to pass around.

Use a **list** for a collection of similar things that grows and shrinks. Use a **tuple** for a fixed group of different things. When the positions are hard to remember, use a **named tuple** and refer to the fields by name: `point.x`.

Be careful with two details: a one-item tuple needs a comma, `(5,)`, because `(5)` is just the number 5. And only the tuple itself is fixed: if it holds a list, that list can still change.

{{< part "code" "Create, unpack and name" >}}

```python {output=auto}
point = (3, 4)
single = (5,)
print(point[0], point[-1], len(point), type((5)).__name__, type(single).__name__)

x, y = point                     # unpacking
print(x, y)
first, *middle, last = (1, 2, 3, 4, 5)
print(first, middle, last)
x, y = y, x                      # swap without a temporary variable
print(x, y)

try:
    point[0] = 99
except TypeError as error:
    print("TypeError:", error)

def min_max(values):
    return min(values), max(values)          # returns one tuple

low, high = min_max([5, 2, 9])
print(low, high)

visited = {(0, 0), (0, 1)}                   # tuples as set members
distances = {("A", "B"): 12, ("B", "C"): 7}  # and as dictionary keys
print((0, 1) in visited, distances[("A", "B")])
```

```text {filename="Output"}
3 4 2 int tuple
3 4
1 [2, 3, 4] 5
4 3
TypeError: 'tuple' object does not support item assignment
2 9
True 12
```

Named tuples give each position a name:

```python {output=auto}
from typing import NamedTuple

class Point(NamedTuple):
    x: float
    y: float

class Order(NamedTuple):
    id: int
    customer: str
    total: float = 0.0           # a default value

p = Point(3, 4)
print(p, p.x, p[1], p._asdict())
order = Order(7, "ann")
print(order, order._replace(total=19.5))       # "changing" makes a new tuple
print(p == (3, 4), isinstance(p, tuple))

box = ([1, 2], "fixed")
box[0].append(3)                 # the tuple is fixed, but the list inside is not
print(box)
```

```text {filename="Output"}
Point(x=3, y=4) 3 4 {'x': 3, 'y': 4}
Order(id=7, customer='ann', total=0.0) Order(id=7, customer='ann', total=19.5)
True True
([1, 2, 3], 'fixed')
```

- A named tuple **is** a tuple, so it works anywhere a tuple works, and it is as small and fast as one.
- `_replace` returns a new tuple. The original is not changed.

{{< part "ops" "Using tuples well" >}}

- **Immutability is shallow.** If a tuple holds a list or a dict, those can change, and then the tuple is no longer hashable. Do not use such a tuple as a key.
- **Use named tuples (or dataclasses) for records with more than two or three fields.** `row[3]` is cryptic, `row.status` is clear. If you also need methods or validation, a `dataclass` is the next step.
- **Return tuples from small helper functions only.** A function that returns five values should return a named tuple or an object.
- **Database rows and CSV data** often arrive as tuples. Convert them to named tuples or dictionaries as early as possible, so that the rest of the code reads clearly.
- **Fixed means safe to share.** A tuple can be used as a default argument without the shared-mutable-default bug, which makes it a good default for a "list of options".
- **Memory and speed.** Tuples use a little less memory than lists and are slightly faster to create. This is a bonus, not a reason to choose them. Choose by meaning.

| Symptom | Likely cause | First action |
|---|---|---|
| `TypeError: 'tuple' object does not support item assignment` | Trying to change a tuple | Build a new tuple, or use a list |
| `unhashable type: 'list'` for a key | A tuple that contains a list | Convert the inner list to a tuple |
| `x = (5)` is not a tuple | No trailing comma | Write `(5,)` |
| `ValueError: too many values to unpack` | The number of names does not match | Check the length, or use `*rest` |

{{< part "impact" "What you can do now" >}}

- Create tuples, unpack them, and return several values from a function.
- Use tuples as dictionary keys and set members, and know when that fails.
- Choose a named tuple for a clear record, and a list for a changing collection.

{{< callout type="exercise" title="Exercise: Bounding box of points" >}}
Define a `Point` named tuple with `x` and `y`. Write `bounding_box(points)` that returns a named tuple `Box` with the fields `left`, `bottom`, `right` and `top`, which are the smallest and largest `x` and `y` of all the points. Raise `ValueError` for an empty list. Also write `unique_points(points)` that removes duplicate points, which only works because tuples are hashable.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from typing import NamedTuple

class Point(NamedTuple):
    x: float
    y: float

class Box(NamedTuple):
    left: float
    bottom: float
    right: float
    top: float

def bounding_box(points: list[Point]) -> Box:
    if not points:
        raise ValueError("at least one point is required")
    xs = [p.x for p in points]
    ys = [p.y for p in points]
    return Box(min(xs), min(ys), max(xs), max(ys))

def unique_points(points: list[Point]) -> set[Point]:
    return set(points)

points = [Point(1, 5), Point(4, 2), Point(-2, 3), Point(4, 2)]
box = bounding_box(points)
assert box == Box(-2, 2, 4, 5)
assert box.right - box.left == 6
assert len(unique_points(points)) == 3
try:
    bounding_box([])
except ValueError:
    print("empty input rejected")
else:
    raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="tup1" q="Why can a tuple of numbers be a dictionary key but a list cannot?" options="A tuple cannot change, so it is hashable|Tuples are faster|Lists are too long" answer="0" explain="Dictionary keys must be hashable. A list can change, so it is not hashable." >}}

**Further reading**

- [Python Tutorial: Tuples and sequences](https://docs.python.org/3/tutorial/datastructures.html#tuples-and-sequences)
- [Python Library: collections.namedtuple](https://docs.python.org/3/library/collections.html#collections.namedtuple)
- [Python Library: typing.NamedTuple](https://docs.python.org/3/library/typing.html#typing.NamedTuple)
