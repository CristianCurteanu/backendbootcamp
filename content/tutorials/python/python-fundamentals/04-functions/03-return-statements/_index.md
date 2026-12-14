---
title: "Return Statements"
linkTitle: "Return Statements"
description: "Learn how return sends results back, how to return several values, why early returns keep code flat, and how None and return types show intent."
weight: 3
---

{{< part "concept" "Why returns matter" >}}

A function's **return value** is how it talks back to the code that called it. A good return value is **the result and nothing else**: easy to use, easy to test, and clear about the failure case.

Points to know:
- `return` **ends the function immediately**. Code after it in the same path does not run.
- Without a `return` (or with a bare `return`), the function gives back **`None`**.
- A function can return **several values** by returning a **tuple**: `return low, high`. The caller unpacks it: `low, high = bounds(data)`.
- You can `return` from inside a loop or an `if`. Returning early on the bad cases is called a **guard clause**, and it keeps the main code flat.
- A function can return **another function** (a closure, next lesson) or a **collection**.
- **Type hints** on the return (`-> int | None`) tell the reader whether `None` is possible.

The design question is what to return when there is **no answer**: `None`, a default, or an exception. The next code shows the choices.

{{< part "code" "Return values and the 'no answer' case" >}}

```python {output=auto}
def bounds(values):
    return min(values), max(values)                 # a tuple of two values

low, high = bounds([4, 9, 2])
print(low, high)

def find_user(users, name):
    for user in users:
        if user["name"] == name:
            return user                              # return as soon as the answer is known
    return None                                      # explicit: no answer

users = [{"name": "ann", "age": 30}, {"name": "bob", "age": 25}]
print(find_user(users, "bob"))
print(find_user(users, "zed"))

def get_user(users, name):
    user = find_user(users, name)
    if user is None:
        raise LookupError(f"no user named {name!r}")  # an exception when absence is an error
    return user

try:
    get_user(users, "zed")
except LookupError as error:
    print("LookupError:", error)

def classify(score):
    if score < 0 or score > 100:
        return "invalid"                             # guard clauses return early
    if score >= 90:
        return "excellent"
    if score >= 50:
        return "pass"
    return "fail"

print([classify(s) for s in (95, 60, 10, 120)])
```

```text {filename="Output"}
2 9
{'name': 'bob', 'age': 25}
None
LookupError: no user named 'zed'
['excellent', 'pass', 'fail', 'invalid']
```

- Returning `None` for "not found" is fine when absence is normal. Raise an exception when absence means a bug or a failed rule.

A function can also return a function, which captures values:

```python {output=auto}
def make_multiplier(factor: int):
    def multiply(number: int) -> int:
        return number * factor
    return multiply

double = make_multiplier(2)
triple = make_multiplier(3)
print(double(5), triple(5))

def buggy(values):
    for value in values:
        if value > 0:
            return value                             # returns at the first match only
    # no return here: falls off the end

print(buggy([-1, 5, 7]), buggy([-1, -2]))

def print_total(prices):
    print(sum(prices))                               # prints, but returns None

result = print_total([1, 2])
print("result is", result)
```

```text {filename="Output"}
10 15
5 None
3
result is None
```

{{< part "ops" "Return values in real code" >}}

- **Be consistent.** A function should always return the same kind of thing. A function that returns a number in one path and `False` in another, or a list and `None`, forces every caller to check. Return an empty list instead of `None` for "no items".
- **A silent `None` is a classic source of crashes.** `find_user(...)["name"]` fails with `TypeError: 'NoneType' object is not subscriptable` when no user exists. Check `is None`, or raise a clear error inside the function.
- **Choose between `None` and an exception on purpose.** `dict.get` returns `None` (absence is normal). `dict[key]` raises (absence is an error). Pick what fits, and document it.
- **Return, do not print.** A function that prints cannot be reused or tested easily. Return the value, and let the caller print it.
- **Do not return mutable internal state.** If you return your own list, the caller can change it. Return a copy, or a tuple, when that matters.
- **Do not return a value to signal an error.** Codes like `-1` or `False` are easy to ignore. Exceptions cannot be ignored by accident.
- **Annotate the return type.** `-> User | None` tells tools and readers that a check is required, and `mypy` will remind you.

| Symptom | Likely cause | First action |
|---|---|---|
| `'NoneType' object has no attribute ...` | A function returned `None` and the caller did not check | Check `is None`, or make the function raise |
| A loop returns after the first item | `return` inside the loop | Collect results, or return after the loop |
| The caller prints `None` | The function prints instead of returning | Return the value |

{{< part "impact" "What you can do now" >}}

- Return values, several values and functions, and use guard clauses for early returns.
- Decide between `None`, a default and an exception for the no-answer case.
- Annotate return types so callers know what to expect.

{{< callout type="exercise" title="Exercise: Validate a password" >}}
Write `password_problems(password)` that returns a **list of problem messages**. An empty list means that the password is valid. The rules: at least 10 characters, at least one digit, at least one upper case letter, and no spaces. Then write `is_valid_password(password)` that uses it. The list should keep the order of the rules, and every broken rule must appear.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def password_problems(password: str) -> list[str]:
    problems = []
    if len(password) < 10:
        problems.append("must have at least 10 characters")
    if not any(char.isdigit() for char in password):
        problems.append("must contain a digit")
    if not any(char.isupper() for char in password):
        problems.append("must contain an upper case letter")
    if " " in password:
        problems.append("must not contain spaces")
    return problems

def is_valid_password(password: str) -> bool:
    return not password_problems(password)

assert password_problems("Str0ngPassword") == []
assert is_valid_password("Str0ngPassword") is True
assert password_problems("short") == ["must have at least 10 characters", "must contain a digit", "must contain an upper case letter"]
assert password_problems("has a space 1A") == ["must not contain spaces"]
assert is_valid_password("") is False
print(password_problems("abc"))
```

</details>

{{< quiz id="ret1" q="What does a bare return statement give back?" options="None|0|An empty string" answer="0" explain="A bare return, like falling off the end of the function, gives back None." >}}

**Further reading**

- [Python Tutorial: Defining functions](https://docs.python.org/3/tutorial/controlflow.html#defining-functions)
- [Python Language Reference: The return statement](https://docs.python.org/3/reference/simple_stmts.html#the-return-statement)
- [PEP 484: Type hints](https://peps.python.org/pep-0484/)
