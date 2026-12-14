---
title: "Variables and Types"
linkTitle: "Variables and Types"
description: "Learn how Python names point to values, the core data types, how to convert between them, and why mutable and immutable values behave differently."
weight: 4
---

{{< part "concept" "Why names and types matter" >}}

A program works on data, and a **variable** is a name for a piece of data. In Python a variable is not a box that holds a value. It is a **label that points to a value** (an object in memory). The assignment `x = 5` makes the name `x` point to the integer `5`. Assigning to `x` again moves the label. It does not change the old value.

Every value has a **type** that decides what you can do with it. The basic types are:
- `int` whole numbers, of any size, and `float` numbers with a decimal point.
- `str` text, `bool` (`True` or `False`), and `None`, a special value that means "nothing here".
- `list`, `tuple`, `dict` and `set` hold several values (module 3).

Types are **checked when the code runs**, not before (**dynamic typing**), but they are **strict**: Python will not guess, so `"5" + 5` is an error. You convert on purpose, with `int()`, `float()`, `str()` and `bool()`.

The second important idea is **mutability**. An **immutable** value (numbers, strings, tuples) can never change, so operations create new values. A **mutable** value (lists, dictionaries, sets) can be changed in place, and every name that points to it sees the change.

A variable is a name that points to an object, and the object has the type.

```mermaid
flowchart LR
  a["name: a"] --> O1["int object 42"]
  b["name: b"] --> O1
  c["name: c"] --> O2["str object 'hi'"]
```

{{< part "code" "Names, types and conversions" >}}

```python {output=auto}
count = 3                 # int
price = 19.99             # float
title = "Backend"         # str
active = True             # bool
nothing = None            # NoneType

for value in (count, price, title, active, nothing):
    print(repr(value).ljust(10), type(value).__name__)

print(int("42") + 1, float("2.5") * 2, str(7) + "!", bool(""), bool("text"))
print(0.1 + 0.2 == 0.3, abs((0.1 + 0.2) - 0.3) < 1e-9)
print(2 ** 100)           # integers never overflow

try:
    "5" + 5
except TypeError as error:
    print("TypeError:", error)
```

```text {filename="Output"}
3          int
19.99      float
'Backend'  str
True       bool
None       NoneType
43 5.0 7! False True
False True
1267650600228229401496703205376
TypeError: can only concatenate str (not "int") to str
```

- `repr()` shows a value as code. `type(x).__name__` gives the type's name.
- `0.1 + 0.2` is not exactly `0.3`, because computers store decimals in binary. **Compare floats with a tolerance**, and use `decimal.Decimal` for money.

Now the difference between labels and values:

```python {output=auto}
a = [1, 2, 3]
b = a                     # b is a second label for the same list
b.append(4)
print("a:", a, "| same object:", a is b)

c = list(a)               # a copy: a new list
c.append(5)
print("a:", a, "| c:", c)

x = "hello"
y = x
x = x + "!"               # a string cannot change, so x now points to a new string
print("x:", x, "| y:", y)

print(id(a) == id(b), id(a) == id(c))
```

```text {filename="Output"}
a: [1, 2, 3, 4] | same object: True
a: [1, 2, 3, 4] | c: [1, 2, 3, 4, 5]
x: hello! | y: hello
True False
```

- `b = a` does **not** copy. Both names point to one list, so a change through `b` shows in `a`.
- Strings are immutable. `x + "!"` creates a new string, and `y` still has the old one.

{{< part "ops" "Pitfalls that cause real bugs" >}}

- **Shared mutable values.** Passing a list to a function, or storing it in two places, shares it. Copy it (`list(a)`, `a.copy()`) when you need an independent value. This is a common cause of "my data changed by itself".
- **Mutable default arguments.** A default value such as `def add(item, bucket=[])` is created once and shared by all calls. Use `None` as the default instead (module 4).
- **Floats for money.** Binary floats cannot store `0.10` exactly. Use `Decimal` or integer cents.
- **Truthiness.** Empty values (`0`, `""`, `[]`, `{}`, `None`) count as false in conditions. This is useful, but `if value:` treats `0` and `None` the same, which can hide a bug. Use `is None` when you mean "missing".
- **Input is always text.** Data from files, forms and the network arrives as `str`. Convert it, and handle the case when it is invalid.
- **Type hints** (`count: int = 3`) document intent and let tools such as `mypy` find mistakes before the program runs. Python itself does not enforce them.

| Symptom | Likely cause | First action |
|---|---|---|
| A list changes "by itself" | Two names share one list | Copy it where independence is needed |
| `TypeError: can only concatenate str` | Mixed text and number | Convert with `str()` or use an f-string |
| `0.1 + 0.2 != 0.3` | Binary floating point | Compare with a tolerance, or use `Decimal` |

{{< part "impact" "What you can do now" >}}

- Explain that a name points to a value, and predict what a copy does and does not share.
- Use the basic types, convert between them, and handle the float problem.
- Avoid bugs from mutable sharing, and from using truthiness when you mean `None`.

{{< callout type="exercise" title="Exercise: Copy or share?" >}}
Write `add_item(items, item)` that returns a **new** list with the item added, without changing the list that the caller passed in. Show that the original is unchanged, and that your function result is a different object. Then write `is_missing(value)` that returns `True` only for `None` (not for `0` or `""`).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def add_item(items: list, item) -> list:
    return [*items, item]

def is_missing(value) -> bool:
    return value is None

original = [1, 2, 3]
result = add_item(original, 4)
assert original == [1, 2, 3]
assert result == [1, 2, 3, 4]
assert result is not original
assert is_missing(None) is True
assert is_missing(0) is False and is_missing("") is False and is_missing([]) is False
print(original, result)
```

</details>

{{< quiz id="py4" q="After b = a, where a is a list, what does b.append(1) do?" options="It changes the list that both a and b point to|It changes only b|It creates a copy first" answer="0" explain="The assignment makes a second label for the same list, so both names see the change." >}}

**Further reading**

- [Python Tutorial: Numbers, strings and lists](https://docs.python.org/3/tutorial/introduction.html)
- [Python Data Model](https://docs.python.org/3/reference/datamodel.html)
- [Python Library: Built-in types](https://docs.python.org/3/library/stdtypes.html)
