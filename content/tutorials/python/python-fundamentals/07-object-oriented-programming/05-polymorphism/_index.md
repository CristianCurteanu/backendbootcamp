---
title: "Polymorphism"
linkTitle: "Polymorphism"
description: "Learn how one interface can have many implementations, how duck typing and protocols let code work with any matching object, and how that removes if chains."
weight: 5
---

{{< part "concept" "Why polymorphism" >}}

**Polymorphism** means "many shapes": the same call works with different kinds of objects, and each does the right thing in its own way. `shape.area()` works for a circle and for a square. `send(message)` works for email and for SMS. The calling code does not ask "what type are you?" It just calls the method.

This matters because it lets you **add a new kind without changing the code that uses it**. Compare two designs for a payment function:
- **With type checks:** `if kind == "card": ... elif kind == "paypal": ... elif kind == "crypto": ...`. For every new payment method, you edit this function (and every similar function).
- **With polymorphism:** each payment method is an object with a `charge(amount)` method, and the function calls `method.charge(amount)`. A new method is a new class, and nothing else changes.

Python gets polymorphism in two ways:
- **Inheritance:** children override the method of a parent or abstract base class.
- **Duck typing:** "if it walks like a duck and quacks like a duck, it is a duck". Python only cares that the object **has the method** that you call, not what class it is. A **`typing.Protocol`** writes this expectation down, so that type checkers can verify it, without any inheritance.

The same call runs different code depending on the object type.

```mermaid
flowchart LR
  L["for pet in pets: pet.speak()"] --> D["Dog.speak()"]
  L --> C["Cat.speak()"]
```

{{< part "code" "Same call, different behavior" >}}

```python {output=auto}
import math

class Circle:
    def __init__(self, radius: float) -> None:
        self.radius = radius

    def area(self) -> float:
        return math.pi * self.radius ** 2

class Rectangle:
    def __init__(self, width: float, height: float) -> None:
        self.width, self.height = width, height

    def area(self) -> float:
        return self.width * self.height

def total_area(shapes) -> float:
    return round(sum(shape.area() for shape in shapes), 2)       # no type checks

print(total_area([Circle(1), Rectangle(2, 3)]))

class Triangle:                                                  # added later: nothing else changes
    def __init__(self, base: float, height: float) -> None:
        self.base, self.height = base, height

    def area(self) -> float:
        return 0.5 * self.base * self.height

print(total_area([Circle(1), Rectangle(2, 3), Triangle(4, 5)]))

print(len([1, 2, 3]), len("abc"), len({"a": 1}))                  # built-in polymorphism: len works on many types
print(1 + 2, "a" + "b", [1] + [2])                                # and so does +
```

```text {filename="Output"}
9.14
19.14
3 3 1
3 ab [1, 2]
```

A protocol states the expected interface, and a payment example shows how this replaces an `if` chain:

```python {output=auto}
from typing import Protocol

class PaymentMethod(Protocol):
    def charge(self, cents: int) -> str: ...

class Card:
    def charge(self, cents: int) -> str:
        return f"card charged {cents / 100:.2f}"

class Invoice:
    def __init__(self, company: str) -> None:
        self.company = company

    def charge(self, cents: int) -> str:
        return f"invoice of {cents / 100:.2f} sent to {self.company}"

def checkout(method: PaymentMethod, cents: int) -> str:
    return method.charge(cents)

for method in (Card(), Invoice("ACME")):
    print(checkout(method, 1999))

class Broken:
    pass

try:
    checkout(Broken(), 100)
except AttributeError as error:
    print("AttributeError:", error)

class Money:
    def __init__(self, cents):
        self.cents = cents

    def __add__(self, other):                                     # make + work for our own type
        return Money(self.cents + other.cents)

    def __repr__(self):
        return f"Money({self.cents})"

print(Money(5) + Money(7))
```

```text {filename="Output"}
card charged 19.99
invoice of 19.99 sent to ACME
AttributeError: 'Broken' object has no attribute 'charge'
Money(12)
```

{{< part "ops" "Polymorphism in real systems" >}}

- **Define the interface clearly.** Write down which methods an object must have and what they return (a `Protocol` or an abstract base class). A type checker such as `mypy` then finds the missing method **before** the code runs. Duck typing alone fails only at run time, with an `AttributeError`.
- **Replace `if type(x) == ...` chains** with methods. A growing `if/elif` over types is a sign that the behaviour belongs inside the classes. New types then do not touch old code (the open/closed principle).
- **Keep the promises equal.** Every implementation must accept the same arguments and return the same kind of result, and raise the same kinds of errors. If `Card.charge` returns a string and `Invoice.charge` returns `None`, the caller cannot rely on it.
- **Test the interface, not the classes.** Write one set of tests that you run against every implementation, and add fakes (test doubles) that follow the same protocol. This makes code that talks to databases or payment services easy to test.
- **Polymorphism is the base of plugins.** Web frameworks, database drivers and storage back ends (local disk, S3) all work like this: one interface, several implementations, chosen by configuration.
- **Operator overloading** (`__add__`, `__eq__`, `__lt__`) is polymorphism for operators. Use it only when the meaning is obvious, because surprising operators make code hard to read.
- **Performance.** A method call is a little slower than a direct one, but this almost never matters. Clarity wins.
- **Security.** When behaviour is chosen by a string from the outside (a plugin name in a request), choose from a **fixed dictionary of allowed classes**. Never build a class or function name from user input.

| Symptom | Likely cause | First action |
|---|---|---|
| `AttributeError: 'X' object has no attribute 'charge'` | An object that does not follow the interface | Implement the method, add a protocol and run `mypy` |
| An `if/elif` chain grows with each new type | Behaviour lives outside the classes | Move it into methods |
| An implementation behaves differently from the others | The contract is not written down | Add a shared test suite for the interface |

{{< part "impact" "What you can do now" >}}

- Write code against an interface, so that new kinds of objects work without changes.
- Use inheritance, duck typing and protocols to get polymorphism, and replace type-check chains.
- Test every implementation against one contract.

{{< callout type="exercise" title="Exercise: A pluggable formatter" >}}
Write two classes, `JsonFormatter` and `CsvFormatter`, each with a method `format(rows)` that takes a list of dictionaries with the same keys and returns a string. JSON: `json.dumps(rows, sort_keys=True)`. CSV: a header line from the sorted keys, then one line per row, values joined with commas (no quoting is needed here). Write `export(rows, formatter)` that only calls `formatter.format(rows)`, and `get_formatter(name)` that chooses from a dictionary of allowed formatters and raises `ValueError` for an unknown name.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import json

class JsonFormatter:
    def format(self, rows: list[dict]) -> str:
        return json.dumps(rows, sort_keys=True)

class CsvFormatter:
    def format(self, rows: list[dict]) -> str:
        if not rows:
            return ""
        keys = sorted(rows[0])
        lines = [",".join(keys)]
        for row in rows:
            lines.append(",".join(str(row[key]) for key in keys))
        return "\n".join(lines)

FORMATTERS = {"json": JsonFormatter, "csv": CsvFormatter}

def get_formatter(name: str):
    try:
        return FORMATTERS[name]()
    except KeyError:
        raise ValueError(f"unknown format: {name!r}") from None

def export(rows: list[dict], formatter) -> str:
    return formatter.format(rows)

rows = [{"name": "pen", "qty": 3}, {"name": "ink", "qty": 1}]
assert export(rows, get_formatter("csv")) == "name,qty\npen,3\nink,1"
assert export(rows, get_formatter("json")) == '[{"name": "pen", "qty": 3}, {"name": "ink", "qty": 1}]'
assert export([], CsvFormatter()) == ""
try:
    get_formatter("xml")
except ValueError:
    print("unknown formatter rejected")
else:
    raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="poly1" q="What is duck typing?" options="Code only needs the object to have the methods it calls|Every object must inherit from one class|Objects must have the same name" answer="0" explain="Python checks behaviour, not the class: any object with the right methods works." >}}

**Further reading**

- [Python Glossary: duck-typing](https://docs.python.org/3/glossary.html#term-duck-typing)
- [Python Library: typing.Protocol](https://docs.python.org/3/library/typing.html#typing.Protocol)
- [PEP 544: Protocols, structural subtyping](https://peps.python.org/pep-0544/)
