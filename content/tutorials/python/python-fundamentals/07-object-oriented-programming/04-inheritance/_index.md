---
title: "Inheritance"
linkTitle: "Inheritance"
description: "Learn how a class can reuse and extend another with inheritance, how super and method resolution order work, and when composition is the better choice."
weight: 4
---

{{< part "concept" "Why inheritance" >}}

Sometimes a new class is "a kind of" an existing one: a `SavingsAccount` is an `Account`, with extra features. **Inheritance** lets the new class (the **child** or subclass) **get all attributes and methods of the old one** (the **parent** or base class), and then add or change what is different.

- `class Child(Parent):` creates the child.
- **Overriding:** a method with the same name in the child replaces the parent's version for child objects.
- **`super()`** gives access to the parent's version. A child's `__init__` must call `super().__init__(...)` to set up the parent's part.
- `isinstance(obj, Parent)` is true for objects of the child too, so code written for the parent works for every child. This is the base of polymorphism (next lesson).
- With **several parents** (multiple inheritance) Python decides the lookup order by the **MRO** (method resolution order), shown by `Child.__mro__`.
- An **abstract base class** (`abc.ABC`) defines methods that every child **must** provide. Python refuses to create an object of a class that still has abstract methods.

Inheritance models **"is a"**. For **"has a"** (a car has an engine) use **composition**: keep the other object in an attribute. Composition is more flexible, and it is often the better choice.

A subclass inherits from its parent and may override methods.

```mermaid
flowchart TD
  A["Animal: name, speak()"] --> D["Dog: overrides speak()"]
  A --> C["Cat: overrides speak()"]
```

{{< part "code" "Extend, override and use super" >}}

```python {output=auto}
class Account:
    def __init__(self, owner: str, balance: float = 0.0) -> None:
        self.owner = owner
        self.balance = balance

    def deposit(self, amount: float) -> None:
        self.balance += amount

    def describe(self) -> str:
        return f"{self.owner}: {self.balance:.2f}"

class SavingsAccount(Account):
    def __init__(self, owner: str, balance: float = 0.0, rate: float = 0.02) -> None:
        super().__init__(owner, balance)                 # set up the parent's part
        self.rate = rate

    def add_interest(self) -> None:
        self.deposit(self.balance * self.rate)

    def describe(self) -> str:                           # override, and extend the parent's version
        return super().describe() + f" (rate {self.rate:.0%})"

plain = Account("Ann", 100)
savings = SavingsAccount("Bob", 200, 0.05)
savings.add_interest()
print(plain.describe())
print(savings.describe())
print(isinstance(savings, Account), isinstance(plain, SavingsAccount), issubclass(SavingsAccount, Account))
print([cls.__name__ for cls in SavingsAccount.__mro__])
```

```text {filename="Output"}
Ann: 100.00
Bob: 210.00 (rate 5%)
True False True
['SavingsAccount', 'Account', 'object']
```

Abstract base classes force children to implement a method:

```python {output=auto}
from abc import ABC, abstractmethod

class Shape(ABC):
    @abstractmethod
    def area(self) -> float: ...

    def describe(self) -> str:                            # shared behaviour
        return f"{type(self).__name__} with area {self.area():.2f}"

class Square(Shape):
    def __init__(self, side: float) -> None:
        self.side = side

    def area(self) -> float:
        return self.side ** 2

class Incomplete(Shape):
    pass

print(Square(3).describe())
try:
    Incomplete()
except TypeError as error:
    print("TypeError:", error)

class Logger:
    def log(self, message):
        return f"LOG {message}"

class Timestamped:
    def log(self, message):
        return f"[t] {message}"

class Service(Timestamped, Logger):                       # the MRO decides which log() is used
    pass

print(Service().log("hi"), [c.__name__ for c in Service.__mro__])

class Engine:
    def start(self):
        return "engine on"

class Car:
    def __init__(self):
        self.engine = Engine()                            # composition: a car has an engine

    def start(self):
        return self.engine.start()

print(Car().start())
```

```text {filename="Output"}
Square with area 9.00
TypeError: Can't instantiate abstract class Incomplete without an implementation for abstract method 'area'
[t] hi ['Service', 'Timestamped', 'Logger', 'object']
engine on
```

{{< part "ops" "Using inheritance carefully" >}}

- **Prefer composition.** Deep inheritance trees are hard to understand and change: a change in the parent can break every child. If the relation is not clearly "is a", keep an object inside instead.
- **Do not inherit only to reuse code.** A `Stack` is not a `list`. If you inherit from `list`, users can call `insert` and `sort` on your stack. Hold a list inside and expose the operations you want.
- **A child must keep the promises of the parent** (the Liskov substitution principle). Code that works with an `Account` must work with a `SavingsAccount`. A child that raises errors the parent never raises, or refuses a valid input, breaks this.
- **Always call `super().__init__()`** in a child's constructor. With several parents use `super()` everywhere, so that the MRO calls each parent once.
- **Keep the hierarchy shallow:** one or two levels. When you need many, use **abstract base classes** or `typing.Protocol` to describe the interface, and compose the behaviour.
- **Mixins** (small classes that add one behaviour, such as `Timestamped`) are a common use of multiple inheritance. Keep them free of their own state, and put them **before** the main base class.
- **Inherited bugs and security fixes.** Code that you inherit from a library can change in a new version. Pin the library version, and test your subclasses.
- **Check `isinstance` rarely.** Many `isinstance` checks signal that the behaviour should be a method of the classes themselves (polymorphism).

| Symptom | Likely cause | First action |
|---|---|---|
| `AttributeError` for a parent attribute | The child's `__init__` did not call `super().__init__` | Call it |
| `TypeError: Can't instantiate abstract class` | A child did not implement every abstract method | Implement the missing methods |
| An unexpected method runs | Multiple inheritance and the MRO | Print `Class.__mro__`, reorder the bases |
| A change in the parent breaks many children | A deep, tightly coupled hierarchy | Prefer composition |

{{< part "impact" "What you can do now" >}}

- Write subclasses that override and extend behaviour with `super()`.
- Use abstract base classes to define what children must implement, and read the MRO.
- Choose composition when "is a" does not clearly hold, and keep hierarchies shallow.

{{< callout type="exercise" title="Exercise: Notification channels" >}}
Define an abstract class `Channel` with an abstract method `send(message)` that returns a string, and a normal method `broadcast(messages)` that returns the list of results of `send` for each message. Create `EmailChannel(address)` (returns `"email to <address>: <message>"`) and `SmsChannel(number)` (returns `"sms to <number>: <message>"`, but cut the message to 10 characters). Show that `Channel()` cannot be created.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from abc import ABC, abstractmethod

class Channel(ABC):
    @abstractmethod
    def send(self, message: str) -> str: ...

    def broadcast(self, messages: list[str]) -> list[str]:
        return [self.send(message) for message in messages]

class EmailChannel(Channel):
    def __init__(self, address: str) -> None:
        self.address = address

    def send(self, message: str) -> str:
        return f"email to {self.address}: {message}"

class SmsChannel(Channel):
    def __init__(self, number: str) -> None:
        self.number = number

    def send(self, message: str) -> str:
        return f"sms to {self.number}: {message[:10]}"

try:
    Channel()
except TypeError:
    print("abstract class cannot be created")
else:
    raise AssertionError("expected TypeError")

email = EmailChannel("a@example.org")
sms = SmsChannel("555-0100")
assert email.send("hello") == "email to a@example.org: hello"
assert sms.send("a very long message") == "sms to 555-0100: a very lon"
assert sms.broadcast(["one", "two"]) == ["sms to 555-0100: one", "sms to 555-0100: two"]
assert isinstance(email, Channel) and isinstance(sms, Channel)
```

</details>

{{< quiz id="inh1" q="What does super().__init__() do in a child constructor?" options="It runs the parent's constructor so the parent's attributes are set up|It deletes the parent|It creates a new class" answer="0" explain="A child must initialise the parent's part of the object, and super gives access to it." >}}

**Further reading**

- [Python Tutorial: Inheritance](https://docs.python.org/3/tutorial/classes.html#inheritance)
- [Python Library: abc, Abstract Base Classes](https://docs.python.org/3/library/abc.html)
- [The Python 2.3 Method Resolution Order](https://docs.python.org/3/howto/mro.html)
