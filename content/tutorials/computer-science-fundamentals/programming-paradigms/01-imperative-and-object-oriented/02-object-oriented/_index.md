---
title: "Object-Oriented Programming"
linkTitle: "Object-Oriented Programming"
description: "Learn how objects combine data and behavior, how encapsulation protects rules, and how polymorphism lets different types answer the same call."
weight: 2
---

{{< part "concept" "Why objects" >}}

In **object-oriented programming (OOP)**, a program is a set of **objects**. Each object keeps its own data (*attributes*) and the code that works on that data (*methods*).

The main idea is to keep **data and the rules about that data together**. A bank account object knows its balance, and it also refuses to go below zero. Other code cannot break the rule by accident.

Three words you will meet often:
- **Encapsulation:** hide the data, and offer methods to change it safely.
- **Polymorphism:** different objects answer the same method call in their own way.
- **Inheritance:** a class reuses and extends another class. Use it with care (see *Software Design Principles* later).

A class describes the data and behavior; each object is an instance.

```mermaid
classDiagram
  class Account {
    +balance
    +deposit(amount)
    +withdraw(amount)
  }
  class Savings {
    +rate
    +add_interest()
  }
  Account <|-- Savings
```

{{< part "code" "A class that protects a rule, and polymorphism" >}}

```python {output=auto}
class InsufficientFunds(Exception):
    pass

class Account:
    def __init__(self, owner: str, balance: int = 0) -> None:
        self.owner = owner
        self._balance = balance            # leading _ means "internal"

    @property
    def balance(self) -> int:
        return self._balance

    def deposit(self, amount: int) -> None:
        if amount <= 0:
            raise ValueError("amount must be positive")
        self._balance += amount

    def withdraw(self, amount: int) -> None:
        if amount > self._balance:
            raise InsufficientFunds(f"balance {self._balance}, need {amount}")
        self._balance -= amount

    def __repr__(self) -> str:
        return f"Account({self.owner!r}, balance={self._balance})"

acc = Account("Ana", 100)
acc.deposit(50)
acc.withdraw(30)
print(acc)
try:
    acc.withdraw(500)
except InsufficientFunds as error:
    print("refused:", error)
```

```text {filename="Output"}
Account('Ana', balance=120)
refused: balance 120, need 500
```

Polymorphism: the caller does not care which kind of shape it has.

```python {output=auto}
import math
from abc import ABC, abstractmethod

class Shape(ABC):
    @abstractmethod
    def area(self) -> float: ...

class Circle(Shape):
    def __init__(self, radius: float) -> None:
        self.radius = radius
    def area(self) -> float:
        return math.pi * self.radius ** 2

class Rectangle(Shape):
    def __init__(self, width: float, height: float) -> None:
        self.width, self.height = width, height
    def area(self) -> float:
        return self.width * self.height

for shape in (Circle(1), Rectangle(2, 3)):
    print(type(shape).__name__, round(shape.area(), 2))
```

```text {filename="Output"}
Circle 3.14
Rectangle 6
```

{{< part "ops" "How objects behave in real programs" >}}

- **Class attributes are shared.** A list defined in the class body is shared by **all** instances. Create per-object data in `__init__`.
- **Python does not enforce privacy.** `_balance` is a convention. Another developer can still write `acc._balance = -5`. Code review and tests protect the rule, not the language.
- **Deep inheritance is hard to follow.** When class A extends B, which extends C, which extends D, a change in D can break A. Prefer small classes that **hold** other objects (composition).

```python {output=auto}
class Bad:
    tags = []                    # shared by every instance

a, b = Bad(), Bad()
a.tags.append("x")
print(b.tags)

class Good:
    def __init__(self) -> None:
        self.tags: list[str] = []

c, d = Good(), Good()
c.tags.append("x")
print(d.tags)
```

```text {filename="Output"}
['x']
[]
```

| Symptom | Likely cause | First action |
|---|---|---|
| One object's data appears in another | Mutable class attribute | Move it into `__init__` |
| An object is in an invalid state | A rule is checked in some places, not all | Put the rule in the method that changes the data |
| A change in a parent class breaks many children | Deep inheritance | Use composition, or keep inheritance to one level |

{{< part "impact" "What you can do now" >}}

- Model a thing with a class that protects its own rules.
- Use polymorphism so callers work with an interface, not with each concrete type.
- Avoid the shared class attribute and deep inheritance traps.

{{< callout type="exercise" title="Exercise: A stack that refuses invalid operations" >}}
Write a class `BoundedStack(limit)` with `push(item)`, `pop()` and `__len__`. `push` must raise `OverflowError` when the stack already holds `limit` items. `pop` must raise `IndexError` when the stack is empty. The list that holds the items must be private to each object.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class BoundedStack:
    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._items: list = []

    def push(self, item) -> None:
        if len(self._items) >= self._limit:
            raise OverflowError("stack is full")
        self._items.append(item)

    def pop(self):
        if not self._items:
            raise IndexError("pop from empty stack")
        return self._items.pop()

    def __len__(self) -> int:
        return len(self._items)

a, b = BoundedStack(2), BoundedStack(2)
a.push(1); a.push(2)
assert len(a) == 2 and len(b) == 0
try:
    a.push(3)
except OverflowError:
    pass
else:
    raise AssertionError("expected OverflowError")
assert a.pop() == 2 and a.pop() == 1
try:
    a.pop()
except IndexError:
    pass
else:
    raise AssertionError("expected IndexError")
```

</details>

{{< quiz id="oop1" q="What does encapsulation mean?" options="Keep data and its rules together and hide the data|Copy a class|Use many parent classes" answer="1" explain="An object exposes methods that keep its data valid, and hides the data itself." >}}

**Further reading**

- [Python Tutorial: Classes](https://docs.python.org/3/tutorial/classes.html)
- [Python Library: abc, Abstract Base Classes](https://docs.python.org/3/library/abc.html)
- [Python Language Reference: Data model](https://docs.python.org/3/reference/datamodel.html)
