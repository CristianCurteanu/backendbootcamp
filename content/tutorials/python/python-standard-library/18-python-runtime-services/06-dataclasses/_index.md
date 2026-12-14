---
title: 'Data Classes'
description: 'Write data classes with less code using dataclasses. Use defaults, field, frozen, slots, order, post-init checks and convert to dictionaries.'
linkTitle: 'Data Classes'
weight: 6
---

{{< part "concept" "Why dataclasses" >}}

Many classes only hold data. Writing `__init__`, `__repr__` and `__eq__` by hand is long and easy to get wrong. The **@dataclass** decorator writes them for you from the **type-annotated fields**. Your code is shorter and clearer.

{{< part "code" "A data class with validation" >}}

```python {output=auto}
from dataclasses import asdict, dataclass, field, replace

@dataclass(frozen=True, order=True, slots=True)
class Version:
    major: int
    minor: int = 0

@dataclass
class Order:
    id: int
    items: list[str] = field(default_factory=list)
    total: float = 0.0

    def __post_init__(self) -> None:
        if self.total < 0:
            raise ValueError("total must not be negative")

order = Order(1, ["pen"], 4.5)
print(order)
print(asdict(order))
print(Version(1, 2) < Version(1, 10), Version(2) == Version(2, 0))
print(replace(order, total=9.0).total)

try:
    Version(1, 2).major = 5
except Exception as error:
    print(type(error).__name__)
```

```text {filename="Output"}
Order(id=1, items=['pen'], total=4.5)
{'id': 1, 'items': ['pen'], 'total': 4.5}
True True
9.0
FrozenInstanceError
```

- `field(default_factory=list)` creates a **new list per object**. Never write `items: list = []`.
- `frozen=True` makes objects **read-only** (and hashable). `order=True` adds `<`, `>`. `slots=True` (Python 3.10+) saves memory.
- `__post_init__` runs after `__init__`. Use it to check values.
- `asdict(obj)` converts to a dictionary. `replace(obj, field=value)` makes a changed copy.

{{< part "ops" "Pitfalls and checks" >}}

- A mutable default like `[]` raises `ValueError` in a dataclass. Use `default_factory`.
- Dataclasses **do not check types** at run time. `Order("x")` works. Use Pydantic when you need validation of input data.
- With `frozen=True`, you cannot assign in `__post_init__` with `self.x = ...`. Use `object.__setattr__` or avoid frozen there.
- Field order matters: fields **without** defaults must come before fields **with** defaults. Use `kw_only=True` (Python 3.10+) to avoid the problem.

| Need | Use |
|---|---|
| Simple data container | `@dataclass` |
| Input validation and parsing | Pydantic |
| Fixed named tuple | `NamedTuple` |

{{< part "impact" "What you can do now" >}}

- Replace hand-written `__init__` with `@dataclass`.
- Use `field`, `frozen`, `slots` and `__post_init__`.
- Know the difference between dataclasses and validation libraries.

{{< quiz id="dc1" q="How do you give a dataclass field an empty list default?" options="items: list = []|field(default_factory=list)|items: list = None" answer="2" explain="Use `default_factory` so each object gets its own list." >}}
