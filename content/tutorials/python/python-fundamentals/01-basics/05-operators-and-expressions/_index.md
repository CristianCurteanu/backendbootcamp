---
title: "Operators and Expressions"
linkTitle: "Operators and Expressions"
description: "Learn the arithmetic, comparison, logical and membership operators, how Python orders them, and how short-circuit evaluation keeps your code safe."
weight: 5
---

{{< part "concept" "Why operators and expressions matter" >}}

An **expression** is code that produces a value, such as `price * quantity`. An **operator** is a symbol that combines values: `+`, `==`, `and`, `in`. Almost every line of backend code is built from expressions: checking a limit, calculating a total, deciding whether a user is allowed to do something.

The groups you need:
- **Arithmetic:** `+ - * / // % **`. Note `/` always gives a `float` (`7 / 2` is `3.5`), `//` is **floor division** (`7 // 2` is `3`), `%` is the remainder, and `**` is the power.
- **Comparison:** `== != < <= > >=` give a `bool`. Python allows **chains**: `0 < x < 10`.
- **Logical:** `and`, `or`, `not`. They **short-circuit**: `a and b` does not evaluate `b` when `a` is false, and `a or b` does not evaluate `b` when `a` is true.
- **Identity and membership:** `is` asks "the same object?" (use it for `None`), `in` asks "is it inside?".
- **Precedence** decides the order: power, then `* /`, then `+ -`, then comparisons, then `not`, `and`, `or`. Use brackets when it is not obvious.

{{< part "code" "Operators at work" >}}

```python {output=auto}
print(7 / 2, 7 // 2, 7 % 2, 2 ** 10)
print(-7 // 2, -7 % 2)                     # floor division rounds down
print(divmod(17, 5))                       # quotient and remainder together

age = 25
print(18 <= age < 65)                      # a chained comparison
print(not (age < 18), age >= 18 and age < 65, age < 18 or age > 60)

name = ""
print(name or "anonymous")                 # "or" returns the first truthy operand
print("Ada" and "ok")                      # "and" returns the last operand when all are truthy

items = [1, 2, 3]
print(2 in items, 9 not in items, "ell" in "hello")
print(items is None, None is None)

total = 10
total += 5                                  # augmented assignment: total = total + 5
total *= 2
print(total)
```

```text {filename="Output"}
3.5 3 1 1024
-4 1
(3, 2)
True
True True False
anonymous
ok
True True True
False True
30
```

Short-circuit evaluation is also a safety tool, because the second part is skipped when it could fail:

```python {output=auto}
def risky() -> bool:
    print("risky() was called")
    return True

values: list = []
print(len(values) > 0 and values[0] == "x")    # the index is never reached, so no IndexError
print(False and risky())                       # risky() is not called
print(True or risky())                         # risky() is not called
print(True and risky())                        # now it is called

print(2 + 3 * 4, (2 + 3) * 4, -2 ** 2, (-2) ** 2)
```

```text {filename="Output"}
False
False
True
risky() was called
True
14 20 -4 4
```

`-2 ** 2` is `-4` because the power binds tighter than the minus. Brackets remove all doubt.

{{< part "ops" "Mistakes that cost real time" >}}

- **`=` is not `==`.** One assigns, the other compares. Python reports `if x = 5:` as a syntax error, which protects you.
- **Floats again.** `0.1 + 0.2 == 0.3` is `False`. Use `math.isclose(a, b)` for floats.
- **`is` is not `==`.** `==` compares values, `is` compares identity. `[1] == [1]` is `True`, but `[1] is [1]` is `False`. Use `is` only for `None`, `True` and `False`.
- **Integer division by zero** raises `ZeroDivisionError`. Validate the divisor, because a division by a value from a user is a classic crash.
- **Order of checks.** Put the cheap or safe check first: `user is not None and user.active`. Short-circuit evaluation means that the second part only runs when it is safe.
- **Do not trust arithmetic on untrusted sizes.** Python integers never overflow, so `2 ** 10**9` would try to build an enormous number and freeze your program. Limit values that come from outside.
- **Bitwise operators** (`& | ^ << >>`) work on the bits of integers. You will meet them in flags, permissions and network code. They are not the same as `and` and `or`.

| Symptom | Likely cause | First action |
|---|---|---|
| `ZeroDivisionError` | A divisor of 0 | Check the divisor before dividing |
| An `if` is true when it should not be | Precedence of `and` and `or` | Add brackets |
| Wrong result with `is` | Comparing values with `is` | Use `==` |

{{< part "impact" "What you can do now" >}}

- Build expressions with the right operators, and predict their order of evaluation.
- Use short-circuit evaluation to guard against errors and to set defaults.
- Avoid the classic traps: `is` versus `==`, float equality and division by zero.

{{< callout type="exercise" title="Exercise: Safe average" >}}
Write `safe_average(values)` that returns the average of a list of numbers, or `None` when the list is empty, **without** an `if` statement: use a conditional expression or short-circuit evaluation. Then write `in_range(x, low, high)` using a chained comparison (inclusive).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def safe_average(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None

def in_range(x: float, low: float, high: float) -> bool:
    return low <= x <= high

assert safe_average([1, 2, 3, 4]) == 2.5
assert safe_average([]) is None
assert in_range(5, 1, 10) and in_range(1, 1, 10) and in_range(10, 1, 10)
assert not in_range(0, 1, 10) and not in_range(11, 1, 10)
print(safe_average([2, 4]), in_range(3, 1, 5))
```

</details>

{{< quiz id="py5" q="What does 7 // 2 give in Python?" options="3|3.5|4" answer="0" explain="The // operator is floor division, so it rounds the result down to a whole number." >}}

**Further reading**

- [Python Language Reference: Expressions](https://docs.python.org/3/reference/expressions.html)
- [Python Tutorial: More on conditions](https://docs.python.org/3/tutorial/datastructures.html#more-on-conditions)
- [Python Library: Numeric types](https://docs.python.org/3/library/stdtypes.html#numeric-types-int-float-complex)
