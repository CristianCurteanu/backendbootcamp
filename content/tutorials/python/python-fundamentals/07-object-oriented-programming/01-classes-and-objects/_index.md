---
title: "Classes and Objects"
linkTitle: "Classes and Objects"
description: "Learn what classes and objects are, how to define a class with data and behavior, and how objects keep related state and logic together in one place."
weight: 1
---

{{< part "concept" "Why classes" >}}

So far you have kept data in variables, lists and dictionaries, and logic in functions. As a program grows, you find that certain data and certain functions always belong together. A bank account has a balance, and the functions `deposit` and `withdraw` must change **that** balance. A **class** puts the data and the functions that work on it into one unit.

- A **class** is a **blueprint**: it describes what data its objects have and what they can do.
- An **object** (or **instance**) is one thing built from the blueprint. Each object has its **own data**.
- The data in an object are its **attributes**. The functions in a class are its **methods**.
- The first parameter of a method is **`self`**: the object that the method works on. Python passes it for you: `account.deposit(10)` calls `Account.deposit(account, 10)`.
- Special methods with double underscores (`__init__`, `__repr__`) let your class work with the language. `__init__` sets up a new object. `__repr__` says how the object is shown when you print it for debugging.

Use a class when you have **state that changes over time** and **rules about changing it** (an account, a shopping cart, a connection, a job). For plain records with no behaviour, a `dataclass` is shorter.

A class is the blueprint, and each object is an instance with its own data.

```mermaid
flowchart LR
  K["class Account (blueprint)"] --> A1["object: Ann, balance 10"]
  K --> A2["object: Bo, balance 99"]
```

{{< part "code" "A first class" >}}

```python {output=auto}
class Account:
    def __init__(self, owner: str, balance: float = 0.0) -> None:
        self.owner = owner
        self.balance = balance

    def deposit(self, amount: float) -> None:
        if amount <= 0:
            raise ValueError("deposit must be positive")
        self.balance += amount

    def withdraw(self, amount: float) -> None:
        if amount > self.balance:
            raise ValueError("insufficient funds")
        self.balance -= amount

    def __repr__(self) -> str:
        return f"Account(owner={self.owner!r}, balance={self.balance})"

ada = Account("Ada", 100)
bob = Account("Bob")
ada.deposit(50)
bob.deposit(10)
print(ada, bob)
print(ada.balance, bob.balance)                  # each object has its own data

try:
    ada.withdraw(500)
except ValueError as error:
    print("ValueError:", error)

print(type(ada).__name__, isinstance(ada, Account), ada is bob)
print(Account.deposit is not None, ada.deposit.__self__ is ada)
```

```text {filename="Output"}
Account(owner='Ada', balance=150) Account(owner='Bob', balance=10.0)
150 10.0
ValueError: insufficient funds
Account True False
True True
```

- Two objects of the same class do not share balances. The **class** holds the methods, and each **object** holds its data.
- The rule "a balance cannot go below zero" lives **inside** the class, so no other code can forget it.

A `dataclass` writes `__init__`, `__repr__` and `__eq__` for you, which suits simple records:

```python {output=auto}
from dataclasses import dataclass, field

@dataclass
class Order:
    id: int
    customer: str
    items: list[str] = field(default_factory=list)      # a new list for each object

    def add(self, item: str) -> None:
        self.items.append(item)

first = Order(1, "ann")
second = Order(1, "ann")
first.add("pen")
print(first, second)
print(first == second, Order(1, "ann") == Order(1, "ann"))
```

```text {filename="Output"}
Order(id=1, customer='ann', items=['pen']) Order(id=1, customer='ann', items=[])
False True
```

{{< part "ops" "Designing classes that last" >}}

- **Keep the invariants inside the class.** An invariant is a rule that must always hold, for example "the balance is never negative". If all changes go through methods that check the rule, it cannot be broken by accident.
- **A class should have one reason to change.** A class that reads files, calculates prices and sends email is three classes. Small classes are easier to test and to replace.
- **Do not make everything a class.** A function is simpler for a calculation with no state. Python is not Java: a module with functions is often the better design.
- **Mutable shared state is the main risk.** Objects are passed by reference, so two parts of the program can change the same object. Copy when you need independence, or make objects immutable (`@dataclass(frozen=True)`).
- **Give a good `__repr__`.** It shows in logs, tracebacks and the debugger. It should show enough to identify the object, and **never a secret** such as a password or token.
- **Memory.** Every object has overhead. Millions of small objects use much more memory than a list of tuples. For large data, think about `__slots__`, tuples, or arrays.
- **Equality and hashing.** By default two objects are equal only if they are the same object. A `dataclass` compares by value. If you define `__eq__` yourself, think also about `__hash__`.
- **Test through the public methods.** Tests that call `deposit` and `withdraw` and check `balance` keep working when you change the inside.

| Symptom | Likely cause | First action |
|---|---|---|
| `TypeError: missing 1 required positional argument: 'self'` | A method was called on the class and not on an object | Create an object first |
| `AttributeError: 'Account' object has no attribute 'x'` | A typo, or the attribute was never set | Set it in `__init__` |
| Two objects change together | They share a mutable attribute | Create a new list or dict for each object |
| `print(obj)` shows `<__main__.Account object at 0x...>` | No `__repr__` | Define `__repr__` |

{{< part "impact" "What you can do now" >}}

- Define classes with attributes and methods, and create objects from them.
- Keep state and its rules together, and use `__repr__` and dataclasses.
- Decide when a class helps and when a function is enough.

{{< callout type="exercise" title="Exercise: A bounded counter" >}}
Write a class `Counter` with a maximum. `Counter(maximum)` starts at 0. `increment()` adds 1 and raises `OverflowError` if the maximum would be passed. `reset()` sets it back to 0. A `value` attribute holds the current number. Define `__repr__`. Show that two counters are independent.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class Counter:
    def __init__(self, maximum: int) -> None:
        if maximum < 1:
            raise ValueError("maximum must be at least 1")
        self.maximum = maximum
        self.value = 0

    def increment(self) -> None:
        if self.value >= self.maximum:
            raise OverflowError("counter is full")
        self.value += 1

    def reset(self) -> None:
        self.value = 0

    def __repr__(self) -> str:
        return f"Counter(value={self.value}, maximum={self.maximum})"

a, b = Counter(2), Counter(5)
a.increment()
a.increment()
b.increment()
assert (a.value, b.value) == (2, 1)
try:
    a.increment()
except OverflowError:
    print("full:", a)
else:
    raise AssertionError("expected OverflowError")
a.reset()
assert a.value == 0 and b.value == 1
assert repr(b) == "Counter(value=1, maximum=5)"
```

</details>

{{< quiz id="cls1" q="What does self refer to inside a method?" options="The object that the method was called on|The class|The module" answer="0" explain="Python passes the object as the first argument, and by convention it is named self." >}}

**Further reading**

- [Python Tutorial: Classes](https://docs.python.org/3/tutorial/classes.html)
- [Python Data Model](https://docs.python.org/3/reference/datamodel.html)
- [Python Library: dataclasses](https://docs.python.org/3/library/dataclasses.html)
