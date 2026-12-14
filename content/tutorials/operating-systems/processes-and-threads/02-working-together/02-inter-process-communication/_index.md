---
title: "Inter-Process Communication"
linkTitle: "Inter-Process Communication"
description: "Learn how separate processes exchange data with pipes, signals, shared memory and sockets, and which one to choose for each job."
weight: 2
---

{{< part "concept" "Why processes need to communicate" >}}

Processes have **separate memory**, so one process cannot simply read a variable of another. This is good for safety. But real systems need cooperation: a web server and its workers, a shell pipeline, a database and its clients.

The kernel offers several **inter-process communication (IPC)** tools:

| Tool | What it is | Typical use |
|---|---|---|
| **Pipe** | A one-way byte stream between related processes | Shell pipelines, parent and child |
| **Socket** | A two-way connection, also over a network | Clients and servers, databases |
| **Shared memory** | A memory region mapped into several processes | Large data, very fast |
| **Signal** | A small notification with no data | Stop, reload, "wake up" |
| **File** | Data on disk | Simple hand-off, logs |

Processes exchange data through pipes, sockets, shared memory or signals.

```mermaid
flowchart LR
  A["Process A"] <-->|"pipe or socket"| B["Process B"]
  A <-->|"shared memory"| S["shared region"] <--> B
  A -.->|"signal"| B
```

{{< part "code" "A pipe, a signal and shared memory" >}}

```python {output=auto}
import os

read_end, write_end = os.pipe()
pid = os.fork()
if pid == 0:                                   # child: sends a message
    os.close(read_end)
    os.write(write_end, b"hello from the child")
    os._exit(0)
os.close(write_end)
print(os.read(read_end, 100).decode())
os.waitpid(pid, 0)
os.close(read_end)
```

```text {filename="Output"}
hello from the child
```

A signal carries no data, only "something happened":

```python {output=auto}
import os
import signal

received: list[str] = []
signal.signal(signal.SIGUSR1, lambda signum, frame: received.append(signal.Signals(signum).name))
os.kill(os.getpid(), signal.SIGUSR1)           # send a signal to ourselves
print(received)
```

```text {filename="Output"}
['SIGUSR1']
```

Shared memory is one block that two parties see:

```python {output=auto}
from multiprocessing import shared_memory

block = shared_memory.SharedMemory(create=True, size=16)
block.buf[:5] = b"hello"
other_view = shared_memory.SharedMemory(name=block.name)      # another process would do this
print(bytes(other_view.buf[:5]))
other_view.close()
block.close()
block.unlink()                                                  # remove it from the system
```

```text {filename="Output"}
b'hello'
```

{{< part "ops" "Limits and cleanup" >}}

- **Pipes have a size limit.** When the pipe is full, the writer **blocks** until the reader reads. A reader that never reads freezes the writer.
- **Shared memory has no built-in locking.** Two processes that write at the same time need a lock or a protocol (see *Synchronization*).
- **Clean up shared memory.** If you forget `unlink()`, the block stays in `/dev/shm` until reboot.
- **Signals are weak:** no data, and several signals can merge into one. Use them for control, not for messages.

```python {output=auto}
import fcntl
import os

read_end, write_end = os.pipe()
print("pipe capacity in bytes:", fcntl.fcntl(write_end, fcntl.F_GETPIPE_SZ))
os.close(read_end)
os.close(write_end)
```

```text {filename="Output"}
pipe capacity in bytes: 65536
```

| Symptom | Likely cause | First action |
|---|---|---|
| A process hangs on `write` | The pipe is full; nobody reads | Make sure the reader runs and reads |
| `FileExistsError` for shared memory | A block with that name was not removed | Delete it from `/dev/shm`, and call `unlink()` in clean-up code |
| Data is garbled in shared memory | Two writers, no lock | Add a lock or a sequence number |

{{< part "impact" "What you can do now" >}}

- Name the main IPC tools and choose between them.
- Send data between a parent and a child with a pipe.
- Use signals for control, and clean up shared memory.

{{< callout type="exercise" title="Exercise: Ask a child to transform text" >}}
Write `ask_child(text)`. It forks a child process. The parent sends `text` to the child through one pipe. The child converts it to uppercase and sends it back through a second pipe. The parent returns the result. Do not leave open descriptors or zombies.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os

def ask_child(text: str) -> str:
    to_child_r, to_child_w = os.pipe()
    to_parent_r, to_parent_w = os.pipe()
    pid = os.fork()
    if pid == 0:                                     # child
        os.close(to_child_w)
        os.close(to_parent_r)
        data = os.read(to_child_r, 65_536)
        os.write(to_parent_w, data.upper())
        os._exit(0)
    os.close(to_child_r)
    os.close(to_parent_w)
    os.write(to_child_w, text.encode())
    os.close(to_child_w)
    answer = b""
    while chunk := os.read(to_parent_r, 4096):
        answer += chunk
    os.close(to_parent_r)
    os.waitpid(pid, 0)
    return answer.decode()

before = len(os.listdir("/proc/self/fd"))
assert ask_child("hello pipes") == "HELLO PIPES"
assert ask_child("") == ""
assert len(os.listdir("/proc/self/fd")) == before       # nothing leaked
```

</details>

{{< quiz id="ipc1" q="Which IPC tool carries no data?" options="A signal|A pipe|Shared memory" answer="1" explain="A signal only says that an event happened. Use another tool to send data." >}}

**Further reading**

- [Linux man-pages: pipe](https://man7.org/linux/man-pages/man2/pipe.2.html)
- [Python Library: multiprocessing.shared_memory](https://docs.python.org/3/library/multiprocessing.shared_memory.html)
- [Linux man-pages: signal](https://man7.org/linux/man-pages/man7/signal.7.html)
