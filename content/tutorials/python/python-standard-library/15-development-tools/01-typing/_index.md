---
title: 'Support for type hints'
description: 'Add type hints to Python code with typing. Use generics, unions, TypedDict, Protocol and Literal, and check them with mypy.'
linkTitle: 'Support for type hints'
weight: 1
---

{{< part "concept" "Why type hints" >}}

**Type hints** tell readers and tools what kind of value a function takes and returns. Python does **not** check them when the program runs. A tool such as **mypy** or **pyright** reads them and finds bugs before you run the code. Hints also make your editor's help much better.

Use them on all public functions. They are especially helpful in big backend projects with many people.

{{< part "code" "Common type hints" >}}

```python {output=auto}
from dataclasses import dataclass
from typing import Literal, Protocol, TypedDict, get_type_hints

def total(prices: list[float], tax: float | None = None) -> float:
    return sum(prices) * (1 + (tax or 0))

class User(TypedDict):
    id: int
    name: str

Role = Literal["admin", "dev"]

class HasName(Protocol):
    name: str

@dataclass
class Account:
    name: str
    role: Role

def greet(item: HasName) -> str:
    return f"Hello, {item.name}"

print(total([10.0, 5.0], 0.2))
print(greet(Account("Ana", "dev")))
print(get_type_hints(total))
print(User(id=1, name="Bob"))
```

```text {filename="Output"}
18.0
Hello, Ana
{'prices': list[float], 'tax': float | None, 'return': <class 'float'>}
{'id': 1, 'name': 'Bob'}
```

- Use built-in generics: `list[int]`, `dict[str, int]` (Python 3.9+).
- `X | None` means "X or nothing" (Python 3.10+). Do not use `Optional[X]` in new code.
- `TypedDict` describes a dict with known keys. `Literal` allows only listed values.
- A `Protocol` describes the **shape** of an object: anything with a `name` attribute fits, with no inheritance.

{{< part "ops" "Pitfalls and checks" >}}

- Hints are **not enforced** at run time. `total(["a"])` still runs until it fails.
- Run the checker in your CI: `mypy --strict src/` (a third-party tool: `pip install mypy`). This is not run here.
- Avoid `Any`. It switches off checking for that value.
- Start strict on new code. For old code, add hints step by step.

```python {output=auto}
def double(n: int) -> int:
    return n * 2

print(double("ab"))
```

```text {filename="Output"}
abab
```
The last example shows why a checker is needed. Python runs it and returns `abab`, although the hint says `int`. mypy reports: `Argument 1 to "double" has incompatible type "str"; expected "int"`.

{{< part "impact" "What you can do now" >}}

- Write clear hints with `|`, generics, `TypedDict`, `Literal` and `Protocol`.
- Know that Python does not enforce them.
- Add a type checker to your build.

{{< quiz id="ty1" q="When does Python check type hints?" options="Never during normal runs|On every call|At import" answer="1" explain="A separate tool such as mypy checks them." >}}
