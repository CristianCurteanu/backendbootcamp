---
title: "Break and Continue"
linkTitle: "Break and Continue"
description: "Learn how break stops a loop early, how continue skips to the next item, how the loop else clause works, and when each one keeps your code clear."
weight: 3
---

{{< part "concept" "Why control a loop from the inside" >}}

Sometimes a loop should not run to the end. You found what you were looking for, a stop signal arrived, or a single item is not worth processing. Two statements give you this control:

- **`break`** leaves the **innermost loop** immediately. Code after the loop runs next.
- **`continue`** skips the rest of the current round and starts the **next item**.
- **`else` on a loop** is a Python special: the `else` block runs only when the loop **finished without a `break`**. This is a clean way to say "not found".

Typical uses: **stop when found** (search), **skip invalid items** (data cleaning), and **stop on a signal** (a `while True` loop with an exit condition). Without `break` you would need an extra flag variable to say "stop now".

Remember that `break` and `continue` apply only to the **innermost** loop. To leave two nested loops at once, put them in a function and use `return`.

{{< part "code" "Search, skip and stop" >}}

```python {output=auto}
users = [{"name": "ann", "active": False}, {"name": "bob", "active": True}, {"name": "cy", "active": True}]

for user in users:
    if user["active"]:
        print("first active user:", user["name"])
        break                                    # stop after the first match
else:
    print("no active user")                      # only runs if the loop did not break

for user in [{"name": "zed", "active": False}]:
    if user["active"]:
        break
else:
    print("no active user found")

lines = ["# comment", "host=db1", "", "port=5432", "STOP", "ignored=1"]
config = {}
for line in lines:
    if line == "STOP":
        break                                    # a stop marker ends the input
    if not line or line.startswith("#"):
        continue                                 # skip blank lines and comments
    key, _, value = line.partition("=")
    config[key] = value
print(config)
```

```text {filename="Output"}
first active user: bob
no active user found
{'host': 'db1', 'port': '5432'}
```

A `while True` loop with a `break` is the usual way to retry something a limited number of times:

```python {output=auto}
responses = iter([503, 503, 200])               # pretend a server answers like this

attempt = 0
while True:
    attempt += 1
    status = next(responses)
    print(f"attempt {attempt}: status {status}")
    if status == 200:
        break                                    # success
    if attempt == 5:
        print("giving up")
        break                                    # a hard limit: never loop forever
```

```text {filename="Output"}
attempt 1: status 503
attempt 2: status 503
attempt 3: status 200
```

{{< part "ops" "Using break and continue well" >}}

- **Every `while True` needs a visible exit.** Put a `break` that you can find quickly, plus a limit on attempts or time, so that a bug cannot hang a worker.
- **Retries need a pause.** Real retry loops wait between attempts (`time.sleep`), and wait longer each time (**exponential backoff**), so that a failing server is not hit by thousands of immediate retries.
- **`continue` can hide errors.** Skipping bad rows silently makes a data problem invisible. At least **count** the skipped rows and report the number at the end.
- **Too many exits make code hard to read.** If a loop has four `break` and `continue` statements, move the checks into a function that returns early, or filter the data first.
- **Only the inner loop.** A `break` in an inner loop does not stop the outer loop. This is a common surprise.
- **`for ... else` is not common.** Use it if it makes the intent clear, and add a short comment, because many readers do not know it.

| Symptom | Likely cause | First action |
|---|---|---|
| The outer loop continues after `break` | `break` only left the inner loop | Use a function with `return`, or a flag |
| Records are missing from the output | `continue` skipped them silently | Count and log the skipped records |
| A worker hangs | A `while True` without an exit | Add an attempt limit and a time-out |

{{< part "impact" "What you can do now" >}}

- Stop loops early with `break`, skip items with `continue`, and use the loop `else` for "not found".
- Write a safe retry loop with a limit.
- Keep skipped and failed items visible, and avoid loops with many exits.

{{< callout type="exercise" title="Exercise: Parse lines until a stop marker" >}}
Write `parse_pairs(lines)` that returns `(config, skipped)`. Process lines in order. Stop at the line `END`. Skip blank lines and lines that start with `#`, and count them in `skipped`. Lines that have no `=` also count as skipped. All other lines are `key=value` pairs (strip spaces) that go into the dictionary.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def parse_pairs(lines: list[str]) -> tuple[dict[str, str], int]:
    config: dict[str, str] = {}
    skipped = 0
    for raw in lines:
        line = raw.strip()
        if line == "END":
            break
        if not line or line.startswith("#"):
            skipped += 1
            continue
        if "=" not in line:
            skipped += 1
            continue
        key, _, value = line.partition("=")
        config[key.strip()] = value.strip()
    return config, skipped

config, skipped = parse_pairs(["# header", "host = db1", "", "oops", "port=5432", "END", "after=1"])
assert config == {"host": "db1", "port": "5432"}
assert skipped == 3
assert parse_pairs([]) == ({}, 0)
assert parse_pairs(["END", "a=1"]) == ({}, 0)
print(config, skipped)
```

</details>

{{< quiz id="bc1" q="When does the else block of a for loop run?" options="When the loop ends without a break|When the loop has a break|Before the loop" answer="0" explain="The loop else means that the loop completed normally, with no break." >}}

**Further reading**

- [Python Tutorial: break and continue statements](https://docs.python.org/3/tutorial/controlflow.html#break-and-continue-statements-and-else-clauses-on-loops)
- [Python Language Reference: The break statement](https://docs.python.org/3/reference/simple_stmts.html#the-break-statement)
- [Python Language Reference: The continue statement](https://docs.python.org/3/reference/simple_stmts.html#the-continue-statement)
