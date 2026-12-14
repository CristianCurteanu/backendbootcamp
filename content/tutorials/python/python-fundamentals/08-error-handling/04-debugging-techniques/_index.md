---
title: "Debugging Techniques"
linkTitle: "Debugging Techniques"
description: "Learn a systematic way to find bugs: reproduce, isolate, inspect with prints and logs, check assumptions, and turn every fixed bug into a test."
weight: 4
---

{{< part "concept" "Why debugging needs a method" >}}

Every programmer spends a large part of their time finding out **why code does not do what they expected**. Guessing and changing things at random is slow, and it often adds new bugs. A **method** is faster:

1. **Reproduce** the problem. A bug that you cannot trigger on demand cannot be fixed with confidence. Find the smallest input that shows it.
2. **Read the evidence.** Read the traceback from the bottom. Read the exact error message. Check which line, and which value.
3. **Form a hypothesis** ("I think the list is empty here"), and **test it** (print or log the value, or use a debugger).
4. **Narrow it down.** Divide the problem: is the input already wrong at the start? Is the output wrong after step 2 or step 3? Cut the search space in half each time, like a binary search.
5. **Fix the cause, not the symptom.** Then **write a test** that fails without the fix and passes with it, so that the bug cannot return.

Tools, from simple to powerful:
- **`print` and `repr`** show values. `repr` shows invisible things such as spaces and types.
- **`logging`** is `print` with levels, time and the possibility to switch it off.
- **`assert`** states an assumption, and stops when it is false.
- **A debugger** (next lesson) lets you stop the program and look around.
- **Tests** record what correct behaviour is.

Debugging is a loop of evidence, a hypothesis and a test.

```mermaid
flowchart LR
  R["Reproduce the bug"] --> O["Observe: read the traceback, print, log"] --> H["Form one hypothesis"] --> T["Test it with a change"] --> V{"Fixed?"}
  V -->|no| O
  V -->|yes| G["Add a regression test"]
```

{{< part "code" "Hunting a bug" >}}

This function has a bug. Watch how you can locate it with a small, repeatable check:

```python {output=auto}
def moving_average(values, window):
    result = []
    for start in range(len(values) - window):             # the bug is hidden in this line
        chunk = values[start:start + window]
        result.append(sum(chunk) / window)
    return result

data = [1, 2, 3, 4, 5]
print(moving_average(data, 2))                            # expected: [1.5, 2.5, 3.5, 4.5]
print("expected 4 values, got", len(moving_average(data, 2)))

for start in range(len(data) - 2):                        # inspect the values that the loop uses
    print("start", start, "chunk", data[start:start + 2])
print("last start that should be used:", len(data) - 2)
```

```text {filename="Output"}
[1.5, 2.5, 3.5]
expected 4 values, got 3
start 0 chunk [1, 2]
start 1 chunk [2, 3]
start 2 chunk [3, 4]
last start that should be used: 3
```

The output has 3 values and the last window is missing. Printing the loop values shows that `range(len(values) - window)` stops one step early. The fix is `+ 1`, and then a **test** keeps it fixed:

```python {output=auto}
import io
import unittest

def moving_average(values, window):
    if window < 1:
        raise ValueError("window must be at least 1")
    return [sum(values[i:i + window]) / window for i in range(len(values) - window + 1)]

class MovingAverageTest(unittest.TestCase):
    def test_regular_case(self):
        self.assertEqual(moving_average([1, 2, 3, 4, 5], 2), [1.5, 2.5, 3.5, 4.5])

    def test_window_as_long_as_data(self):                 # the border that exposed the bug
        self.assertEqual(moving_average([2, 4], 2), [3.0])

    def test_window_longer_than_data(self):
        self.assertEqual(moving_average([1], 3), [])

    def test_invalid_window(self):
        with self.assertRaises(ValueError):
            moving_average([1, 2], 0)

suite = unittest.defaultTestLoader.loadTestsFromTestCase(MovingAverageTest)
result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
print("tests run:", result.testsRun, "| failures:", len(result.failures), "| errors:", len(result.errors))
```

```text {filename="Output"}
tests run: 4 | failures: 0 | errors: 0
```

Logging gives the same insight without editing the logic, and it can stay in the code:

```python {output=auto}
import logging
import sys

logging.basicConfig(stream=sys.stdout, level=logging.DEBUG, format="%(levelname)-5s %(message)s")
log = logging.getLogger("orders")

def apply_discount(price, percent):
    log.debug("apply_discount(price=%r, percent=%r)", price, percent)
    if not 0 <= percent <= 100:
        log.warning("percent %r out of range, using 0", percent)
        percent = 0
    result = price * (1 - percent / 100)
    log.info("final price %.2f", result)
    return result

apply_discount(80, 25)
apply_discount(80, 250)
print(repr("42 "), repr(42), repr("42"))                    # repr shows what print hides
```

```text {filename="Output"}
DEBUG apply_discount(price=80, percent=25)
INFO  final price 60.00
DEBUG apply_discount(price=80, percent=250)
WARNING percent 250 out of range, using 0
INFO  final price 80.00
'42 ' 42 '42'
```

{{< part "ops" "Debugging in real systems" >}}

- **Reproduce first, locally if you can.** Copy the failing input (with sensitive data removed) into a small script or a test. If you can only see it in production, add logging, and then reproduce from the logs.
- **Change one thing at a time,** and check the result. Two changes together tell you nothing about which one helped.
- **Use version control to bisect.** `git bisect` finds the commit that introduced a bug by binary search through history. It is the same "halve the problem" idea at a larger scale.
- **Log at the right level.** `DEBUG` for details that you only need when investigating, `INFO` for normal events, `WARNING` for odd things, `ERROR` for failures. In production keep `INFO` or higher, and switch on `DEBUG` temporarily for a component.
- **Include context in log messages:** ids (request, user, order), the values, and the outcome. A log line "error" helps nobody.
- **Never log secrets or personal data.** Passwords, tokens, card numbers and personal details must be masked or left out. Logs are copied, stored for a long time and read by many people.
- **Use Python's development mode** (`python -X dev script.py`). It turns on extra checks and warnings, such as unclosed files and hidden errors.
- **Question your assumptions.** Most bugs are in the place where you are sure that nothing can be wrong. Check types, `None`, units, time zones, off-by-one limits and encodings.
- **Take a break and explain the problem to someone** (or to a rubber duck). Saying it aloud often reveals the mistake.
- **Make a failing test before the fix.** Then you know that the fix works, and the test protects the future.

| Symptom | Likely cause | First action |
|---|---|---|
| The result is off by one | A range or a slice border | Test with 0, 1 and 2 items, print the first and last index |
| A function works alone but not in the program | Different input, or shared state | Log the real input where it is called |
| A bug that appears only sometimes | Time, randomness, concurrency or external data | Log inputs and timing, try to make it repeatable (fix the seed) |
| "It worked yesterday" | A change in code, data, dependencies or configuration | Use `git bisect`, compare environments |

{{< part "impact" "What you can do now" >}}

- Follow a method: reproduce, read the evidence, hypothesise, narrow down, fix, and test.
- Use `repr`, `logging`, `assert` and unit tests as debugging tools.
- Choose log levels and content that help in production without leaking secrets.

{{< callout type="exercise" title="Exercise: Fix and test a median" >}}
The function below has two bugs. Write a correct `median(values)`. It returns the middle value for an odd count, and the **mean of the two middle values** for an even count. It must **not change** the list that is passed in, and it raises `ValueError` for an empty list. Then check it with asserts that include the borders: one item, two items, unsorted input and the unchanged original. Buggy version: `def median(values): values.sort(); return values[len(values) // 2]`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def median(values: list[float]) -> float:
    if not values:
        raise ValueError("median of an empty list")
    ordered = sorted(values)                             # a copy: the caller's list is not changed
    middle = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2

original = [5, 1, 4, 2, 3]
assert median(original) == 3
assert original == [5, 1, 4, 2, 3]                       # unchanged
assert median([7]) == 7
assert median([1, 2]) == 1.5
assert median([4, 1, 3, 2]) == 2.5                       # unsorted, even count
assert median([-5, -1, -3]) == -3
try:
    median([])
except ValueError:
    print("empty list rejected")
else:
    raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="dbg1" q="What should you do after you fix a bug?" options="Write a test that fails without the fix and passes with it|Delete the logs|Nothing, the bug is gone" answer="0" explain="A test that captures the bug keeps it from returning when the code changes later." >}}

**Further reading**

- [Python Library: logging](https://docs.python.org/3/library/logging.html)
- [Python Library: unittest](https://docs.python.org/3/library/unittest.html)
- [Python Developer's Guide: Python Development Mode](https://docs.python.org/3/library/devmode.html)
