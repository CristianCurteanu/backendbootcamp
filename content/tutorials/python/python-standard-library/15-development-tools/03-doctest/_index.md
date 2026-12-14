---
title: 'Test interactive Python examples'
description: 'Test code examples inside docstrings with doctest. Keep documentation and behavior in sync and learn what doctest is good and bad at.'
linkTitle: 'Test interactive Python examples'
weight: 3
---

{{< part "concept" "Why doctest" >}}

A doctest is an example **inside a docstring**, written like an interactive Python session. **doctest** runs it and checks that the output matches. This keeps documentation honest: if the code changes and the example breaks, the test fails.

Use it for **small, simple examples**. For real test suites, use `unittest` or `pytest`.

{{< part "code" "Examples that run" >}}

```python {output=auto}
import doctest

def slugify(title: str) -> str:
    """Turn a title into a URL slug.

    >>> slugify("Hello World")
    'hello-world'
    >>> slugify("  Python 3.12  ")
    'python-3.12'
    >>> slugify("")
    ''
    """
    return "-".join(title.lower().split())

result = doctest.testmod()
print(result)
```

```text {filename="Output"}
TestResults(failed=0, attempted=3)
```

- A line starting with `>>>` is code. The next line is the **expected output**.
- `doctest.testmod()` finds and runs every example in the current module.
- From the terminal: `python -m doctest -v yourfile.py`.

{{< part "ops" "Pitfalls and checks" >}}

- The output must match **exactly**, including quotes and spaces. `'hello-world'` is not the same as `"hello-world"`.
- Do not use doctests for output that changes, like dates, random numbers or memory addresses. Use `# doctest: +ELLIPSIS` for partial matches.
- Show failures: change the expected value and run again.

```python {output=auto}
import doctest

def wrong() -> int:
    """
    >>> wrong()
    3
    """
    return 2

import contextlib
import io

report = io.StringIO()
with contextlib.redirect_stdout(report):
    outcome = doctest.testmod(verbose=False)

for line in report.getvalue().splitlines():
    if line.strip() in {"wrong()", "3", "2", "Expected:", "Got:", "Failed example:"}:
        print(line.strip())
print(outcome)
```

```text {filename="Output"}
Failed example:
wrong()
Expected:
3
Got:
2
TestResults(failed=1, attempted=1)
```

A doctest failure report shows the example, the **Expected** output and what the code **Got**. Read it from top to bottom.

{{< part "impact" "What you can do now" >}}

- Add runnable examples to docstrings.
- Run them with `doctest.testmod()`.
- Know when to use a full test framework instead.

{{< quiz id="dt2" q="What starts an example line in a doctest?" options=">>>|###|$" answer="1" explain="Lines that begin with `>>>` are executed." >}}
