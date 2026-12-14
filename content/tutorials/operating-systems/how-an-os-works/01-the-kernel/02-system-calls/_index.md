---
title: "System Calls"
linkTitle: "System Calls"
description: "Learn how programs ask the kernel for services with system calls, how to see them with strace, and why too many calls make programs slow."
weight: 2
---

{{< part "concept" "Why system calls exist" >}}

A program in user mode cannot read a file by itself. It must **ask the kernel**. The controlled way to ask is a **system call** (*syscall*). Examples: `open`, `read`, `write`, `fork`, `execve`, `mmap`, `socket`, `exit`.

A syscall switches the CPU from user mode to kernel mode, runs kernel code, and switches back. This switch has a **cost**, so many tiny syscalls are slower than a few big ones.

Languages hide syscalls behind friendly functions: Python's `open()` and `print()` use the C library, which calls `openat` and `write`. The `os` module is a thin layer close to the syscalls.

A library call may wrap a system call that switches into the kernel and back.

```mermaid
sequenceDiagram
  participant App as Program
  participant Lib as C library
  participant K as Kernel
  App->>Lib: open
  Lib->>K: syscall openat
  K-->>Lib: file descriptor
  Lib-->>App: file object
```

{{< part "code" "Call the kernel directly, and watch the calls" >}}

```python {output=auto}
import os
import tempfile
from pathlib import Path

os.write(1, b"written with the write syscall\n")        # fd 1 is standard output

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "note.txt")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT, 0o600)  # open: returns a number
    print("file descriptor is a small integer:", isinstance(fd, int) and fd >= 3)
    os.write(fd, b"hello kernel")
    os.close(fd)
    fd = os.open(path, os.O_RDONLY)
    print(os.read(fd, 100))
    os.close(fd)
    try:
        os.open(path.with_name("missing"), os.O_RDONLY)
    except OSError as error:
        print("errno:", error.errno, "->", type(error).__name__)
```

```text {filename="Output"}
written with the write syscall
file descriptor is a small integer: True
b'hello kernel'
errno: 2 -> FileNotFoundError
```

- A syscall returns a number (a **file descriptor**, or a count) or an **error code** (`errno`). Python turns errors into exceptions.

`strace` shows the syscalls a program makes (Linux). Here is `echo hi`:

```bash {output=auto}
strace -e trace=write -o trace.txt echo hi > /dev/null
cat trace.txt
```

```text {filename="Output"}
write(1, "hi\n", 3)                     = 3
+++ exited with 0 +++
```

{{< part "ops" "Syscalls cost time" >}}

Each `write` is a trip into the kernel. Writing 1,000 lines with one call each is much slower than collecting them and writing once. Python's `print` is **buffered** when output goes to a file or pipe, so it makes far fewer calls than you would expect. Count them with `strace`:

```bash {output=auto}
strace -e trace=write -o buffered.txt python3 -c "
for i in range(1000): print('line', i)
" > /dev/null
strace -e trace=write -o flushed.txt python3 -c "
for i in range(1000): print('line', i, flush=True)
" > /dev/null
echo "buffered: $(grep -c '^write(1,' buffered.txt) writes"
echo "flush every line: $(grep -c '^write(1,' flushed.txt) writes"
```

```text {filename="Output"}
buffered: 2 writes
flush every line: 1000 writes
```

| Symptom | Likely cause | First action |
|---|---|---|
| A program is slow but uses little CPU | Very many small syscalls | Run `strace -c command` and look at the counts |
| `OSError: [Errno 24] Too many open files` | File descriptors are not closed | Use `with`, and check `ulimit -n` |
| Works as root, fails as a user with `EACCES` | The kernel refuses the call | Check ownership and mode of the file |

`strace` is a developer tool. It slows the program a lot. Do not leave it attached to a busy production process.

{{< part "impact" "What you can do now" >}}

- Explain what a system call is, and why it is the only way into the kernel.
- Use `os.open`, `os.read`, `os.write` and `os.close` and read the error codes.
- Count syscalls with `strace`, and reduce them with buffering.

{{< callout type="exercise" title="Exercise: Copy a file with raw system calls" >}}
Write `copy_fd(src, dst)` using only `os.open`, `os.read`, `os.write` and `os.close`, reading in chunks of 4096 bytes. Missing source files must raise `FileNotFoundError`. Always close both descriptors, also when an error happens.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
import tempfile
from pathlib import Path

def copy_fd(src: str, dst: str) -> int:
    source = os.open(src, os.O_RDONLY)              # raises FileNotFoundError
    try:
        target = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            total = 0
            while chunk := os.read(source, 4096):
                os.write(target, chunk)             # simple: assumes a full write
                total += len(chunk)
            return total
        finally:
            os.close(target)
    finally:
        os.close(source)

with tempfile.TemporaryDirectory() as folder:
    a, b = Path(folder, "a.bin"), Path(folder, "b.bin")
    a.write_bytes(bytes(range(256)) * 40)           # 10,240 bytes
    assert copy_fd(str(a), str(b)) == 10_240
    assert b.read_bytes() == a.read_bytes()
    try:
        copy_fd(str(Path(folder, "missing")), str(b))
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("expected FileNotFoundError")
```

</details>

{{< quiz id="sys1" q="What happens when a program makes a system call?" options="The CPU switches to kernel mode and runs kernel code|The program is copied|The disk is formatted" answer="1" explain="A syscall is a controlled switch into the kernel, which does the work and returns the result." >}}

**Further reading**

- [Linux man-pages: syscalls, Linux system calls](https://man7.org/linux/man-pages/man2/syscalls.2.html)
- [Linux man-pages: strace](https://man7.org/linux/man-pages/man1/strace.1.html)
- [Python Library: os, file descriptor operations](https://docs.python.org/3/library/os.html#file-descriptor-operations)
