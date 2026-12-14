---
title: "Reading and Writing Files"
linkTitle: "Reading and Writing Files"
description: "Learn the ways to read and write text and binary files, how to process large files line by line, and how seek, newline and encoding affect your data."
weight: 2
---

{{< part "concept" "Why the reading method matters" >}}

There are several ways to read a file, and they differ in one important way: **how much goes into memory at once**.

- `file.read()` returns the **whole file** as one string. Simple, but a 5 GB file needs 5 GB of memory.
- `file.readline()` returns **one line**. `file.readlines()` returns **all lines** as a list (again all in memory).
- **Iterating over the file** (`for line in file:`) gives **one line at a time**, and memory use stays small. This is the right default.
- `file.read(size)` reads a **block** of at most `size` characters or bytes. It is the tool for binary data and for very large files.

Writing:
- `file.write(text)` writes a string, and does **not** add a newline. `file.writelines(list)` writes many strings, also without newlines.
- `print(text, file=file)` adds a newline for you.

A file object has a **position**. `file.tell()` tells you where it is, and `file.seek(n)` moves it. After you write, to read the same data you must seek back to the start. Mode `"r+"` reads and writes without erasing, `"w+"` erases first.

{{< part "code" "Read and write in different ways" >}}

```python {output=auto}
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "numbers.txt")
    with open(path, "w", encoding="utf-8") as file:
        file.write("alpha\n")
        file.writelines(["beta\n", "gamma\n"])         # no newlines are added for you
        print("delta", file=file)                       # print adds the newline

    with open(path, encoding="utf-8") as file:
        print(repr(file.readline()))                    # one line, with its newline
        print(repr(file.read(4)), file.tell())          # the next 4 characters
        file.seek(0)                                    # back to the start
        print([line.rstrip("\n") for line in file])     # iterate: one line at a time

    print(path.read_text(encoding="utf-8").splitlines())
    with open(path, "r+", encoding="utf-8") as file:    # read and write, without erasing
        file.seek(0, 2)                                 # to the end
        file.write("epsilon\n")
    print(len(path.read_text(encoding="utf-8").splitlines()), "lines now")
```

```text {filename="Output"}
'alpha\n'
'beta' 10
['alpha', 'beta', 'gamma', 'delta']
['alpha', 'beta', 'gamma', 'delta']
5 lines now
```

Reading a large file by blocks and lines keeps memory small. This writes a file with 100,000 lines, and then finds some of them without holding the file in memory:

```python {output=auto}
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "big.log")
    with open(path, "w", encoding="utf-8") as file:
        for number in range(100_000):
            file.write(f"line {number}: {'ERROR' if number % 25000 == 0 else 'ok'}\n")

    errors = []
    with open(path, encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):      # one line in memory at a time
            if "ERROR" in line:
                errors.append(line_number)
    print("lines with ERROR:", errors)

    size = 0
    with open(path, "rb") as file:
        while block := file.read(64 * 1024):                     # 64 KiB blocks
            size += len(block)
    print("bytes read in blocks:", size == path.stat().st_size)

    text = "line one\r\nline two\r\n"
    path.write_bytes(text.encode())
    print(repr(path.read_text()), repr(path.read_bytes()[:10]))    # Python translates \r\n to \n when reading text

    path.write_text("café\n", encoding="utf-8")
    print(path.read_bytes(), len(path.read_text(encoding="utf-8")))
```

```text {filename="Output"}
lines with ERROR: [1, 25001, 50001, 75001]
bytes read in blocks: True
'line one\nline two\n' b'line one\r\n'
b'caf\xc3\xa9\n' 5
```

- Text mode translates line endings (`\r\n` becomes `\n`). Binary mode keeps the bytes as they are.
- `"café"` is 4 characters but 5 bytes in UTF-8.

{{< part "ops" "Reading and writing in real systems" >}}

- **Stream, do not load.** Reading a whole upload or log file with `read()` can use all the memory and kill the process. Iterate over lines, or read in blocks. The same rule holds for writing large results: write as you go.
- **Writes are buffered.** Data may not be on disk when `write()` returns. `flush()` pushes it to the operating system, and `os.fsync(file.fileno())` asks the system to put it on the disk. Use it where losing data is not acceptable.
- **Concurrent writers.** Two processes that append to the same file can mix their lines. Use one writer, the `logging` module (which handles threads), or a proper queue or database.
- **Check what you read.** A file can be truncated, or have invalid encoding, or have very long lines. Set limits on size, and handle `UnicodeDecodeError`.
- **Line endings.** Open files that you create for other systems with `newline=""` when using `csv` (next lesson), and avoid editing `\r\n` by hand.
- **Copy and move with `shutil`.** `shutil.copyfile`, `shutil.move` and `shutil.copytree` handle large files and edge cases. Do not read a file in and write it out yourself.
- **Permissions.** Files that you create get the default permissions. For secrets, restrict them (`os.chmod(path, 0o600)`).
- **Newline at the end.** A file without a final newline gives a last line without `\n`. Use `rstrip("\n")` or `splitlines()` when you split text, so that the code works for both.

| Symptom | Likely cause | First action |
|---|---|---|
| Out of memory on a big file | `read()` or `readlines()` on the whole file | Iterate over the file |
| Extra empty lines in the output | A line already has `\n`, and `print` adds another | Use `end=""` or strip the line |
| Data is missing after a crash | Buffered writes were not flushed | `flush()` and `fsync`, or write to a temp file and rename |
| Mixed-up log lines from two programs | Concurrent appends | Use one writer or `logging` |

{{< part "impact" "What you can do now" >}}

- Read files whole, by line and by block, and write text and binary data.
- Process files of any size with a small, fixed amount of memory.
- Understand buffering, line endings and the position of a file, and avoid data loss.

{{< callout type="exercise" title="Exercise: Tail of a file" >}}
Write `tail(path, n)` that returns the last `n` lines of a text file as a list (without the line ends), reading the file **one line at a time** and keeping only `n` lines in memory (use `collections.deque` with `maxlen`). If the file has fewer than `n` lines, return all of them. `n` less than 1 must raise `ValueError`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import tempfile
from collections import deque
from pathlib import Path

def tail(path, n: int) -> list[str]:
    if n < 1:
        raise ValueError("n must be at least 1")
    last: deque[str] = deque(maxlen=n)
    with open(path, encoding="utf-8") as file:
        for line in file:
            last.append(line.rstrip("\n"))
    return list(last)

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "log.txt")
    path.write_text("".join(f"line {i}\n" for i in range(1, 8)), encoding="utf-8")
    assert tail(path, 3) == ["line 5", "line 6", "line 7"]
    assert tail(path, 100) == [f"line {i}" for i in range(1, 8)]
    path.write_text("", encoding="utf-8")
    assert tail(path, 2) == []
    try:
        tail(path, 0)
    except ValueError:
        print("n=0 rejected")
    else:
        raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="rw1" q="Which way of reading keeps memory use small for a huge text file?" options="Iterating over the file line by line|file.read()|file.readlines()" answer="0" explain="Iterating gives one line at a time, so the whole file is never in memory." >}}

**Further reading**

- [Python Tutorial: Methods of file objects](https://docs.python.org/3/tutorial/inputoutput.html#methods-of-file-objects)
- [Python Library: io](https://docs.python.org/3/library/io.html)
- [Python Library: shutil](https://docs.python.org/3/library/shutil.html)
