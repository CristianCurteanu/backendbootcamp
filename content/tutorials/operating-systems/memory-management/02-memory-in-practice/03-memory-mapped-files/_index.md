---
title: "Memory-Mapped Files"
linkTitle: "Memory-Mapped Files"
description: "Learn how mmap maps a file into memory so you can read and change it like a bytearray, how the page cache makes it fast, and when to prefer it over read()."
weight: 3
---

{{< part "concept" "Why map a file instead of reading it" >}}

Normally you call `read()`: the kernel copies bytes from the **page cache** into **your buffer**. With **memory mapping** (`mmap`), the kernel maps the file's pages **directly into your address space**. You access the file like a big `bytearray`. The kernel loads pages **on demand** (page faults), and there is **no extra copy**.

Good uses: very large files, **random access** (jump to any offset), searching, and **sharing** one file between processes (they all see the same pages).

The file is still on disk. Memory mapping only changes **how** you access it.

mmap maps a file into the address space, and the page cache backs it.

```mermaid
flowchart LR
  P["Process address space"] --> M["mapped region"] --> PC["page cache"] --> F["file on disk"]
```

{{< part "code" "Read, search and change a file through memory" >}}

```python {output=auto}
import mmap
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "log.txt")
    path.write_bytes(b"INFO start\nERROR disk full\nINFO retry\nERROR timeout\n")

    with open(path, "r+b") as f, mmap.mmap(f.fileno(), 0) as view:      # 0 = map the whole file
        print("size:", len(view))
        print("first bytes:", view[:4])
        print("first ERROR at offset:", view.find(b"ERROR"))
        print("number of lines:", view[:].count(b"\n"))      # slicing copies: fine for a tiny file

        view[:4] = b"WARN"                       # write through memory, same length only
        view.flush()                             # ask the kernel to write it to disk

    print(path.read_bytes()[:10])
```

```text {filename="Output"}
size: 52
first bytes: b'INFO'
first ERROR at offset: 11
number of lines: 4
b'WARN start'
```

- `mmap.mmap(fileno, 0)` maps the whole file. The object supports slicing, `find` and slice assignment.
- Assigning through the map changes the **file**. `flush()` asks the kernel to write the changes to disk.
- You cannot change the **length** of the file through the map.

{{< part "ops" "Limits and surprises" >}}

- **Empty files cannot be mapped:** `mmap` raises `ValueError`. Check the size first.
- **If another process shortens the file** while you have it mapped, touching the missing part can crash your process with `SIGBUS`. Do not map files that others truncate.
- **Errors are less visible.** A disk read error becomes a signal, not an `OSError` with a clear message.
- **Memory use is shared with the page cache.** Mapped pages count toward the file cache. They can be dropped and read again, so mapping a 10 GB file does not need 10 GB of RAM.
- Use **`read()` in chunks** for simple sequential processing. Use `mmap` when random access or sharing helps.

```python {output=auto}
import mmap
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    empty = Path(folder, "empty")
    empty.write_bytes(b"")
    try:
        with open(empty, "rb") as f:
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    except ValueError as error:
        print("ValueError:", error)
```

```text {filename="Output"}
ValueError: cannot mmap an empty file
```

| Symptom | Likely cause | First action |
|---|---|---|
| `ValueError: cannot mmap an empty file` | File size is 0 | Check `stat().st_size` first |
| Process dies with `Bus error` | The file was truncated while mapped | Avoid mapping files that others shrink |
| Changes do not appear in other tools right away | Not flushed | Call `flush()`, or close the map |

{{< part "impact" "What you can do now" >}}

- Explain what a memory-mapped file is, and why it needs no extra copy.
- Search and edit a file through `mmap`.
- Know the limits: empty files, truncation and fixed length.

{{< callout type="exercise" title="Exercise: Count lines in a large file with mmap" >}}
Write `count_lines_mmap(path)` that counts newline bytes by scanning the **mapped** file with `find`, without reading the whole file into a bytes object. Return `0` for an empty file (remember that an empty file cannot be mapped). Compare with a normal read.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import mmap
import tempfile
from pathlib import Path

def count_lines_mmap(path: str) -> int:
    with open(path, "rb") as f:
        if Path(path).stat().st_size == 0:
            return 0
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as view:
            count, position = 0, view.find(b"\n")
            while position != -1:
                count += 1
                position = view.find(b"\n", position + 1)
            return count

with tempfile.TemporaryDirectory() as folder:
    big = Path(folder, "big.txt")
    big.write_bytes(b"line of text\n" * 50_000)
    assert count_lines_mmap(str(big)) == 50_000 == big.read_bytes().count(b"\n")
    empty = Path(folder, "empty.txt")
    empty.write_bytes(b"")
    assert count_lines_mmap(str(empty)) == 0
    no_newline = Path(folder, "single.txt")
    no_newline.write_bytes(b"one line without a newline")
    assert count_lines_mmap(str(no_newline)) == 0
```

</details>

{{< quiz id="mm1" q="What does mmap change about reading a file?" options="The file is mapped into memory and loaded on demand|The file is deleted from disk|The file is encrypted" answer="1" explain="Pages of the file appear in the address space and are loaded when touched." >}}

**Further reading**

- [Python Library: mmap](https://docs.python.org/3/library/mmap.html)
- [Linux man-pages: mmap](https://man7.org/linux/man-pages/man2/mmap.2.html)
- [Linux man-pages: msync](https://man7.org/linux/man-pages/man2/msync.2.html)
