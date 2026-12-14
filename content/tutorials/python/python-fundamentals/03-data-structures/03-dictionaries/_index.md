---
title: "Dictionaries"
linkTitle: "Dictionaries"
description: "Learn how dictionaries map keys to values for fast lookup, how to read, update and loop over them safely, and how to count and group data with them."
weight: 3
---

{{< part "concept" "Why dictionaries" >}}

A **dictionary** (`dict`) stores **key-value pairs**. You give it a key, and it gives back the value, almost instantly, however big it is. This is how you model a user (`{"name": "ada", "age": 36}`), a configuration, a JSON document, or a lookup table such as "country code to country name".

The properties that matter:
- Keys must be **unique** and **hashable** (strings, numbers and tuples of those; not lists). Assigning to an existing key replaces the value.
- Lookup, insert and delete by key take about **constant time** (a hash table). Searching by value needs a loop.
- A dictionary **keeps the order in which keys were inserted** (guaranteed since Python 3.7).
- `d[key]` raises `KeyError` for a missing key. `d.get(key, default)` returns a default instead.

Dictionaries are everywhere in backend work: parsed JSON becomes dictionaries and lists, HTTP headers are a dictionary, and a function's keyword arguments are one.

{{< part "code" "Read, change, loop and count" >}}

```python {output=auto}
user = {"name": "ada", "age": 36}
user["email"] = "ada@example.org"          # add a key
user["age"] += 1                           # change a value
print(user)
print(user.get("phone"), user.get("phone", "unknown"), "name" in user)
removed = user.pop("email")                # remove and return
print(removed, user, len(user))

for key, value in user.items():            # loop over keys and values
    print(f"{key} -> {value}")
print(list(user.keys()), list(user.values()))

defaults = {"host": "localhost", "port": 5432}
overrides = {"port": 6543}
merged = defaults | overrides              # a new dictionary; the right side wins
print(merged)

prices = {"apple": 1.2, "pear": 0.8}
doubled = {name: price * 2 for name, price in prices.items()}
print(doubled)
```

```text {filename="Output"}
{'name': 'ada', 'age': 37, 'email': 'ada@example.org'}
None unknown True
ada@example.org {'name': 'ada', 'age': 37} 2
name -> ada
age -> 37
['name', 'age'] ['ada', 37]
{'host': 'localhost', 'port': 6543}
{'apple': 2.4, 'pear': 1.6}
```

Counting and grouping are what dictionaries do best:

```python {output=auto}
from collections import Counter, defaultdict

text = "to be or not to be"
counts = {}
for word in text.split():
    counts[word] = counts.get(word, 0) + 1     # the classic counting pattern
print(counts)
print(Counter(text.split()).most_common(2))    # the same, ready made

orders = [("ann", 10), ("bob", 5), ("ann", 7)]
by_customer = defaultdict(list)                # a missing key starts as an empty list
for customer, amount in orders:
    by_customer[customer].append(amount)
print(dict(by_customer))

config = {"db": {"host": "db1", "port": 5432}}    # nested data, like parsed JSON
print(config["db"]["port"], config.get("cache", {}).get("host", "no cache"))

profile = {"name": "ada"}
try:
    profile["missing"]
except KeyError as error:
    print("KeyError:", error)
```

```text {filename="Output"}
{'to': 2, 'be': 2, 'or': 1, 'not': 1}
[('to', 2), ('be', 2)]
{'ann': [10, 7], 'bob': [5]}
5432 no cache
KeyError: 'missing'
```

{{< part "ops" "Dictionaries in real programs" >}}

- **Missing keys are the main bug.** Data from a user or an API may lack fields. Use `get()` with a default for optional fields. For required fields, let `KeyError` happen, or check and raise a clear error.
- **Do not change a dictionary while looping over it.** Adding or removing keys during iteration raises `RuntimeError`. Loop over `list(d.items())`, or build a new dictionary.
- **Choose keys that are stable.** A key must not change after you put it in. Use ids, names or tuples of those, and not objects that can change.
- **Mutable default argument trap.** The same rule as for lists: do not use `{}` as a default value of a function parameter.
- **Memory.** A dictionary uses more memory per item than a list, because it keeps the hash table. For millions of small records, think about tuples, named tuples or dataclasses.
- **Security.** Never build a dictionary key or a file path from untrusted input without checking it. And parse untrusted JSON with limits: a huge nested object can use a lot of memory.
- **`dict` versus a class.** A dictionary is flexible and has no checks. When a record has a fixed set of fields, a `dataclass` or a `TypedDict` catches typing mistakes earlier.
- **Ordering helps, but do not rely on it for meaning.** Sort the keys when the output must be stable, for example for hashing or for tests.

| Symptom | Likely cause | First action |
|---|---|---|
| `KeyError: 'name'` | The key is absent | Use `.get()`, or validate the input |
| `RuntimeError: dictionary changed size during iteration` | Adding or removing while looping | Loop over a copy |
| `TypeError: unhashable type: 'list'` | A list used as a key | Use a tuple |
| Different order of output between runs | Relying on set or hash order elsewhere | Use `sorted()` for output |

{{< part "impact" "What you can do now" >}}

- Create, read, update, merge and loop over dictionaries, and count and group data.
- Handle missing keys on purpose, and avoid changing a dictionary during iteration.
- Decide between a dictionary, a named tuple and a dataclass for a record.

{{< callout type="exercise" title="Exercise: Group and total orders" >}}
Write `totals_by_status(orders)` where each order is a dictionary with the keys `"status"` and `"amount"`. Return a dictionary that maps each status to the **sum** of its amounts. An order with no `"amount"` counts as 0. Then write `most_common_status(orders)` that returns the status that appears in most orders (the first one on a tie).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from collections import Counter

def totals_by_status(orders: list[dict]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for order in orders:
        status = order["status"]
        totals[status] = totals.get(status, 0) + order.get("amount", 0)
    return totals

def most_common_status(orders: list[dict]) -> str:
    counts = Counter(order["status"] for order in orders)
    return counts.most_common(1)[0][0]

orders = [
    {"status": "paid", "amount": 10},
    {"status": "new"},
    {"status": "paid", "amount": 5.5},
    {"status": "refunded", "amount": 3},
    {"status": "new", "amount": 1},
]
assert totals_by_status(orders) == {"paid": 15.5, "new": 1, "refunded": 3}
assert most_common_status(orders) == "paid"
assert totals_by_status([]) == {}
print(totals_by_status(orders))
```

</details>

{{< quiz id="dict1" q="What does d.get(key, 0) return when key is not in d?" options="0|It raises KeyError|None" answer="0" explain="The second argument of get is the default that is returned for a missing key." >}}

**Further reading**

- [Python Tutorial: Dictionaries](https://docs.python.org/3/tutorial/datastructures.html#dictionaries)
- [Python Library: dict and mapping types](https://docs.python.org/3/library/stdtypes.html#mapping-types-dict)
- [Python Library: collections](https://docs.python.org/3/library/collections.html)
