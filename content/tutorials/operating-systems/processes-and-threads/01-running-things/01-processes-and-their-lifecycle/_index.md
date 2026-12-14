---
title: "Processes and Their Lifecycle"
linkTitle: "Processes and Their Lifecycle"
description: "Learn what a process is, how fork and exec create new processes, how exit codes and zombies work, and how to control processes with signals."
weight: 1
---

{{< part "concept" "Why processes" >}}

A **program** is a file with instructions. A **process** is that program **running**: it has its own **memory**, **open files**, a **process ID** (PID), a **parent** process (PPID), and a **state**.

New processes are created in two steps on Unix systems:
1. **`fork`** creates a copy of the current process. The copy is the **child**.
2. **`exec`** replaces the program inside a process with another program.

A shell does exactly this to run `ls`: it forks, and the child execs `ls`. The parent then **waits** for the child and reads its **exit code** (`0` means success).

Common states: **R** running, **S** sleeping (waiting), **D** waiting for disk, **T** stopped, **Z** zombie (finished, but the parent has not read the result).

A process moves between states while the OS schedules it.

```mermaid
stateDiagram-v2
  [*] --> New
  New --> Ready
  Ready --> Running: scheduled
  Running --> Ready: time slice ends
  Running --> Waiting: waits for I/O
  Waiting --> Ready: I/O done
  Running --> Terminated: exit
```

{{< part "code" "fork, exit codes and zombies" >}}

These examples use `os.fork`, which exists on Linux and macOS.

```python {output=auto}
import os
import time

pid = os.fork()
if pid == 0:                          # this branch runs in the child
    os._exit(7)                       # exit at once, with code 7

time.sleep(0.2)                       # the child is finished, we have not waited yet
stat = open(f"/proc/{pid}/stat", encoding="utf-8").read()
print("child state before wait:", stat.rsplit(")", 1)[1].split()[0])     # Z = zombie

_, status = os.waitpid(pid, 0)        # read the result: this removes the zombie
print("exit code:", os.waitstatus_to_exitcode(status))
print("process entry gone:", not os.path.exists(f"/proc/{pid}"))
```

```text {filename="Output"}
child state before wait: Z
exit code: 7
process entry gone: True
```

`exec` turns the child into a different program:

```python {output=auto}
import os
import sys

sys.stdout.flush()
pid = os.fork()
if pid == 0:
    os.execvp("echo", ["echo", "hello from a new program"])
    os._exit(127)                     # only reached if exec failed
_, status = os.waitpid(pid, 0)
print("echo exit code:", os.waitstatus_to_exitcode(status))
```

```text {filename="Output"}
hello from a new program
echo exit code: 0
```

{{< part "ops" "Zombies, signals and stopping processes" >}}

- **Zombies:** if a parent never calls `wait`, finished children stay in the process table as `Z`. They use no CPU or memory, but they use a **PID**. Many zombies mean a bug in the parent.
- **Signals** control processes. `SIGTERM` (15) asks a process to stop, and it can clean up. `SIGKILL` (9) stops it at once and **cannot be caught**. Use `SIGTERM` first.
- **Exit codes:** `0` is success. `127` usually means "command not found". A negative code in Python means "killed by that signal".

```python {output=auto}
import subprocess

child = subprocess.Popen(["sleep", "30"])
child.terminate()                     # sends SIGTERM
print("return code after SIGTERM:", child.wait(timeout=10))
print("exit code of `false`:", subprocess.run(["false"]).returncode)
print("exit code of a missing program:", end=" ")
try:
    subprocess.run(["definitely-not-a-program"])
except FileNotFoundError:
    print("FileNotFoundError")
```

```text {filename="Output"}
return code after SIGTERM: -15
exit code of `false`: 1
exit code of a missing program: FileNotFoundError
```

| Symptom | Likely cause | First action |
|---|---|---|
| `ps` shows many `Z` / `<defunct>` processes | The parent never waits for its children | Fix the parent, or restart it |
| A process ignores `kill` | It handles or ignores `SIGTERM` | Wait for clean-up, then use `kill -9` as the last step |
| Child processes remain after the parent stops | The parent did not stop its children | Stop the whole process group, or use a supervisor |

{{< part "impact" "What you can do now" >}}

- Explain what a process is, and the roles of `fork`, `exec` and `wait`.
- Read exit codes and spot zombies.
- Stop a process in the right order: `SIGTERM`, then `SIGKILL`.

{{< callout type="exercise" title="Exercise: Run a command with fork, exec and wait" >}}
Write `run_command(argv)` that creates a child with `os.fork()`, replaces it with the program in `argv` using `os.execvp`, waits for it, and returns its **exit code**. If the program does not exist, return `127`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os

def run_command(argv: list[str]) -> int:
    pid = os.fork()
    if pid == 0:
        try:
            os.execvp(argv[0], argv)
        except OSError:
            os._exit(127)                    # command not found
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status)

assert run_command(["true"]) == 0
assert run_command(["false"]) == 1
assert run_command(["sh", "-c", "exit 3"]) == 3
assert run_command(["definitely-not-a-program"]) == 127
```

</details>

{{< quiz id="proc1" q="What does a zombie process mean?" options="It finished, but its parent has not read the exit code|It is using too much CPU|It is stopped by a signal" answer="1" explain="The kernel keeps the exit status until the parent calls wait." >}}

**Further reading**

- [Linux man-pages: fork](https://man7.org/linux/man-pages/man2/fork.2.html)
- [Linux man-pages: execve](https://man7.org/linux/man-pages/man2/execve.2.html)
- [Linux man-pages: waitpid](https://man7.org/linux/man-pages/man2/wait.2.html)
