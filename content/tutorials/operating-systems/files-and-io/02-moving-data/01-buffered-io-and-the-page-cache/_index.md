---
title: "Buffered I/O and the Page Cache"
linkTitle: "Buffered I/O and the Page Cache"
description: "Learn the layers between write and the disk, why a crash can lose data, and how to write files safely with flush, fsync and atomic rename."
weight: 1
---

{{< part "concept" "Why there are layers between write and the disk" >}}

A disk is much slower than memory. To hide this, data passes through **layers of buffering**:

1. **Your program's buffer** (for example Python's `BufferedWriter`): small writes are collected into one larger write.
2. The **kernel page cache**: `write()` returns as soon as the data is **in the page cache**. The kernel writes it to the disk **later** (*write-back*).
3. The **disk's own cache** and the disk itself.

Reads use the page cache too. The **second read** of the same file is fast, because the data is already in memory.

The result: when `write()` returns, the data is **not yet safe on disk**. A power loss or a crash can lose it. To make data **durable**, you must call `flush()` (your buffer to the kernel) and `os.fsync()` (kernel cache to the disk).

Writes go to a user buffer, then the kernel page cache, and only later to the disk.

```mermaid
flowchart LR
  A["write() in the program"] --> B["user-space buffer"] -->|"flush"| C["kernel page cache"] -->|"fsync or later"| D["disk"]
```

{{< part "code" "Count the writes, and make a write durable" >}}

How many system calls does a loop of small writes make? Count with `strace`:

```bash {output=auto}
strace -e trace=write -o default.txt python3 -c "
f = open('out.txt', 'w')
for i in range(1000): f.write('line\n')
f.close()"
strace -e trace=write -o linebuf.txt python3 -c "
f = open('out.txt', 'w', buffering=1)
for i in range(1000): f.write('line\n')
f.close()"
echo "default buffering: $(grep -c '^write(3,' default.txt) write call(s)"
echo "line buffering:    $(grep -c '^write(3,' linebuf.txt) write call(s)"
```

```text {filename="Output"}
default buffering: 1 write call(s)
line buffering:    1000 write call(s)
```

The default buffer (8 KB) collected 1,000 small writes into one system call. Now the three levels of "written":

```python {output=auto}
import os
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "journal.log")
    with open(path, "w", encoding="utf-8") as f:
        f.write("order 1 paid\n")
        print("after write(): visible to another reader?", path.stat().st_size > 0)   # still in Python's buffer
        f.flush()
        print("after flush(): visible to another reader?", path.stat().st_size > 0)   # now in the kernel
        os.fsync(f.fileno())                                                          # now on the disk
        print("after fsync(): durable, size", path.stat().st_size)
```

```text {filename="Output"}
after write(): visible to another reader? False
after flush(): visible to another reader? True
after fsync(): durable, size 13
```

{{< part "ops" "Safe file updates, and cache myths" >}}

- **Atomic replace:** to update a file safely, write a **temporary file in the same folder**, `flush`, `fsync`, then `os.replace(tmp, target)`. Readers see either the **old** file or the **new** one, never half of it.
- **Databases call `fsync`** on commit. It is slow on purpose: this is the price of durability.
- **"Memory is used by buff/cache" is not a leak.** The kernel uses free memory for the page cache and gives it back when programs need it. Read `available`, not `free`.
- `sync` or `fsync` do **not** make a crash harmless if the program wrote a half-finished structure. Design files so that a partial write is detectable.

```bash {output=auto}
awk '/^(MemTotal|MemFree|Cached):/ {printf "%s present: %s\n", $1, ($2 > 0 ? "yes" : "no")}' /proc/meminfo
```

```text {filename="Output"}
MemTotal: present: yes
MemFree: present: yes
Cached: present: yes
```

| Symptom | Likely cause | First action |
|---|---|---|
| A file is empty or truncated after a crash | Data was only in caches | Use atomic replace and `fsync` |
| `free` shows little free memory | The page cache uses it | Check `available` |
| Writes are very slow | `fsync` after every small write | Batch writes, then `fsync` once |

{{< part "impact" "What you can do now" >}}

- Name the buffering layers between `write()` and the disk.
- Use `flush`, `fsync` and `os.replace` for crash-safe updates.
- Count system calls with `strace`, and read cache numbers without worry.

{{< callout type="exercise" title="Exercise: Write a file atomically" >}}
Write `atomic_write(path, text)`. It writes the text to a temporary file in the **same folder**, calls `flush` and `fsync`, and then replaces the target with `os.replace`. If an error happens while writing, the **original file must stay unchanged** and no temporary file may be left behind.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
import tempfile
from pathlib import Path

def atomic_write(path: str, text) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    fd, temp_path = tempfile.mkstemp(dir=folder)             # same folder = same file system
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text() if callable(text) else text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, path)                           # atomic
    except BaseException:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        raise

with tempfile.TemporaryDirectory() as folder:
    target = Path(folder, "config.json")
    atomic_write(str(target), "version 1")
    assert target.read_text(encoding="utf-8") == "version 1"
    atomic_write(str(target), "version 2")
    assert target.read_text(encoding="utf-8") == "version 2"

    def failing() -> str:
        raise RuntimeError("disk full")

    try:
        atomic_write(str(target), failing)
    except RuntimeError:
        pass
    assert target.read_text(encoding="utf-8") == "version 2"      # the original is intact
    assert [p.name for p in Path(folder).iterdir()] == ["config.json"]   # no temp file left
```

</details>

{{< quiz id="buf1" q="Which call forces data from the kernel cache to the disk?" options="os.fsync|file.write|file.flush" answer="1" explain="flush moves data to the kernel. fsync asks the kernel to write it to the disk." >}}

**Further reading**

- [Linux man-pages: fsync](https://man7.org/linux/man-pages/man2/fsync.2.html)
- [Python Library: io, buffered streams](https://docs.python.org/3/library/io.html#buffered-streams)
- [Linux kernel documentation: Page cache](https://docs.kernel.org/admin-guide/mm/concepts.html#page-cache)
