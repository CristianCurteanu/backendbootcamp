---
title: "File Descriptors and Standard Streams"
linkTitle: "File Descriptors and Standard Streams"
description: "Learn how a process refers to open files with small numbers, what stdin, stdout and stderr are, how redirection works, and how to avoid leaks."
weight: 2
---

{{< part "concept" "Why a number identifies an open file" >}}

When a program opens a file, the kernel does the work and returns a small number: a **file descriptor (fd)**. The process keeps a **table** of its open descriptors. Every later call (`read`, `write`, `close`) uses this number.

Descriptors refer to **many kinds of things**, not only files: **pipes**, **sockets**, terminals and devices. This is the Unix idea that "everything is a file".

Three descriptors are open when a process starts:

| Number | Name | Default |
|---|---|---|
| 0 | standard input (stdin) | the keyboard, or a pipe |
| 1 | standard output (stdout) | the terminal, or a pipe |
| 2 | standard error (stderr) | the terminal |

A new `open` returns the **lowest free number**. **Redirection** (`> file`, `2>&1`) means changing what descriptors 0, 1 and 2 point to, before the program starts.

Every process starts with three open file descriptors.

```mermaid
flowchart LR
  K["keyboard"] --> F0["fd 0: stdin"] --> P["process"]
  P --> F1["fd 1: stdout"] --> T["terminal or file"]
  P --> F2["fd 2: stderr"] --> T
```

{{< part "code" "See descriptors, copy them and redirect output" >}}

```python {output=auto}
import os
import tempfile
from pathlib import Path

print(sorted(int(name) for name in os.listdir("/proc/self/fd"))[:3], "<- 0, 1, 2 are open at the start")

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "data.txt")
    path.write_text("hello", encoding="utf-8")

    fd = os.open(path, os.O_RDONLY)
    print("the new descriptor is 3 or higher:", fd >= 3)
    copy = os.dup(fd)                                    # a second descriptor, same open file
    print("different numbers:", fd != copy)
    print(os.read(fd, 2), os.read(copy, 2))              # they SHARE the read position
    os.close(fd)
    os.close(copy)

    out = Path(folder, "out.txt")
    pid = os.fork()
    if pid == 0:                                         # child: point fd 1 at a file
        target = os.open(out, os.O_WRONLY | os.O_CREAT, 0o600)
        os.dup2(target, 1)
        os.write(1, b"this goes to the file, not to the screen\n")
        os._exit(0)
    os.waitpid(pid, 0)
    print("file got the output:", out.read_text(encoding="utf-8").strip())
```

```text {filename="Output"}
[0, 1, 2] <- 0, 1, 2 are open at the start
the new descriptor is 3 or higher: True
different numbers: True
b'he' b'll'
file got the output: this goes to the file, not to the screen
```

- `os.dup(fd)` makes another number for the same open file. They share the **read/write position**.
- `os.dup2(target, 1)` makes fd 1 point to `target`. This is how the shell does `> file`.

{{< part "ops" "'Too many open files'" >}}

Every process has a **limit** on open descriptors (`ulimit -n`, often 1024 by default on older systems, much higher on newer ones). A program that **forgets to close** files, sockets or pipes reaches the limit, and `open` fails with `OSError: [Errno 24] Too many open files`.

```python {output=auto}
import os

def open_fds() -> int:
    return len(os.listdir("/proc/self/fd"))

baseline = open_fds()
leaked = [open("/dev/null") for _ in range(5)]          # never closed
print("descriptors leaked:", open_fds() - baseline)
for handle in leaked:
    handle.close()
print("after closing:", open_fds() - baseline)

with open("/dev/null") as f:                              # `with` closes for you
    inside = open_fds() - baseline
print("inside `with`:", inside, "| after:", open_fds() - baseline)
```

```text {filename="Output"}
descriptors leaked: 5
after closing: 0
inside `with`: 1 | after: 0
```

Reproduce the error safely in a child process with a small limit:

```python {output=auto}
import subprocess
import sys

code = """
import resource
resource.setrlimit(resource.RLIMIT_NOFILE, (20, 20))
files = []
try:
    while True:
        files.append(open('/dev/null'))
except OSError as error:
    print('OSError errno', error.errno, 'after', len(files), 'files')
"""
print(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30).stdout.strip())
```

```text {filename="Output"}
OSError errno 24 after 17 files
```

| Symptom | Likely cause | First action |
|---|---|---|
| `Errno 24: Too many open files` | Leak: files or sockets not closed | `ls /proc/<pid>/fd \| wc -l` over time, then `lsof -p <pid>` |
| A server fails under many connections | The limit is too low for the load | Raise `ulimit -n` (or `LimitNOFILE=` in systemd), and fix leaks |
| Output goes to the wrong place | Wrong redirection order | Remember: `cmd > file 2>&1` (not `2>&1 > file`) |

{{< part "impact" "What you can do now" >}}

- Explain what a file descriptor is, and what descriptors 0, 1 and 2 are.
- Use `dup` and `dup2` to understand shell redirection.
- Find and fix descriptor leaks, and recognize "Too many open files".

{{< callout type="exercise" title="Exercise: Count your open descriptors" >}}
Write `open_fd_count()` that returns the number of open descriptors of the current process (use `/proc/self/fd`, and do not count the descriptor used for the listing itself). Then write `leak_one()` that opens a file and **forgets** to close it, and `no_leak()` that uses `with`. Show that the first increases the count, and the second does not.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os

def open_fd_count() -> int:
    with os.scandir("/proc/self/fd") as entries:       # the scan uses one descriptor itself
        return len(list(entries)) - 1

kept = []

def leak_one() -> None:
    kept.append(open("/dev/null"))                      # never closed

def no_leak() -> None:
    with open("/dev/null") as handle:
        handle.read(1)

start = open_fd_count()
no_leak()
assert open_fd_count() == start
leak_one()
assert open_fd_count() == start + 1
kept.pop().close()
assert open_fd_count() == start
```

</details>

{{< quiz id="fd1" q="Which descriptor number is standard error?" options="2|0|1" answer="1" explain="Descriptor 0 is stdin, 1 is stdout and 2 is stderr." >}}

**Further reading**

- [Linux man-pages: open and file descriptors](https://man7.org/linux/man-pages/man2/open.2.html)
- [Linux man-pages: dup](https://man7.org/linux/man-pages/man2/dup.2.html)
- [Python Library: os, file descriptor operations](https://docs.python.org/3/library/os.html#file-descriptor-operations)
