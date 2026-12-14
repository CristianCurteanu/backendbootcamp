---
title: 'Regression tests package for Python'
description: 'Understand the test package, CPython''s own regression test suite. Learn what it is, how to run it, and why your tests should not live there.'
linkTitle: 'Regression tests package for Python'
weight: 6
---

{{< part "concept" "What the test package is" >}}

The **test** package contains the tests of **CPython itself**: thousands of tests that check Python's own modules. Python's developers run them to make sure a change did not break anything.

It is **not** a place for your tests, and it is **not a testing tool** for your project. For your own code use `unittest` or `pytest`.

{{< part "code" "Run a part of the suite" >}}

These commands run the CPython tests. They need the `test` package, which some Linux systems install separately (for example `libpython3-testsuite` on Debian and Ubuntu). They are not run here.

```bash
python -m test test_json           # run the json tests of CPython
python -m test -v test_math        # same, with details
python -m test --list-tests | head # list available test modules
```

To test **your own** project, put your tests in a `tests/` folder and run:

```python {output=auto}
import importlib.util

print("test package installed:", importlib.util.find_spec("test") is not None)
print("unittest available:", importlib.util.find_spec("unittest") is not None)
```

```text {filename="Output"}
test package installed: True
unittest available: True
```

- `python -m test` is a test runner made for CPython. Its options (`-j` for parallel runs, `-u` for resources) are for Python developers.
- The first output line above depends on how Python was installed on your system.

{{< part "ops" "Pitfalls and checks" >}}

- Do not name your own package `test`. It will clash with the standard `test` package, and imports can silently load the wrong one. Use `tests`.
- Do not import from `test.*` in your own code. The package is **internal** and can change between Python versions.
- If you contribute to CPython, follow the Python Developer's Guide.

| Need | Use |
|---|---|
| Test your project | `unittest` or `pytest` in `tests/` |
| Test Python itself | `python -m test` |

{{< part "impact" "What you can do now" >}}

- Explain what the `test` package is for.
- Avoid the name clash by naming your folder `tests`.
- Run the right tool for the right job.

{{< quiz id="tst1" q="What is the test package?" options="Your test framework|CPython's own tests|A mocking library" answer="2" explain="It holds the regression tests of the Python interpreter." >}}
