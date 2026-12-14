---
title: "Kernel and User Space"
linkTitle: "Kernel and User Space"
description: "Learn what the kernel does, why programs run with fewer rights than the kernel, and how this protects the system when a program crashes."
weight: 1
---

{{< part "concept" "Why there are two worlds" >}}

A computer has hardware: CPU, memory, disks, network cards. Many programs want to use it at the same time. Something must **share** the hardware fairly and **protect** programs from each other. That something is the **operating system**, and its core is the **kernel**.

The CPU supports at least two **privilege modes**:
- **Kernel mode:** full access to all memory and all hardware. Only the kernel runs here.
- **User mode:** limited access. Your programs run here. They cannot touch hardware or other programs' memory directly.

The part of memory and the programs that run in user mode is called **user space**. When a program needs something from the hardware (read a file, send data), it **asks the kernel** (see the next lesson).

This split is why one program crashing does not stop the computer. Linux uses a **monolithic** kernel (most services run inside the kernel). Some systems use a **microkernel** (only the smallest parts run in kernel mode).

Programs cannot touch hardware directly; they ask the kernel.

```mermaid
flowchart TB
  A["Applications: user space"] -->|"system calls"| K["Kernel: kernel space"]
  K --> H["Hardware: CPU, memory, disk, network"]
```

{{< part "code" "Look at the kernel from user space" >}}

These examples run on Linux, as a normal user.

```python {output=auto}
import os

info = os.uname()
print(info.sysname)                                  # the kernel name
print(open("/proc/version", encoding="utf-8").read().startswith("Linux version"))

status = {}
for line in open("/proc/self/status", encoding="utf-8"):
    key, _, value = line.partition(":")
    status[key] = value.strip()
print(status["Name"], "runs as user id", status["Uid"].split()[0] == str(os.getuid()))
```

```text {filename="Output"}
Linux
True
python3 runs as user id True
```

- `os.uname()` asks the kernel for its name and version.
- `/proc` is not a real disk. The kernel **creates the files when you read them**, to show you its own information.

Direct hardware access is refused:

```python {output=auto}
import os

try:
    open("/dev/mem", "rb").read(1)       # raw physical memory
except OSError as error:
    print(type(error).__name__, "- a normal user cannot read /dev/mem:", os.getuid() != 0)
```

```text {filename="Output"}
PermissionError - a normal user cannot read /dev/mem: True
```

{{< part "ops" "What protection looks like when something breaks" >}}

A user-space crash stays inside one process. Here a child program reads memory address 0, which is not allowed. The kernel stops **only that process**, and the parent keeps running.

```python {output=auto}
import subprocess
import sys

crash = subprocess.run([sys.executable, "-c", "import ctypes; ctypes.string_at(0)"],
                       capture_output=True, timeout=20)
print("child return code:", crash.returncode, "(negative = killed by signal 11, SIGSEGV)")
print("the parent is still running")
```

```text {filename="Output"}
child return code: -11 (negative = killed by signal 11, SIGSEGV)
the parent is still running
```

A fault **inside the kernel** is different: it cannot be isolated, and the system stops with a **kernel panic**. This is why kernel code and drivers are written and tested with great care.

| Symptom | Likely cause | First action |
|---|---|---|
| `Segmentation fault` | A program touched memory it does not own | Find the bug in that program (often a native extension) |
| `PermissionError` on `/dev/...` or `/proc/...` | Needs kernel-level rights | Check if you really need it; use the proper API or `sudo` |
| Container shows the host's kernel version | Containers share the host kernel | Remember that kernel limits apply to all containers on the host |

{{< part "impact" "What you can do now" >}}

- Explain the difference between kernel mode and user mode, and why it exists.
- Read kernel information through `/proc`.
- Explain why a crashing program does not crash the whole machine, and why containers share one kernel.

{{< callout type="exercise" title="Exercise: Detect a crashed program" >}}
Write `crash_signal(code)`. It runs the Python source `code` in a **child process** and returns the **signal number** that killed it, or `0` if the child ended normally. Use it to show that a segmentation fault is signal 11 and that your own process survives.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import subprocess
import sys

def crash_signal(code: str) -> int:
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=20)
    return -result.returncode if result.returncode < 0 else 0

assert crash_signal("print('fine')") == 0
assert crash_signal("import ctypes; ctypes.string_at(0)") == 11
assert crash_signal("import os, signal; os.kill(os.getpid(), signal.SIGTERM)") == 15
```

</details>

{{< quiz id="ker1" q="Why does a crash in a user program not stop the whole computer?" options="The kernel isolates it in user mode|Programs run on a second CPU|The disk catches the error" answer="1" explain="User programs run with limited rights, so the kernel can stop one process without affecting the rest." >}}

**Further reading**

- [Linux man-pages: intro, introduction to user commands and the kernel](https://man7.org/linux/man-pages/man7/man-pages.7.html)
- [Linux man-pages: proc, the process information pseudo-filesystem](https://man7.org/linux/man-pages/man5/proc.5.html)
- [Linux Kernel documentation](https://docs.kernel.org/)
