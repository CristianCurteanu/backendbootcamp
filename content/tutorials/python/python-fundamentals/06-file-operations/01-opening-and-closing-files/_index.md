---
title: "Opening and Closing Files"
linkTitle: "Opening and Closing Files"
description: "Learn how open works, what file modes and paths mean, why every file must be closed, and how the with statement makes closing automatic and safe."
weight: 1
---

{{< part "concept" "Why files and why closing matters" >}}

Variables disappear when your program ends. A **file** keeps data after that, and it is how programs exchange data: configuration, logs, uploads, exports. Opening a file asks the **operating system** for a **file descriptor**, a small number that stands for the open file. The system gives each process only a limited number of them.

That is why you must **close** every file that you open:
- Closing **releases the descriptor**. A program that opens files and never closes them eventually fails with `OSError: Too many open files`.
- Closing **flushes the buffer**. Python collects written data in memory and writes it out in blocks. If the file is never closed (or flushed), data can be missing on disk.

The tool that does this safely is the **`with` statement**:
```text
with open("data.txt") as file:
    ...                          # use the file here
# the file is closed here, even if an error happened inside
```

The `open(path, mode, encoding=...)` function takes a **mode**: `"r"` read (default), `"w"` write (**erases** the file first), `"a"` append, `"x"` create (fails if it exists), and `"b"` added for **binary** data (`"rb"`, `"wb"`). Text files should always be opened with an explicit **encoding**, normally `"utf-8"`.

For paths, use **`pathlib.Path`**. It works on every operating system, and has helpers such as `exists()`, `read_text()` and `write_text()`.

The with statement closes the file even when an error happens.

```mermaid
flowchart LR
  O["open() gets a file handle"] --> U["Read or write"] --> C["close() flushes data and frees the handle"]
  U -->|error| C
```

{{< part "code" "open, with and pathlib" >}}

```python {output=auto}
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "notes.txt"                 # "/" joins path parts

    file = open(path, "w", encoding="utf-8")          # the manual way
    file.write("first line\n")
    file.close()                                       # without this, data may stay in the buffer
    print("closed manually:", file.closed)

    with open(path, "a", encoding="utf-8") as file:   # the safe way
        file.write("second line\n")
    print("closed by with:", file.closed)

    with open(path, encoding="utf-8") as file:
        print(file.read().splitlines())

    print(path.exists(), path.name, path.suffix, path.parent == Path(folder), path.stat().st_size)
    path.write_text("shortcut\n", encoding="utf-8")   # open, write and close in one call
    print(path.read_text(encoding="utf-8"), end="")

    try:
        with open(path, "x", encoding="utf-8"):        # "x" refuses to overwrite
            pass
    except FileExistsError as error:
        print("FileExistsError:", error.strerror)
```

```text {filename="Output"}
closed manually: True
closed by with: True
['first line', 'second line']
True notes.txt .txt True 23
shortcut
FileExistsError: File exists
```

`with` closes the file even when an error occurs inside the block:

```python {output=auto}
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "data.txt")
    path.write_text("a,b\n", encoding="utf-8")

    handle = None
    try:
        with open(path, encoding="utf-8") as handle:
            raise RuntimeError("something went wrong while reading")
    except RuntimeError as error:
        print("error:", error)
    print("file closed anyway:", handle.closed)

    with open(path, "wb") as binary:                   # binary mode: bytes, no encoding
        binary.write(bytes([0, 255, 10]))
    print(path.read_bytes(), len(path.read_bytes()))
    print("mode of the last handle:", binary.mode, "| name ends with data.txt:", binary.name.endswith("data.txt"))
```

```text {filename="Output"}
error: something went wrong while reading
file closed anyway: True
b'\x00\xff\n' 3
mode of the last handle: wb | name ends with data.txt: True
```

{{< part "ops" "Files in real programs" >}}

- **Always use `with`.** A forgotten `close()` is a leak that shows up only under load, in production. Python may close an unreferenced file for you in one implementation and not in another, so do not depend on it.
- **`"w"` destroys the content at once.** If your program crashes after opening with `"w"` and before it finishes writing, the old data is gone. For important files, write to a temporary file and **rename** it (see lesson 4).
- **Pick the right folder.** Relative paths (`"data.txt"`) are relative to the **current working directory**, which depends on how the program was started. Build paths from a known place (`Path(__file__).parent / "data.txt"`, or a configured directory).
- **Always set the encoding.** Without `encoding="utf-8"` Python uses the locale default, which differs between systems, and non-ASCII text then fails on one of them.
- **Do not trust file names from users.** A name such as `../../etc/passwd` can escape your upload folder (**path traversal**). Resolve the path, and check that it stays inside the allowed folder.
- **Use temporary files for temporary data.** The `tempfile` module creates files with safe names and permissions, and cleans up.
- **Descriptors are limited.** Check with `ulimit -n` on Linux. A service that handles many requests must close its files, and should use pooled connections for the rest.
- **Binary files need `"b"`.** Images, archives and PDFs opened in text mode are damaged by decoding and by newline changes.

| Symptom | Likely cause | First action |
|---|---|---|
| `OSError: [Errno 24] Too many open files` | Files opened and not closed | Use `with`, find the leak with `lsof -p <pid>` |
| The file is empty after the run | Not closed or flushed, or opened with `"w"` twice | Use `with`, check the mode |
| `FileNotFoundError` for a file that exists | A relative path and a different working directory | Build an absolute path |
| `UnicodeDecodeError` | A wrong or missing encoding | Pass `encoding=` explicitly |

{{< part "impact" "What you can do now" >}}

- Open files in the right mode, with the right encoding, and close them reliably with `with`.
- Use `pathlib` for paths, and read and write whole files with `read_text` and `write_text`.
- Avoid descriptor leaks, accidental overwrites and path problems.

{{< callout type="exercise" title="Exercise: Count lines and words" >}}
Write `count_file(path)` that returns a tuple `(lines, words)` for a UTF-8 text file. Use `with`. Raise `FileNotFoundError` (do not hide it) if the file is missing. Write `append_line(path, text)` that adds one line at the end, with the newline, creating the file if needed.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import tempfile
from pathlib import Path

def count_file(path) -> tuple[int, int]:
    lines = words = 0
    with open(path, encoding="utf-8") as file:
        for line in file:
            lines += 1
            words += len(line.split())
    return lines, words

def append_line(path, text: str) -> None:
    with open(path, "a", encoding="utf-8") as file:
        file.write(text + "\n")

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "log.txt")
    append_line(path, "hello brave new world")
    append_line(path, "second")
    assert count_file(path) == (2, 5)
    Path(folder, "empty.txt").write_text("")
    assert count_file(Path(folder, "empty.txt")) == (0, 0)
    try:
        count_file(Path(folder, "missing.txt"))
    except FileNotFoundError:
        print("missing file reported")
    else:
        raise AssertionError("expected FileNotFoundError")
```

</details>

{{< quiz id="file1" q="Why use the with statement to open files?" options="It closes the file even if an error happens|It makes reading faster|It creates the file" answer="0" explain="The with statement guarantees cleanup, so the file descriptor is released." >}}

**Further reading**

- [Python Tutorial: Reading and writing files](https://docs.python.org/3/tutorial/inputoutput.html#reading-and-writing-files)
- [Python Library: open](https://docs.python.org/3/library/functions.html#open)
- [Python Library: pathlib](https://docs.python.org/3/library/pathlib.html)
