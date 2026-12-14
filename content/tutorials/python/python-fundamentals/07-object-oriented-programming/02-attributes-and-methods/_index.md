---
title: "Attributes and Methods"
linkTitle: "Attributes and Methods"
description: "Learn the difference between instance and class attributes, instance, class and static methods, properties, and special methods that make objects feel built in."
weight: 2
---

{{< part "concept" "Why the kind of attribute and method matters" >}}

Python gives you several places to put data and behaviour, and each has a different purpose:

- An **instance attribute** (`self.balance = 0`) belongs to **one object**.
- A **class attribute** (written in the class body) belongs to the **class** and is **shared** by all objects. It fits constants and counters.
- An **instance method** (`def deposit(self, ...)`) works on one object.
- A **class method** (`@classmethod`, first parameter `cls`) works on the class. It is often used as an **alternative constructor**.
- A **static method** (`@staticmethod`, no `self` or `cls`) is a plain function placed inside the class because it belongs to the topic.
- A **property** (`@property`) looks like an attribute, but runs code. You can calculate a value on demand, or validate when it is set.
- **Special (dunder) methods** such as `__len__`, `__iter__`, `__eq__`, `__str__` and `__contains__` let your objects work with `len()`, `for`, `==`, `print()` and `in`.

Attribute lookup goes **object first, then class**. This is why a class attribute can be read from an object, and why assigning through an object creates a **new instance attribute** that hides the class one.

{{< part "code" "Attributes, methods and special methods" >}}

```python {output=auto}
class Cart:
    currency = "EUR"                                   # class attribute: shared
    created = 0

    def __init__(self) -> None:
        self._items: list[tuple[str, float]] = []      # instance attribute
        Cart.created += 1

    def add(self, name: str, price: float) -> None:
        self._items.append((name, price))

    @property
    def total(self) -> float:                          # calculated, read like an attribute
        return round(sum(price for _, price in self._items), 2)

    @classmethod
    def from_pairs(cls, pairs):                        # an alternative constructor
        cart = cls()
        for name, price in pairs:
            cart.add(name, price)
        return cart

    @staticmethod
    def is_valid_price(price: float) -> bool:          # no self, no cls
        return price >= 0

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self):
        return (name for name, _ in self._items)

    def __contains__(self, name: str) -> bool:
        return name in list(self)

    def __repr__(self) -> str:
        return f"Cart({len(self)} items, {self.total} {self.currency})"

cart = Cart.from_pairs([("pen", 1.5), ("ink", 4.25)])
print(cart, len(cart), list(cart), "pen" in cart, Cart.is_valid_price(-1))
print(cart.total, Cart.created, cart.currency)

other = Cart()
other.currency = "USD"                                 # creates an instance attribute
print(other.currency, cart.currency, Cart.currency, "currency" in vars(other))
```

```text {filename="Output"}
Cart(2 items, 5.75 EUR) 2 ['pen', 'ink'] True False
5.75 1 EUR
USD EUR EUR True
```

A mutable class attribute is shared by all objects, which is a common bug:

```python {output=auto}
class Team:
    members = []                                       # shared by all teams (a bug)

    def add(self, name):
        self.members.append(name)

class FixedTeam:
    def __init__(self):
        self.members = []                              # one list for each object

    def add(self, name):
        self.members.append(name)

a, b = Team(), Team()
a.add("ann")
print(b.members)

c, d = FixedTeam(), FixedTeam()
c.add("ann")
print(d.members)

class Circle:
    def __init__(self, radius):
        self.radius = radius

    @property
    def area(self):
        return round(3.14159 * self.radius ** 2, 2)

circle = Circle(2)
print(circle.area)
circle.radius = 3
print(circle.area)                                     # recalculated: it is never out of date
```

```text {filename="Output"}
['ann']
[]
12.57
28.27
```

{{< part "ops" "Choosing and using them" >}}

- **Never use a mutable class attribute for per-object data.** Lists and dictionaries in the class body are shared. Create them in `__init__`.
- **Use `@property` for derived values** (`total`, `area`), so they are always current and there is no second copy to keep in sync. Use it also to **validate on assignment** (next lessons).
- **A property that is slow or has side effects surprises the reader.** Readers expect an attribute to be fast and harmless. Make it a method (`calculate_total()`) when it does real work.
- **Use `@classmethod` for alternative constructors** (`from_dict`, `from_file`). It also works correctly with subclasses, because `cls` is the subclass.
- **Use `@staticmethod` sparingly.** If a function does not need the class or the object, it can usually be a plain function in the module.
- **Implement special methods that match what the object is.** A collection gets `__len__`, `__iter__` and `__contains__`. Do not add `__add__` or `__eq__` unless the meaning is natural. Define `__eq__` and `__hash__` together.
- **Class-level counters are shared state.** In a web server with many threads, `Cart.created += 1` is not thread-safe. For counters use a lock, or an atomic tool, or keep the count outside Python.
- **Use `vars(obj)` and `dir(obj)` for debugging.** They show what attributes an object really has.

| Symptom | Likely cause | First action |
|---|---|---|
| All objects show the same list | A mutable class attribute | Create the list in `__init__` |
| `AttributeError: property 'x' of 'Y' object has no setter` | A property without a setter | Add a setter, or change the underlying attribute |
| `len(obj)` raises `TypeError` | No `__len__` | Define `__len__` |
| A class attribute did not change for one object | An instance attribute with the same name hides it | Check `vars(obj)` |

{{< part "impact" "What you can do now" >}}

- Choose between instance attributes, class attributes, and instance, class and static methods.
- Use properties for derived and validated values, and special methods to make objects work with Python syntax.
- Avoid the shared-mutable-class-attribute bug.

{{< callout type="exercise" title="Exercise: A playlist that behaves like a collection" >}}
Write a class `Playlist` that holds song titles. It supports `add(title)`, `len(playlist)`, `title in playlist` and iteration in the order added. Titles are not duplicated: `add` ignores a title that is already in the list. Add a **class method** `Playlist.from_text(text)` that builds a playlist from lines of text and ignores blank lines. `repr` should look like `Playlist(2 songs)`, and `Playlist(1 song)` for a single song.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class Playlist:
    def __init__(self) -> None:
        self._titles: list[str] = []

    def add(self, title: str) -> None:
        if title not in self._titles:
            self._titles.append(title)

    @classmethod
    def from_text(cls, text: str) -> "Playlist":
        playlist = cls()
        for line in text.splitlines():
            if line.strip():
                playlist.add(line.strip())
        return playlist

    def __len__(self) -> int:
        return len(self._titles)

    def __contains__(self, title: str) -> bool:
        return title in self._titles

    def __iter__(self):
        return iter(self._titles)

    def __repr__(self) -> str:
        count = len(self)
        return f"Playlist({count} song{'s' if count != 1 else ''})"

playlist = Playlist.from_text("Blue\n\nGreen\nBlue\n")
assert len(playlist) == 2
assert list(playlist) == ["Blue", "Green"]
assert "Green" in playlist and "Red" not in playlist
assert repr(playlist) == "Playlist(2 songs)"
assert repr(Playlist.from_text("Solo")) == "Playlist(1 song)"
assert len(Playlist()) == 0
print(playlist)
```

</details>

{{< quiz id="attr1" q="What does a class attribute with a list value cause?" options="All objects share the same list|Each object gets its own list|A syntax error" answer="0" explain="A class attribute is created once and shared, so a list there is the same list for every object." >}}

**Further reading**

- [Python Tutorial: Class and instance variables](https://docs.python.org/3/tutorial/classes.html#class-and-instance-variables)
- [Python Library: property](https://docs.python.org/3/library/functions.html#property)
- [Python Data Model: Special method names](https://docs.python.org/3/reference/datamodel.html#special-method-names)
