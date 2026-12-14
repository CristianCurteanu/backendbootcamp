---
title: "Error Handling in File Operations"
linkTitle: "Error Handling in File Operations"
description: "Learn which errors file operations raise, how to handle them precisely, and how to write files safely with temporary files and atomic renames."
weight: 4
---

{{< part "concept" "Why file errors need a plan" >}}

Files live outside your program. They can be missing, locked, protected, full or damaged, and you cannot know this until you try. Checking first (`if path.exists():`) does not help much: the situation can change between the check and the use. Python programmers usually **try the operation and handle the error** (EAFP, see the exception lesson).

Errors are subclasses of **`OSError`**. The ones you will meet most:
- `FileNotFoundError`: the file or a folder in the path does not exist.
- `PermissionError`: you are not allowed to read or write it.
- `IsADirectoryError`, `NotADirectoryError`: the path is the wrong kind of thing.
- `FileExistsError`: you tried to create something that exists (`mode="x"`, `mkdir`).
- `UnicodeDecodeError` (a `ValueError`): the bytes are not valid in the chosen encoding.
- `OSError` with an `errno`: other system errors, such as a full disk (`ENOSPC`).

The second half of the problem is **partial writes**. If a program stops in the middle of writing a file, the file is left half written. The safe pattern is: **write to a temporary file in the same folder, then rename it over the target**. A rename is **atomic** on the same file system, so readers see either the complete old file or the complete new file.

{{< part "code" "Handle errors, then write safely" >}}

```python {output=auto}
import tempfile
from pathlib import Path

def read_text(path):
    try:
        with open(path, encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        return None                                    # absence is a normal case here
    except IsADirectoryError:
        raise ValueError(f"{path} is a directory, not a file") from None

with tempfile.TemporaryDirectory() as folder:
    print(read_text(Path(folder, "missing.txt")))
    try:
        read_text(folder)
    except ValueError as error:
        print("ValueError:", str(error).replace(folder, "<folder>"))

    binary = Path(folder, "binary.dat")
    binary.write_bytes(b"\xff\xfe\x00")
    try:
        binary.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        print("UnicodeDecodeError:", error.reason)
    print(repr(binary.read_text(encoding="utf-8", errors="replace")))

    nested = Path(folder, "reports", "2025", "march.txt")
    try:
        nested.write_text("x")
    except FileNotFoundError:
        print("the parent folders do not exist yet")
    nested.parent.mkdir(parents=True, exist_ok=True)      # create them, and do not fail if they exist
    nested.write_text("ready", encoding="utf-8")
    print(nested.read_text(encoding="utf-8"))

    error = None
    try:
        open(folder, "w")
    except OSError as caught:
        error = caught
    print(type(error).__name__, isinstance(error, OSError))
```

```text {filename="Output"}
None
ValueError: <folder> is a directory, not a file
UnicodeDecodeError: invalid start byte
'��\x00'
the parent folders do not exist yet
ready
IsADirectoryError True
```

The atomic write pattern, step by step:

```python {output=auto}
import os
import tempfile
from pathlib import Path

def atomic_write(path, text: str) -> None:
    path = Path(path)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())                    # make sure the data is on the disk
        os.replace(temporary, path)                    # an atomic swap on the same file system
    except BaseException:
        Path(temporary).unlink(missing_ok=True)        # never leave a temporary file behind
        raise

with tempfile.TemporaryDirectory() as folder:
    target = Path(folder, "config.json")
    atomic_write(target, '{"version": 1}')
    atomic_write(target, '{"version": 2}')
    print(target.read_text(encoding="utf-8"))
    print("no leftover files:", [p.name for p in Path(folder).iterdir()] == ["config.json"])

    try:
        atomic_write(Path(folder, "missing_dir", "x.txt"), "data")
    except FileNotFoundError:
        print("failed before creating anything")
    print("old file intact:", target.read_text(encoding="utf-8"))
```

```text {filename="Output"}
{"version": 2}
no leftover files: True
failed before creating anything
old file intact: {"version": 2}
```

{{< part "ops" "Making file code robust" >}}

- **Catch specific errors.** `except FileNotFoundError` is clear. `except Exception: pass` hides real problems. Handle what you understand, and let the rest fail loudly.
- **Decide who should handle it.** A low-level function usually should not print an error and carry on. Let it raise, and let the caller (which knows the context) decide to retry, use a default or stop.
- **Use `exist_ok=True` and `missing_ok=True`** (`mkdir`, `unlink`) to make operations **idempotent**: running them twice has the same result as once. This helps in retries and restarts.
- **Write files atomically,** as shown, for configuration, state and exports that other programs read. A reader must never see a half-written file.
- **Disks fill up.** `OSError: [Errno 28] No space left on device` happens in production. Monitor free space, and make sure a failed write does not destroy the old data (the atomic pattern does that).
- **Permissions and ownership.** A service often runs as a different user than you. Test with that user, and give files the least permission that works.
- **Security.** Do not open files by names that come from users without checking them (path traversal). Use `Path.resolve()` and check `is_relative_to(base)`. Do not create temporary files with predictable names in shared folders. Use `tempfile`.
- **Log the path and the error.** `logging.exception("could not read %s", path)` gives the information that you need at 3 a.m.
- **Network file systems** (NFS, SMB) have weaker guarantees and slower errors. Add time-outs and retries at a higher level.

| Symptom | Likely cause | First action |
|---|---|---|
| `FileNotFoundError` on write | The folder does not exist | `path.parent.mkdir(parents=True, exist_ok=True)` |
| `PermissionError` | The service user cannot access the path | Check owner and mode, run as the right user |
| A config file is half written after a crash | A direct write with `"w"` | Write atomically |
| `No space left on device` | A full disk | Free space, add monitoring, keep the old file until the new one is complete |

{{< part "impact" "What you can do now" >}}

- Name and handle the common file errors precisely, and make operations idempotent.
- Write files atomically with a temporary file, `fsync` and `os.replace`.
- Protect your service against missing folders, bad encodings, full disks and unsafe paths.

{{< callout type="exercise" title="Exercise: Safe path inside a folder" >}}
Write `safe_join(base, user_path)` that returns the absolute path of `user_path` inside the folder `base`, and raises `ValueError` if the result would be **outside** `base` (for example `../secret.txt` or an absolute path such as `/etc/passwd`). Use `Path.resolve()` and `is_relative_to`. Write `save_upload(base, user_path, data)` that uses it, creates missing parent folders, and writes the bytes.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import tempfile
from pathlib import Path

def safe_join(base, user_path: str) -> Path:
    base = Path(base).resolve()
    candidate = (base / user_path).resolve()
    if not candidate.is_relative_to(base):
        raise ValueError(f"path escapes the base folder: {user_path!r}")
    return candidate

def save_upload(base, user_path: str, data: bytes) -> Path:
    target = safe_join(base, user_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target

with tempfile.TemporaryDirectory() as folder:
    saved = save_upload(folder, "photos/2025/cat.jpg", b"\xff\xd8")
    assert saved.read_bytes() == b"\xff\xd8"
    assert saved.is_relative_to(Path(folder).resolve())
    for bad in ("../secret.txt", "/etc/passwd", "photos/../../x"):
        try:
            safe_join(folder, bad)
        except ValueError:
            continue
        raise AssertionError(f"{bad!r} must be rejected")
    assert safe_join(folder, "a/../b.txt").name == "b.txt"
    print("unsafe paths rejected")
```

</details>

{{< quiz id="err1" q="Why write a file to a temporary name and then rename it?" options="A rename is atomic, so readers never see a half-written file|It is faster|It uses less disk space" answer="0" explain="On the same file system os.replace swaps the file in one step, so no reader sees partial data." >}}

**Further reading**

- [Python Library: Built-in exceptions, OS exceptions](https://docs.python.org/3/library/exceptions.html#os-exceptions)
- [Python Library: tempfile](https://docs.python.org/3/library/tempfile.html)
- [Python Library: os.replace](https://docs.python.org/3/library/os.html#os.replace)
