---
title: "Constructors"
linkTitle: "Constructors"
description: "Learn how __init__ builds a valid object, how defaults, validation and class-method constructors work, and how dataclasses and __new__ fit in."
weight: 3
---

{{< part "concept" "Why constructors matter" >}}

The **constructor** is the code that runs when you create an object. In Python the job is split in two steps: `__new__` creates the empty object (you almost never write it), and **`__init__`** fills it with its starting data. When you write `Account("Ada", 100)`, Python creates the object and calls `__init__` with the arguments.

A good constructor makes sure that **every object is valid from the first moment**. An object that exists half set up, waiting for someone to call `setup()`, is a source of bugs. So the constructor:
- takes the data the object **needs**, and gives **defaults** for what is optional,
- **validates** the data and raises `ValueError` or `TypeError` when it is wrong,
- sets all attributes, so that no later method hits a missing attribute.

When there is more than one natural way to build an object (from a dictionary, from a file, from text), add **class methods as alternative constructors**: `User.from_dict(data)`. Python has no overloading of `__init__`, so this is the way.

For a simple record, the **`dataclass`** decorator writes `__init__` for you from the field list, and `__post_init__` runs your validation afterwards.

{{< part "code" "Initialise, validate and build in several ways" >}}

```python {output=auto}
class User:
    def __init__(self, name: str, age: int, roles: list[str] | None = None) -> None:
        if not name.strip():
            raise ValueError("name must not be empty")
        if not 0 <= age <= 150:
            raise ValueError(f"age {age} is out of range")
        self.name = name.strip()
        self.age = age
        self.roles = list(roles) if roles else []          # copy: do not share the caller's list

    @classmethod
    def from_dict(cls, data: dict) -> "User":
        return cls(data["name"], int(data["age"]), data.get("roles"))

    @classmethod
    def from_csv_line(cls, line: str) -> "User":
        name, age, *roles = line.split(",")
        return cls(name, int(age), roles)

    def __repr__(self) -> str:
        return f"User({self.name!r}, {self.age}, roles={self.roles})"

print(User("  Ada ", 36))
print(User.from_dict({"name": "Bob", "age": "25", "roles": ["admin"]}))
print(User.from_csv_line("Cy,41,editor,viewer"))

shared = ["admin"]
user = User("Dee", 30, shared)
shared.append("root")
print(user.roles)                                           # unchanged: the constructor copied it

for bad in (("", 10), ("Eve", 200)):
    try:
        User(*bad)
    except ValueError as error:
        print("ValueError:", error)
```

```text {filename="Output"}
User('Ada', 36, roles=[])
User('Bob', 25, roles=['admin'])
User('Cy', 41, roles=['editor', 'viewer'])
['admin']
ValueError: name must not be empty
ValueError: age 200 is out of range
```

Dataclasses write the constructor for you, with validation in `__post_init__`:

```python {output=auto}
from dataclasses import dataclass, field

@dataclass
class Settings:
    host: str
    port: int = 5432
    tags: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not 1 <= self.port <= 65535:
            raise ValueError(f"invalid port {self.port}")

print(Settings("db1"))
print(Settings("db2", port=6543, tags=["prod"]))
try:
    Settings("db3", port=0)
except ValueError as error:
    print("ValueError:", error)

class Singleton:
    _instance = None

    def __new__(cls):
        if cls._instance is None:                           # __new__ creates the object
            cls._instance = super().__new__(cls)
        return cls._instance

print(Singleton() is Singleton())
```

```text {filename="Output"}
Settings(host='db1', port=5432, tags=[])
Settings(host='db2', port=6543, tags=['prod'])
ValueError: invalid port 0
True
```

- `__new__` is rarely needed. The singleton above is shown to explain what `__new__` does, and in most programs a module-level object is simpler.

{{< part "ops" "Constructors in real code" >}}

- **Validate in the constructor, once.** Then the rest of the class can trust its data. Raising an exception from `__init__` stops the object from being created at all.
- **Copy mutable arguments** that you store (`list(roles)`), so that the caller cannot change your object's data from outside. Or document that you keep the reference.
- **Never use a mutable default argument** (`roles=[]`). Use `None`, or `field(default_factory=list)` in a dataclass.
- **Keep constructors cheap and free of side effects.** Do not open connections, read files or call networks in `__init__`. It makes objects slow to create and hard to test. Pass such things in (**dependency injection**), or create them in a separate method or a class method.
- **Prefer a few required parameters, the rest keyword-only.** A constructor with ten positional parameters is a source of mix-ups. Group related settings in a dataclass.
- **Alternative constructors are named and clear.** `User.from_dict` tells the reader what happens. A single `__init__` that accepts three different shapes of data does not.
- **Do not put secrets in `__repr__`.** A constructor that receives a token should store it, and `__repr__` should leave it out.
- **Dataclass options:** `frozen=True` makes objects immutable (safe to share and to use as keys), `slots=True` saves memory, `order=True` adds comparison.
- **Subclasses must call `super().__init__()`.** Otherwise the parent's attributes are never set (next lesson).

| Symptom | Likely cause | First action |
|---|---|---|
| `TypeError: __init__() missing 1 required positional argument` | Too few arguments to the constructor | Check the signature, add defaults where it makes sense |
| An attribute is missing on some objects | It is set only in some paths | Set every attribute in `__init__` |
| A list changes after it was passed in | The constructor kept the caller's list | Copy it |
| Creating an object is slow or fails in tests | I/O inside `__init__` | Pass the dependency in |

{{< part "impact" "What you can do now" >}}

- Write constructors that validate input and always produce valid objects.
- Add alternative constructors with class methods, and use dataclasses with `__post_init__`.
- Keep constructors cheap, copy mutable input, and avoid mutable defaults.

{{< callout type="exercise" title="Exercise: A validated money class" >}}
Write a class `Money` with `amount_cents` (an integer) and `currency` (a three-letter upper case code). The constructor rejects a non-integer amount (`TypeError`) and an invalid currency code (`ValueError`). Add `Money.from_string("12.50 EUR")` as an alternative constructor, which must handle one or two decimals, and `__repr__` in the form `Money(1250, 'EUR')`. Do not use floats for the amount.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import re

class Money:
    def __init__(self, amount_cents: int, currency: str) -> None:
        if not isinstance(amount_cents, int) or isinstance(amount_cents, bool):
            raise TypeError("amount_cents must be an integer")
        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError(f"invalid currency code: {currency!r}")
        self.amount_cents = amount_cents
        self.currency = currency

    @classmethod
    def from_string(cls, text: str) -> "Money":
        match = re.fullmatch(r"\s*(-?)(\d+)(?:\.(\d{1,2}))?\s+([A-Z]{3})\s*", text)
        if not match:
            raise ValueError(f"cannot parse {text!r}")
        sign, whole, fraction, currency = match.groups()
        cents = int(whole) * 100 + int((fraction or "0").ljust(2, "0"))
        return cls(-cents if sign else cents, currency)

    def __repr__(self) -> str:
        return f"Money({self.amount_cents}, {self.currency!r})"

assert repr(Money(1250, "EUR")) == "Money(1250, 'EUR')"
assert repr(Money.from_string("12.50 EUR")) == "Money(1250, 'EUR')"
assert repr(Money.from_string("12.5 EUR")) == "Money(1250, 'EUR')"
assert repr(Money.from_string("7 USD")) == "Money(700, 'USD')"
assert Money.from_string("-0.05 EUR").amount_cents == -5
for bad_call in (lambda: Money(1.5, "EUR"), lambda: Money(5, "eur")):
    try:
        bad_call()
    except (TypeError, ValueError):
        continue
    raise AssertionError("invalid input must be rejected")
try:
    Money.from_string("twelve EUR")
except ValueError:
    print("bad text rejected")
```

</details>

{{< quiz id="ctor1" q="Why copy a list argument inside __init__?" options="So later changes by the caller do not change the object|Because lists are slow|Python requires it" answer="0" explain="Without a copy the object and the caller share one list, so outside changes leak in." >}}

**Further reading**

- [Python Data Model: Basic customization](https://docs.python.org/3/reference/datamodel.html#basic-customization)
- [Python Library: dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Python Tutorial: Class objects](https://docs.python.org/3/tutorial/classes.html#class-objects)
