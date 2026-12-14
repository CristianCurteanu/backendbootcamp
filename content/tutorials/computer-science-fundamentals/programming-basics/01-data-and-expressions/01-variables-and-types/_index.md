---
title: "Variables and Types"
linkTitle: "Variables and Types"
description: "Learn what a variable is, how values get types, how to convert between types, and how the most common type mistakes show up in real programs."
weight: 1
---

{{< part "concept" "Why programs need names and types" >}}

A **variable** is a name that points to a value. Without names, you would repeat the same number or text everywhere, and nobody could read the code.

A **type** tells the computer what a value is: a whole number, a decimal number, text, or yes/no. The type decides which operations are allowed. You can add two numbers. You cannot add a number to a word.

Python checks types **while the program runs** (*dynamic typing*). Languages like Java and C# check them **before** it runs (*static typing*). Both ways need you to know the types of your values.

A name is bound to a value, and the value has a type.

```mermaid
flowchart LR
  n["name: count"] --> v["value: 42"]
  v --> t["type: int"]
```

{{< part "code" "Create, check and convert values" >}}

```python {output=auto}
name = "Ana"            # str: text
age = 31                # int: whole number
height = 1.68           # float: decimal number
is_admin = False        # bool: True or False
nickname = None         # NoneType: "no value"

for value in (name, age, height, is_admin, nickname):
    print(f"{value!r:8} -> {type(value).__name__}")

print(int("42") + 1)            # text to number
print(str(42) + "!")            # number to text
print(float("3.5") * 2)
print(isinstance(age, int))
print(f"{name} is {age} years old")
```

```text {filename="Output"}
'Ana'    -> str
31       -> int
1.68     -> float
False    -> bool
None     -> NoneType
43
42!
7.0
True
Ana is 31 years old
```

- `=` **assigns**: it makes the name on the left point to the value on the right.
- `type(value)` shows the type. `isinstance(value, int)` checks it.
- `int(...)`, `float(...)` and `str(...)` **convert** a value to another type. The original value does not change.
- An *f-string* (`f"..."`) puts values into text.

Mixing types without converting is an error:

```python {expect=error}
print("age: " + 31)
```

```text {filename="Output"}
TypeError: can only concatenate str (not "int") to str
```

{{< part "ops" "What goes wrong in real programs" >}}

Most type bugs come from **data that arrives as text**: user input, a file, a URL parameter, a JSON field. Convert it as soon as it enters your program, and check that the conversion works.

```python {output=auto}
raw = "42"
print(raw * 2)               # text repeated, not doubled
print(int(raw) * 2)          # number doubled

print(0.1 + 0.2)             # decimal numbers are approximate
print(0.1 + 0.2 == 0.3)
print(abs((0.1 + 0.2) - 0.3) < 1e-9)

try:
    int("forty-two")
except ValueError as error:
    print("ValueError:", error)
```

```text {filename="Output"}
4242
84
0.30000000000000004
False
True
ValueError: invalid literal for int() with base 10: 'forty-two'
```

| Symptom | Likely cause | First action |
|---|---|---|
| `TypeError: can only concatenate str` | Text and number mixed | Convert with `str()` or `int()` |
| `ValueError: invalid literal for int()` | Text is not a number | Validate before converting, or catch `ValueError` |
| `0.1 + 0.2 != 0.3` | Floats store approximations | Compare with a tolerance. For money, use `decimal` |
| `AttributeError: 'NoneType' ...` | A variable is `None` | Check `if value is None` before you use it |

You can write **type hints** (`age: int = 31`). Python ignores them while running, but tools such as `mypy` and your editor use them to find mistakes early.

{{< part "impact" "What you can do now" >}}

- Name values clearly and choose the right type for them.
- Convert text from input into numbers, and handle the error when it fails.
- Explain why `0.1 + 0.2` is not exactly `0.3`.

{{< callout type="exercise" title="Exercise: Parse an age from text" >}}
Write `parse_age(text)`. It must return an `int`. It must raise `ValueError` when the text is not a whole number, or when the number is negative or above 150.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def parse_age(text: str) -> int:
    age = int(text.strip())        # raises ValueError for "abc" and "1.5"
    if not 0 <= age <= 150:
        raise ValueError(f"age out of range: {age}")
    return age

assert parse_age(" 31 ") == 31
for bad in ("abc", "1.5", "-4", "200", ""):
    try:
        parse_age(bad)
    except ValueError:
        pass
    else:
        raise AssertionError(f"{bad!r} should be rejected")
```

</details>

{{< quiz id="vt1" q="What is the type of the value 3.0 in Python?" options="int|float|str" answer="2" explain="A number with a decimal point is a float, even when the decimal part is zero." >}}

**Further reading**

- [Python Tutorial: An Informal Introduction](https://docs.python.org/3/tutorial/introduction.html)
- [Python Library: Built-in Types](https://docs.python.org/3/library/stdtypes.html)
- [Python Language Reference: Data model](https://docs.python.org/3/reference/datamodel.html)
