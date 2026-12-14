---
title: "Operators and Logic"
linkTitle: "Operators and Logic"
description: "Learn arithmetic, comparison, logical and bitwise operators, how Python evaluates them, and how classes can define operators of their own."
weight: 2
---

{{< part "concept" "Why operators exist" >}}

An **operator** is a symbol that combines values: `+`, `==`, `and`. Operators let you write `price * quantity` instead of calling a function for every step.

There are four groups. **Arithmetic** operators calculate. **Comparison** operators ask a question and return `True` or `False`. **Logical** operators combine yes/no answers. **Bitwise** operators work on the individual bits (0 and 1) of whole numbers.

A language can also let your own classes **overload** operators, so that `a + b` works for your own types.

Boolean operators short-circuit: the right side runs only when it can change the result.

```mermaid
flowchart TD
  A["a and b"] --> B{"a is falsy?"}
  B -->|"yes"| C["result is a, b is never evaluated"]
  B -->|"no"| D["result is b"]
```

{{< part "code" "The four groups and operator overloading" >}}

```python {output=auto}
print(7 + 2, 7 - 2, 7 * 2, 7 / 2, 7 // 2, 7 % 2, 2 ** 10)
print(-7 // 2, -7 % 2)                   # floor division rounds down

age = 25
print(age >= 18, age == 25, age != 30)
print(18 <= age < 65)                    # chained comparison

has_ticket, is_vip = True, False
print(has_ticket and not is_vip, has_ticket or is_vip)

READ, WRITE, EXECUTE = 4, 2, 1           # one bit per permission
mode = READ | WRITE                      # combine with OR
print(mode, bin(mode), bool(mode & WRITE), bool(mode & EXECUTE))
print(1 << 4, 0b1010 ^ 0b0110)           # shift left, XOR
```

```text {filename="Output"}
9 5 14 3.5 3 1 1024
-4 1
True True True
True
True True
6 0b110 True False
16 12
```

- `/` always gives a `float`. `//` divides and rounds **down**. `%` gives the remainder.
- `and`, `or`, `not` are the logical operators. `&`, `|`, `^`, `<<` and `>>` are bitwise.
- Bit flags store several yes/no settings in one number. File permissions on Linux work this way (next tutorials).

Overloading: a class defines special methods such as `__add__` and `__eq__`.

```python {output=auto}
from dataclasses import dataclass

@dataclass(frozen=True)
class Money:
    cents: int

    def __add__(self, other: "Money") -> "Money":
        return Money(self.cents + other.cents)

    def __lt__(self, other: "Money") -> bool:
        return self.cents < other.cents

    def __str__(self) -> str:
        return f"{self.cents // 100}.{self.cents % 100:02d}"

total = Money(1999) + Money(501)
print(total, Money(100) < Money(200), total == Money(2500))
```

```text {filename="Output"}
25.00 True True
```

{{< part "ops" "Behavior and bugs in real programs" >}}

- **Short-circuit evaluation:** `a and b` does not evaluate `b` when `a` is false. Use it to guard: `user and user.name`.
- **Truthiness:** `0`, `""`, `[]`, `{}` and `None` count as false. A value of `0` can be valid data, so `if count:` and `if count is not None:` mean different things.
- **`==` vs `is`:** `==` compares values. `is` asks if two names point to the **same object**. Use `is` only with `None`.
- **Precedence:** `not` binds tighter than `and`, and `and` tighter than `or`. Add parentheses when a line is hard to read.

```python {output=auto}
def first_item(items):
    return items and items[0]            # [] stays [], not an error

print(first_item([5, 6]), first_item([]))

count = 0
print(bool(count), count is not None)

a = [1, 2]
b = [1, 2]
print(a == b, a is b)
print(True or print("never printed"))
```

```text {filename="Output"}
5 []
False True
True False
True
```

| Symptom | Likely cause | First action |
|---|---|---|
| A valid `0` is treated as "missing" | Used truthiness | Compare with `is None` |
| Different result for `-7 // 2` than in your language | Floor division rounds down | Check the language rules |
| `==` between objects always `False` | No `__eq__` defined | Define it, or use a dataclass |

{{< part "impact" "What you can do now" >}}

- Choose the right operator group for a task and predict the result.
- Store and test several yes/no flags in one integer.
- Make your own type work with `+`, `<` and `==`.

{{< callout type="exercise" title="Exercise: A Vector2 type with operators" >}}
Write a frozen dataclass `Vector2(x, y)`. Make `a + b` add the parts, `a * 3` multiply both parts by a number, and `-a` flip both signs. Equality should work with `==` without extra code.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from dataclasses import dataclass

@dataclass(frozen=True)
class Vector2:
    x: float
    y: float

    def __add__(self, other: "Vector2") -> "Vector2":
        return Vector2(self.x + other.x, self.y + other.y)

    def __mul__(self, factor: float) -> "Vector2":
        return Vector2(self.x * factor, self.y * factor)

    def __neg__(self) -> "Vector2":
        return Vector2(-self.x, -self.y)

assert Vector2(1, 2) + Vector2(3, 4) == Vector2(4, 6)
assert Vector2(1, 2) * 3 == Vector2(3, 6)
assert -Vector2(1, -2) == Vector2(-1, 2)
```

</details>

{{< quiz id="op1" q="What does 7 // 2 return in Python?" options="3.5|3|4" answer="2" explain="Floor division divides and rounds down to the whole number 3." >}}

**Further reading**

- [Python Language Reference: Expressions](https://docs.python.org/3/reference/expressions.html)
- [Python Library: Numeric Types](https://docs.python.org/3/library/stdtypes.html#numeric-types-int-float-complex)
- [Python Language Reference: Emulating numeric types](https://docs.python.org/3/reference/datamodel.html#emulating-numeric-types)
