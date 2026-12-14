---
title: "Defining and Calling Functions"
linkTitle: "Defining and Calling Functions"
description: "Learn why functions exist, how to define and call them with def, how docstrings and type hints document them, and how to keep functions small and testable."
weight: 1
---

{{< part "concept" "Why functions" >}}

A **function** is a named block of code that you can run again and again, with different inputs. Without functions you copy and paste code, and when a bug is found you must fix it in every copy. With a function you write the logic once, give it a good name, and call it wherever it is needed.

Functions are the basic unit of building a program:
- They **remove repetition** (the DRY principle: Don't Repeat Yourself).
- They **hide detail**. The caller reads `calculate_total(order)` and does not need to know how it works.
- They are **easy to test**: give inputs, check the output.

The parts:
- `def name(parameters):` defines the function. The indented body is not run until it is called.
- A **parameter** is a name in the definition. An **argument** is the value you pass in a call.
- `return value` sends a result back. Without a `return`, the function gives back `None`.
- A **docstring** (a string as the first line of the body) documents what the function does, and `help(name)` shows it.
- Functions are **objects**: you can store them in variables and pass them to other functions.

{{< part "code" "Define, call, document" >}}

```python {output=auto}
def format_price(cents: int, currency: str = "EUR") -> str:
    """Return a price such as '12.50 EUR' from an amount in cents."""
    return f"{cents // 100}.{cents % 100:02d} {currency}"

print(format_price(1250))
print(format_price(5, currency="USD"))
print(format_price.__doc__)
print(format_price.__name__, callable(format_price))

def greet(name):
    print(f"Hello, {name}!")            # no return statement

result = greet("Ada")
print(result)                            # a function without return gives None

def is_even(number: int) -> bool:
    return number % 2 == 0

numbers = [1, 2, 3, 4]
print([n for n in numbers if is_even(n)])

operation = is_even                      # a function is a value
print(operation(10), list(map(format_price, [100, 250])))
```

```text {filename="Output"}
12.50 EUR
0.05 USD
Return a price such as '12.50 EUR' from an amount in cents.
format_price True
Hello, Ada!
None
[2, 4]
True ['1.00 EUR', '2.50 EUR']
```

- The **type hints** (`cents: int`, `-> str`) document the types. Python does not enforce them, but editors and tools such as `mypy` use them to find mistakes.
- `greet` **prints**, but it does not **return**. Its result is `None`. This difference between showing a value and returning it is a common beginner confusion.

A function should do one job, and a longer task is built from small functions:

```python {output=auto}
def parse_line(line: str) -> tuple[str, int]:
    name, _, qty = line.partition(",")
    return name.strip(), int(qty)

def total_quantity(lines: list[str]) -> int:
    return sum(parse_line(line)[1] for line in lines)

def report(lines: list[str]) -> str:
    return f"{len(lines)} items, {total_quantity(lines)} units"

print(report(["apple, 3", "pear, 5", "fig, 2"]))
```

```text {filename="Output"}
3 items, 10 units
```

Each function is short, has a clear name, and can be tested on its own.

{{< part "ops" "Writing functions that last" >}}

- **One job per function.** If you need the word "and" to describe what it does, split it. Small functions are easy to read, test and reuse.
- **Name them with verbs** (`parse_line`, `send_email`, `is_valid`), and use `is_` or `has_` for functions that return a `bool`.
- **Prefer to return values over printing or changing global state.** A function that returns is easy to test and reuse. A function that prints can only be checked by reading the screen. Keep input and output at the edges of the program.
- **Document the contract.** Say what the function expects, what it returns and what it raises. A one-line docstring is often enough, plus type hints.
- **Avoid hidden side effects.** A function that changes its arguments, a global variable or a file must say so in its name or docstring. **Pure functions** (same input, same output, no side effects) are the easiest to test and to reason about.
- **Fail clearly.** If an argument is invalid, raise a clear error (`ValueError("cents must not be negative")`) and do not return a wrong value.
- **Watch the call cost.** A function call is cheap, but not free. Do not avoid functions for speed in normal code. Measure with `timeit` and `cProfile` when you have a real performance problem.

| Symptom | Likely cause | First action |
|---|---|---|
| The result is `None` | The function prints but does not return | Add `return` |
| `TypeError: missing 1 required positional argument` | Too few arguments in the call | Check the signature |
| A function is hard to test | It mixes input, output and logic | Split it: return values, and print in the caller |

{{< part "impact" "What you can do now" >}}

- Define, call, document and type-hint functions, and pass them as values.
- Split a task into small functions with one job each.
- Prefer functions that return a value, and keep side effects visible.

{{< callout type="exercise" title="Exercise: Format a duration" >}}
Write `format_duration(seconds)` that returns text such as `"1h 02m 05s"` for 3725 seconds. Always show hours, minutes (two digits) and seconds (two digits). Raise `ValueError` for a negative value. Add a docstring and type hints, and show that the function returns the text and does not print it.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def format_duration(seconds: int) -> str:
    """Return a duration in the form '1h 02m 05s'."""
    if seconds < 0:
        raise ValueError("seconds must not be negative")
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}h {minutes:02d}m {secs:02d}s"

assert format_duration(3725) == "1h 02m 05s"
assert format_duration(0) == "0h 00m 00s"
assert format_duration(59) == "0h 00m 59s"
assert format_duration(86400) == "24h 00m 00s"
assert "duration" in format_duration.__doc__
try:
    format_duration(-1)
except ValueError:
    print(format_duration(3725))
else:
    raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="fn1" q="What does a function return when it has no return statement?" options="None|0|An empty string" answer="0" explain="A function without a return statement gives back None." >}}

**Further reading**

- [Python Tutorial: Defining functions](https://docs.python.org/3/tutorial/controlflow.html#defining-functions)
- [PEP 257: Docstring conventions](https://peps.python.org/pep-0257/)
- [Python Library: typing](https://docs.python.org/3/library/typing.html)
