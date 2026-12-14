---
title: 'Utilities for the Python test suite'
description: 'Learn why test.support is internal, and use public standard-library tools instead: skip decorators, redirect_stdout, patch.dict and tempfile.'
linkTitle: 'Utilities for the Python test suite'
weight: 7
---

{{< part "concept" "Why not test.support" >}}

**test.support** is a helper module used by CPython's own tests. It is **not a public API**. Its functions can change or disappear in any Python release, and it is not installed on all systems. Do not import it in your project.

The good news: the standard library already has public tools for the same jobs.

{{< part "code" "Public replacements" >}}

```python {output=auto}
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

class Examples(unittest.TestCase):
    @unittest.skipIf(sys.platform == "win32", "needs a POSIX system")
    def test_skip(self) -> None:
        self.assertTrue(True)

    def test_captured_output(self) -> None:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            print("captured")
        self.assertEqual(buffer.getvalue(), "captured\n")

    def test_environment(self) -> None:
        with mock.patch.dict(os.environ, {"APP_MODE": "test"}):
            self.assertEqual(os.environ["APP_MODE"], "test")
        self.assertNotIn("APP_MODE", os.environ)

    def test_temp_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "x.txt").write_text("data", encoding="utf-8")
            self.assertTrue(Path(folder, "x.txt").exists())

result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Examples))
print(result.testsRun, result.wasSuccessful(), len(result.skipped))
```

```text {filename="Output"}
4 True 0
```

| In `test.support` | Public tool |
|---|---|
| `captured_stdout()` | `contextlib.redirect_stdout(io.StringIO())` |
| `EnvironmentVarGuard` | `mock.patch.dict(os.environ, ...)` |
| `temp_dir()` | `tempfile.TemporaryDirectory()` |
| `requires(...)`, `skip_unless_...` | `unittest.skipIf`, `unittest.skipUnless` |

{{< part "ops" "Pitfalls and checks" >}}

- If an old tutorial says `from test.support import ...`, replace it with the public tool in the table.
- Platform-specific tests should use `skipIf` or `skipUnless` with a reason, so the report explains the skip.
- Use `addCleanup` or context managers so cleanup always happens, even when a test fails.

{{< part "impact" "What you can do now" >}}

- Avoid internal APIs that can break.
- Capture output, patch the environment and use temporary folders in tests.
- Skip tests with a clear reason.

{{< quiz id="ts1" q="Which tool captures printed output in tests?" options="contextlib.redirect_stdout|test.support|sys.exit" answer="1" explain="`redirect_stdout` sends prints to a buffer you can inspect." >}}
