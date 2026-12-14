---
title: 'Unit testing framework'
description: 'Write and run automated tests with unittest. Use TestCase, assertions, setUp, subTest and assertRaises, and read the test results.'
linkTitle: 'Unit testing framework'
weight: 4
---

{{< part "concept" "Why unittest" >}}

An **automated test** runs your code and checks the result for you. Tests find bugs early and let you change code without fear. **unittest** is the test framework that comes with Python. Many teams use `pytest` on top, but pytest runs unittest tests too, so what you learn here still applies.

{{< part "code" "A test case" >}}

```python {output=auto}
import io
import unittest

def divide(a: float, b: float) -> float:
    if b == 0:
        raise ValueError("b must not be zero")
    return a / b

class DivideTests(unittest.TestCase):
    def setUp(self) -> None:
        self.numbers = [(10, 2, 5), (9, 3, 3), (1, 4, 0.25)]

    def test_values(self) -> None:
        for a, b, expected in self.numbers:
            with self.subTest(a=a, b=b):
                self.assertAlmostEqual(divide(a, b), expected)

    def test_zero(self) -> None:
        with self.assertRaises(ValueError):
            divide(1, 0)

    def test_wrong_on_purpose(self) -> None:
        self.assertEqual(divide(6, 3), 3)

suite = unittest.defaultTestLoader.loadTestsFromTestCase(DivideTests)
stream = io.StringIO()
result = unittest.TextTestRunner(stream=stream).run(suite)
print("tests run:", result.testsRun, "| ok:", result.wasSuccessful(), "| failures:", len(result.failures))
```

```text {filename="Output"}
tests run: 3 | ok: False | failures: 1
```

- A test is a method whose name starts with `test`.
- `setUp()` runs before **each** test. `tearDown()` runs after.
- Useful assertions: `assertEqual`, `assertTrue`, `assertIn`, `assertRaises`, `assertAlmostEqual`.
- `subTest` runs several cases in one test and reports each failure.
- The third test is wrong on purpose (`6 / 3` is `2`, not `3`). That is why the result shows one failure and `ok: False`. In a real run, the report names the test and the line.

{{< part "ops" "Pitfalls and checks" >}}

- Run tests from the terminal: `python -m unittest` (finds `test*.py`) or `python -m unittest -v tests.test_math`.
- Each test must be **independent**. Do not rely on the order of tests.
- Use `assertAlmostEqual` for floats, never `assertEqual`.
- A test that hits the network or a real database is slow and fragile. Replace them with fakes (`unittest.mock`, next lesson).
- In CI, a non-zero exit code means failure. `python -m unittest` does this for you.

{{< part "impact" "What you can do now" >}}

- Write test cases with setup, subtests and error checks.
- Run tests and read results.
- Keep tests independent and fast.

{{< quiz id="ut1" q="Which method name makes unittest run a test?" options="check_x|test_x|run_x" answer="2" explain="Methods starting with `test` are collected." >}}
