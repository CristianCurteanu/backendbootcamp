---
title: "Parameters and Arguments"
linkTitle: "Parameters and Arguments"
description: "Learn positional and keyword arguments, default values, args and kwargs, keyword-only parameters, and the mutable default trap that causes real bugs."
weight: 2
---

{{< part "concept" "Why the call signature matters" >}}

How a function is called is part of how a program is read. `connect("db1", 5432, 30, True)` tells the reader nothing, and `connect("db1", port=5432, timeout=30, secure=True)` is clear. Python gives you several ways to define and pass arguments.

- **Positional arguments** are matched by position. **Keyword arguments** are matched by name (`name=value`), in any order. Positional ones must come first in a call.
- **Default values** (`def f(retries=3)`) make a parameter optional. Parameters with defaults must come **after** those without.
- **`*args`** collects extra positional arguments into a **tuple**. **`**kwargs`** collects extra keyword arguments into a **dict**.
- Parameters after a lone `*` are **keyword-only**: the caller must write the name. Parameters before a `/` are **positional-only**.
- In a call, `*items` and `**options` **unpack** a list and a dict into arguments.

The most famous Python trap is the **mutable default**: a default value is created **once**, when the function is defined, and shared by all calls. A list or dict default is then shared too.

{{< part "code" "Ways of passing arguments" >}}

```python {output=auto}
def connect(host, port=5432, *, timeout=10, secure=True):
    return f"{host}:{port} timeout={timeout} secure={secure}"

print(connect("db1"))
print(connect("db1", 6543))
print(connect("db1", timeout=30, secure=False))
print(connect(port=1, host="db2"))               # keyword arguments in any order

try:
    connect("db1", 5432, 30)                     # timeout is keyword-only
except TypeError as error:
    print("TypeError:", error)

def total(*numbers):
    return sum(numbers)

def describe(**fields):
    return ", ".join(f"{key}={value}" for key, value in sorted(fields.items()))

print(total(1, 2, 3), total(), describe(name="ada", age=36))

values = [4, 5, 6]
options = {"timeout": 5, "secure": False}
print(total(*values), connect("db3", **options))   # unpacking in a call
```

```text {filename="Output"}
db1:5432 timeout=10 secure=True
db1:6543 timeout=10 secure=True
db1:5432 timeout=30 secure=False
db2:1 timeout=10 secure=True
TypeError: connect() takes from 1 to 2 positional arguments but 3 were given
6 0 age=36, name=ada
15 db3:5432 timeout=5 secure=False
```

Now the mutable default trap, and its fix:

```python {output=auto}
def add_tag_wrong(tag, tags=[]):
    tags.append(tag)
    return tags

print(add_tag_wrong("a"))
print(add_tag_wrong("b"))                          # surprise: "a" is still there

def add_tag(tag, tags=None):
    if tags is None:
        tags = []                                  # a new list for every call
    tags.append(tag)
    return tags

print(add_tag("a"))
print(add_tag("b"))

def change(items, number):
    items.append(99)                               # the caller's list changes
    number += 1                                    # only the local name changes
    return number

my_list, my_number = [1], 1
change(my_list, my_number)
print(my_list, my_number)
```

```text {filename="Output"}
['a']
['a', 'b']
['a']
['b']
[1, 99] 1
```

- Python passes **references to objects**. A function that changes a mutable argument changes the caller's object, but assigning to the parameter name does not affect the caller's variable.

{{< part "ops" "Designing signatures that stay readable" >}}

- **Never use a mutable default** (`[]`, `{}`, `set()`). Use `None` and create the object inside, as shown above.
- **Make options keyword-only.** For a boolean or a number that has no obvious order, such as `secure` or `timeout`, a keyword-only parameter forces `secure=False` at the call site. Then call sites explain themselves, and you can add options later without breaking callers.
- **Do not use too many parameters.** After about five, group them into a dataclass, or a dictionary of settings, or split the function.
- **`**kwargs` hides the interface.** Use it for forwarding options to another function. Do not use it to avoid naming the parameters, because typos in names then go unnoticed.
- **Change in an API is a breaking change.** Adding an optional parameter with a default is safe. Removing a parameter or changing the order breaks every caller. This matters most for libraries and for web APIs.
- **Do not change arguments in place by surprise.** If a function sorts or changes the list that it receives, the caller may not expect it. Return a new value, or say so clearly in the name (`sort_in_place`).
- **Validate arguments at the boundary.** Check types and ranges where data enters your system, and raise `ValueError` or `TypeError` with a clear message.

| Symptom | Likely cause | First action |
|---|---|---|
| A list or dict has old data from earlier calls | A mutable default argument | Default to `None` and create it inside |
| `TypeError: got multiple values for argument` | A value given by position and by name | Check the order of the call |
| `TypeError: takes 2 positional arguments but 3 were given` | A keyword-only parameter was passed by position | Pass it by name |

{{< part "impact" "What you can do now" >}}

- Call and define functions with positional, keyword, default, `*args`, `**kwargs` and keyword-only parameters.
- Avoid the mutable default bug, and know how Python passes arguments.
- Design signatures that are clear at the call site and safe to extend.

{{< callout type="exercise" title="Exercise: Build a URL" >}}
Write `build_url(base, *segments, **query)` that joins the segments with `/` and adds the query as `?a=1&b=2` in **sorted key order**. `build_url("https://api.example.com", "v1", "users", page=2, active="yes")` gives `https://api.example.com/v1/users?active=yes&page=2`. Strip extra `/` at the joints, and return only the base plus segments when there is no query. Use `urllib.parse.urlencode` for the query.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from urllib.parse import urlencode

def build_url(base: str, *segments: str, **query) -> str:
    parts = [base.rstrip("/")] + [segment.strip("/") for segment in segments]
    url = "/".join(parts)
    if query:
        url += "?" + urlencode(sorted(query.items()))
    return url

assert build_url("https://api.example.com", "v1", "users", page=2, active="yes") == "https://api.example.com/v1/users?active=yes&page=2"
assert build_url("https://api.example.com/", "/health/") == "https://api.example.com/health"
assert build_url("http://x") == "http://x"
assert build_url("http://x", "search", q="a b&c") == "http://x/search?q=a+b%26c"
print(build_url("http://x", "v1", n=1))
```

</details>

{{< quiz id="arg1" q="Why is def f(items=[]) a bad idea?" options="The same list is shared by all calls that use the default|Lists cannot be defaults|It is slower" answer="0" explain="A default value is created once when the function is defined, so every call shares it." >}}

**Further reading**

- [Python Tutorial: More on defining functions](https://docs.python.org/3/tutorial/controlflow.html#more-on-defining-functions)
- [Python Language Reference: Function definitions](https://docs.python.org/3/reference/compound_stmts.html#function-definitions)
- [PEP 3102: Keyword-only arguments](https://peps.python.org/pep-3102/)
