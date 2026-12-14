---
title: "Encapsulation"
linkTitle: "Encapsulation"
description: "Learn how to hide internal details behind a small public interface, use naming conventions and properties to protect data, and keep object invariants safe."
weight: 6
---

{{< part "concept" "Why encapsulation" >}}

**Encapsulation** means that an object **keeps its internal data private and offers a small, safe public interface**. Users of the class call methods and do not reach into its fields. This gives you two things:
- **Protection.** The class can guarantee its rules (the balance is never negative), because nobody can set the balance to anything they like.
- **Freedom to change.** You can change how the data is stored inside, and the code that uses the class keeps working, because it only knew the public interface.

Python does not have `private` and `public` keywords. It uses **conventions**, and a little help from the language:
- A name with **one leading underscore** (`_balance`) means "internal, do not touch". Nothing stops you, but everyone agrees.
- A name with **two leading underscores** (`__secret`) is **name-mangled**: Python renames it to `_ClassName__secret`, to avoid clashes with names in subclasses. It is not real security.
- A **property** exposes an attribute for reading, and can **validate on writing**. Without a setter it is **read-only**.
- **Immutable objects** (a frozen dataclass, a tuple) cannot be changed at all after creation.

"We are all consenting adults": the conventions trust the programmer, and the language does not lock the door.

{{< part "code" "Hide the data, expose the rules" >}}

```python {output=auto}
class Account:
    def __init__(self, owner: str, balance: float = 0.0) -> None:
        self._owner = owner
        self._balance = 0.0
        self.deposit(balance)

    @property
    def balance(self) -> float:                       # read-only: there is no setter
        return self._balance

    def deposit(self, amount: float) -> None:
        if amount < 0:
            raise ValueError("deposit must not be negative")
        self._balance += amount

    def withdraw(self, amount: float) -> None:
        if amount > self._balance:
            raise ValueError("insufficient funds")
        self._balance -= amount

account = Account("Ada", 100)
account.withdraw(30)
print(account.balance)

try:
    account.balance = 1_000_000                       # the public interface refuses this
except AttributeError as error:
    print("AttributeError:", error)

account._balance = 5                                  # the convention is only a request, not a lock
print(account.balance)

class Vault:
    def __init__(self):
        self.__code = 1234                            # name mangling

print(hasattr(Vault(), "__code"), "_Vault__code" in vars(Vault()))
```

```text {filename="Output"}
70.0
AttributeError: property 'balance' of 'Account' object has no setter
5
False True
```

A property can also **validate on assignment**, and a frozen dataclass cannot change at all:

```python {output=auto}
from dataclasses import FrozenInstanceError, dataclass

class Temperature:
    def __init__(self, celsius: float) -> None:
        self.celsius = celsius                        # goes through the setter below

    @property
    def celsius(self) -> float:
        return self._celsius

    @celsius.setter
    def celsius(self, value: float) -> None:
        if value < -273.15:
            raise ValueError("below absolute zero")
        self._celsius = value

    @property
    def fahrenheit(self) -> float:                    # a derived value
        return self._celsius * 9 / 5 + 32

t = Temperature(100)
print(t.fahrenheit)
t.celsius = 0
print(t.fahrenheit)
try:
    t.celsius = -300
except ValueError as error:
    print("ValueError:", error)

@dataclass(frozen=True)
class Point:
    x: int
    y: int

p = Point(1, 2)
try:
    p.x = 5
except FrozenInstanceError:
    print("frozen: cannot change x")
print({p: "can be a dictionary key"})
```

```text {filename="Output"}
212.0
32.0
ValueError: below absolute zero
frozen: cannot change x
{Point(x=1, y=2): 'can be a dictionary key'}
```

{{< part "ops" "Encapsulation in real systems" >}}

- **Make the public interface small.** Every public method and attribute is a promise. The smaller it is, the more freedom you keep. Start private (`_name`), and make something public only when needed.
- **Do not write getters and setters for everything.** In Python, start with a plain attribute. If you later need validation or a calculation, change it into a property. The code that uses `obj.x` does not change. This is a major reason why plain attributes are fine at first.
- **Protect invariants.** Validate in the constructor and in every setter or method that changes the data. A class that allows an invalid state somewhere will have that state in production.
- **Return copies or immutable views of internal collections.** If `get_items()` returns the internal list, the caller can change it. Return `tuple(self._items)` or a copy.
- **Immutable objects are the safest to share,** in threads and between functions. Use `frozen=True`, tuples and `frozenset` for values that should not change, such as configuration, money amounts and keys.
- **Underscore is not security.** Anyone can read `_balance` or `_Vault__code`. Do not use encapsulation to protect secrets. Secrets belong in a secrets manager, and checks for permission belong on the server.
- **Do not log or print private data by accident.** A default `__repr__` of a dataclass shows all fields, including tokens. Use `field(repr=False)` for secrets.
- **Tests should use the public interface.** If a test needs `_balance`, the class probably lacks a method that the test is really asking for.
- **Document the interface.** Write what each public method does and raises. The leading underscore means: "not documented, may change without notice".

| Symptom | Likely cause | First action |
|---|---|---|
| `AttributeError: property 'x' of 'Y' object has no setter` | A read-only property | Use the method that changes it, or add a setter with validation |
| A caller broke an invariant | Direct access to an internal field | Make it private, and add a method that checks the rule |
| The internal list changed outside | A method returned the internal list | Return a copy or a tuple |
| A secret appears in logs | A default `__repr__` shows every field | Use `field(repr=False)` |

{{< part "impact" "What you can do now" >}}

- Hide internal data behind a public interface, with underscore conventions and properties.
- Validate on assignment, make attributes read-only, and use frozen dataclasses for immutable values.
- Know that encapsulation protects invariants and not secrets, and return copies of internal collections.

{{< callout type="exercise" title="Exercise: A safe shopping basket" >}}
Write a class `Basket` whose items are stored in a private list. `add(name, quantity)` raises `ValueError` if the quantity is not a positive integer. `items` is a **read-only property** that returns a tuple of `(name, quantity)` pairs (so that the caller cannot change the basket by changing the result). `total_quantity` is a property that adds all quantities. Show that changing the returned tuple, or assigning to `items`, does not change the basket.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class Basket:
    def __init__(self) -> None:
        self._items: list[tuple[str, int]] = []

    def add(self, name: str, quantity: int) -> None:
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
            raise ValueError("quantity must be a positive integer")
        self._items.append((name, quantity))

    @property
    def items(self) -> tuple[tuple[str, int], ...]:
        return tuple(self._items)

    @property
    def total_quantity(self) -> int:
        return sum(quantity for _, quantity in self._items)

basket = Basket()
basket.add("pen", 2)
basket.add("ink", 1)
assert basket.items == (("pen", 2), ("ink", 1))
assert basket.total_quantity == 3
snapshot = basket.items
try:
    snapshot[0] = ("x", 1)
except TypeError:
    pass
else:
    raise AssertionError("the tuple must be immutable")
try:
    basket.items = ()
except AttributeError:
    pass
else:
    raise AssertionError("items must be read-only")
assert basket.total_quantity == 3
for bad in (0, -1, 1.5, True):
    try:
        basket.add("bad", bad)
    except ValueError:
        continue
    raise AssertionError(f"{bad!r} must be rejected")
print("basket protected:", basket.items)
```

</details>

{{< quiz id="enc1" q="What does a single leading underscore on a name mean in Python?" options="It is internal by convention, but not enforced|It is truly private|It is a constant" answer="0" explain="Python trusts the programmer. The underscore is a request not to use the name from outside." >}}

**Further reading**

- [Python Tutorial: Private variables](https://docs.python.org/3/tutorial/classes.html#private-variables)
- [Python Library: property](https://docs.python.org/3/library/functions.html#property)
- [Python Library: dataclasses, frozen instances](https://docs.python.org/3/library/dataclasses.html#frozen-instances)
