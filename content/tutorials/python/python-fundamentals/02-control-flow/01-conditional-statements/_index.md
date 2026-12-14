---
title: "Conditional Statements"
linkTitle: "Conditional Statements"
description: "Learn how if, elif and else let a program choose what to do, how truthiness works, and how to keep decision code flat, safe and easy to test."
weight: 1
---

{{< part "concept" "Why programs need decisions" >}}

Without decisions, a program does the same thing every time. Real backend code decides all the time: is the user logged in, is the request valid, did the payment work, is the file there? A **conditional statement** runs a block of code only when a condition is true.

The tools:
- `if`, `elif` (else if) and `else` test conditions **from top to bottom**. The first true branch runs, and the rest are skipped.
- A condition is any expression. Python treats these values as **false**: `False`, `None`, `0`, `0.0`, `""`, `[]`, `{}`, `set()`. Everything else is true. This is called **truthiness**.
- A **conditional expression** picks a value in one line: `label = "adult" if age >= 18 else "minor"`.
- The `match` statement (Python 3.10 and newer) compares a value to **patterns**. It reads more clearly than a long chain of `elif` when you branch on one value.

The most important habit is to decide what happens when **nothing matches**. A final `else` that refuses or reports an error is safer than silently doing nothing.

Conditions are checked from top to bottom, and the first true branch runs.

```mermaid
flowchart TD
  S["Start"] --> C1{"if condition 1?"}
  C1 -->|yes| B1["Run block 1"]
  C1 -->|no| C2{"elif condition 2?"}
  C2 -->|yes| B2["Run block 2"]
  C2 -->|no| B3["else: run block 3"]
  B1 --> E["Continue after the if"]
  B2 --> E
  B3 --> E
```

{{< part "code" "if, elif, else and match" >}}

```python {output=auto}
def describe_status(code: int) -> str:
    if code < 100 or code > 599:
        return "invalid"
    elif code < 200:
        return "informational"
    elif code < 300:
        return "success"
    elif code < 400:
        return "redirect"
    elif code < 500:
        return "client error"
    else:
        return "server error"

for code in (200, 301, 404, 503, 42):
    print(code, describe_status(code))

items = []
if items:
    print("has items")
else:
    print("empty list is falsy")

age = 20
label = "adult" if age >= 18 else "minor"
print(label)
```

```text {filename="Output"}
200 success
301 redirect
404 client error
503 server error
42 invalid
empty list is falsy
adult
```

The same kind of branching with `match`:

```python {output=auto}
def handle(command: str) -> str:
    match command.split():
        case ["quit"]:
            return "bye"
        case ["go", direction]:
            return f"going {direction}"
        case ["say", *words]:
            return "saying " + " ".join(words)
        case _:
            return "unknown command"

for line in ("quit", "go north", "say hello to all", "dance"):
    print(f"{line!r:20} -> {handle(line)}")
```

```text {filename="Output"}
'quit'               -> bye
'go north'           -> going north
'say hello to all'   -> saying hello to all
'dance'              -> unknown command
```

- `case ["go", direction]` matches a list of two items, and puts the second into `direction`.
- `case _` matches anything, so it works like `else`.

{{< part "ops" "Writing decisions that stay correct" >}}

- **Order matters.** In an `elif` chain the first match wins, so put the most specific test first. A range test in the wrong order gives wrong answers without any error.
- **Deny by default.** For permission checks, end with a rule that refuses. `if user.is_admin: allow ... else: deny` is safe. Writing only the allowed cases and falling through is how security bugs happen.
- **Prefer guard clauses.** Check the bad cases first and return early. This keeps the main code flat instead of nested five levels deep.

```python
def can_delete(user, document):
    if user is None:
        return False          # guard: not logged in
    if document.locked:
        return False          # guard: not allowed now
    return user.is_admin or document.owner == user.name
```

- **Truthiness hides intent.** `if count:` is true for `5` and false for both `0` and `None`. If `0` is a valid value, test `if count is not None`.
- **Do not compare to `True`.** Write `if ready:`, not `if ready == True:`.
- **Test every branch.** Each `elif` is another path that must be tested. A function with many branches is a hint to split it, or to use a dictionary that maps values to actions.

| Symptom | Likely cause | First action |
|---|---|---|
| The wrong branch runs | `elif` conditions overlap and the order is wrong | Order from specific to general, test the borders |
| A valid `0` is treated as missing | Truthiness test | Use `is None` |
| Deeply indented code | No guard clauses | Return early on the bad cases |

{{< part "impact" "What you can do now" >}}

- Write `if`, `elif`, `else`, conditional expressions and `match` statements.
- Use truthiness on purpose, and avoid it when `0` or an empty value is valid.
- Structure decisions with guard clauses and a safe default.

{{< callout type="exercise" title="Exercise: Classify a request" >}}
Write `classify(method, path)` that returns `"allowed"`, `"denied"` or `"not found"`. Rules: only the methods `GET` and `HEAD` are allowed on any path (compare the method in upper case); paths that start with `/admin` are `"denied"` for every method; the path `/` and `/health` are the only known paths, any other path is `"not found"`. Check the rules in this order: admin first, then unknown path, then method.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
KNOWN = {"/", "/health"}

def classify(method: str, path: str) -> str:
    if path.startswith("/admin"):
        return "denied"
    if path not in KNOWN:
        return "not found"
    if method.upper() in ("GET", "HEAD"):
        return "allowed"
    return "denied"

assert classify("get", "/") == "allowed"
assert classify("HEAD", "/health") == "allowed"
assert classify("POST", "/health") == "denied"
assert classify("GET", "/admin/users") == "denied"
assert classify("GET", "/missing") == "not found"
assert classify("DELETE", "/admin") == "denied"
print("all rules hold")
```

</details>

{{< quiz id="if1" q="Which value is falsy in a condition?" options="An empty list|A text made of the character zero|The number 1" answer="0" explain="Empty containers are false. A text with the character zero is a non-empty string, so it is true." >}}

**Further reading**

- [Python Tutorial: if statements](https://docs.python.org/3/tutorial/controlflow.html#if-statements)
- [Python Language Reference: match statement](https://docs.python.org/3/reference/compound_stmts.html#the-match-statement)
- [Python Library: Truth value testing](https://docs.python.org/3/library/stdtypes.html#truth-value-testing)
