---
title: 'Warning control'
description: 'Show and control warnings with the warnings module. Warn about deprecated code, filter or turn warnings into errors, and test for them.'
linkTitle: 'Warning control'
weight: 5
---

{{< part "concept" "Why warnings" >}}

An **error** stops the program. A **warning** says "this works today, but it is a problem". Warnings tell users that a function is **deprecated**, that a risky pattern was used, or that a result may not be what they expect. The **warnings** module lets library authors raise them and lets users decide what to do.

{{< part "code" "Warn, catch and filter" >}}

```python {output=auto}
import warnings

def old_api() -> str:
    warnings.warn("old_api() is deprecated, use new_api()", DeprecationWarning, stacklevel=2)
    return "result"

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    old_api()
print(len(caught), caught[0].category.__name__, str(caught[0].message))

with warnings.catch_warnings():
    warnings.simplefilter("error")          # warnings become exceptions
    try:
        old_api()
    except DeprecationWarning as error:
        print("raised:", error)
```

```text {filename="Output"}
1 DeprecationWarning old_api() is deprecated, use new_api()
raised: old_api() is deprecated, use new_api()
```

- `warnings.warn(message, category, stacklevel=2)` raises a warning. `stacklevel=2` blames the **caller**, not your function.
- Common categories: `DeprecationWarning`, `UserWarning`, `FutureWarning`, `ResourceWarning`.
- `catch_warnings(record=True)` collects warnings in a list. Use it in tests.
- `simplefilter("error")` turns warnings into exceptions.

{{< part "ops" "Pitfalls and checks" >}}

- `DeprecationWarning` is **hidden by default** unless it comes from `__main__`. Run tests with `python -W error::DeprecationWarning` or `pytest -W error` to see them.
- In CI, treat warnings as errors on a schedule, so you find deprecations before an upgrade breaks you.
- Never hide all warnings with `warnings.filterwarnings("ignore")` globally. Ignore **specific** ones and write a comment why.
- `catch_warnings` changes global state and is **not thread-safe**.

| Option | Effect |
|---|---|
| `-W error` | All warnings become errors |
| `-W ignore::DeprecationWarning` | Hide one category |
| `PYTHONWARNINGS=error` | Same, from the environment |

{{< part "impact" "What you can do now" >}}

- Warn users about deprecated code.
- Test that a warning is raised.
- Turn warnings into errors in CI.

{{< quiz id="wr1" q="What does stacklevel=2 do?" options="Blames the caller of your function|Doubles the warning|Hides the warning" answer="1" explain="It points the warning at the code that called your function." >}}
