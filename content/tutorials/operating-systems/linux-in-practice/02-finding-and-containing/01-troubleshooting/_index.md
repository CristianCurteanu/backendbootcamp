---
title: "Troubleshooting a Running System"
linkTitle: "Troubleshooting a Running System"
description: "Learn a calm method for finding out what a stuck or slow program is doing, using ps, /proc, strace, lsof and ss to see processes, files, syscalls and sockets."
weight: 1
---

{{< part "concept" "Why a method matters" >}}

When a service hangs or is slow, guessing wastes time. Use a simple loop: **observe** what the process is doing, **form one hypothesis**, **test it**, and repeat. Linux lets you look inside a running process **without changing it**:

| Question | Tool |
|---|---|
| Is it running? What state? | `ps`, `top`, `/proc/<pid>/status` |
| Which files does it have open? | `lsof -p <pid>`, `/proc/<pid>/fd` |
| Which system call is it stuck in? | `strace -p <pid>` |
| Which ports are listening? Who is connected? | `ss -ltnp`, `lsof -i` |
| What did the kernel say? | `dmesg`, `journalctl -k` |

Most "mysterious" hangs are one of: waiting on a **file or socket**, waiting on a **lock**, out of **memory**, out of **descriptors or disk**, or a full **queue**.

Work from the symptom down to the cause, one layer at a time.

```mermaid
flowchart TD
  A["Is the process running?"] -->|"no"| B["Check service status and logs"]
  A -->|"yes"| C["Is it listening on the port?"]
  C -->|"no"| D["Check configuration and bind address"]
  C -->|"yes"| E["Is the firewall or network blocking it?"]
```

{{< part "code" "See a process from the outside" >}}

```python {output=auto}
import os
import subprocess
import time

child = subprocess.Popen(["sleep", "30"])
time.sleep(0.2)
status = dict(line.split(":\t", 1) for line in open(f"/proc/{child.pid}/status", encoding="utf-8") if ":\t" in line)
print("name:", status["Name"].strip(), "| state:", status["State"].split()[0], "(S = sleeping)")
print("command line:", open(f"/proc/{child.pid}/cmdline", "rb").read().replace(b"\0", b" ").decode().strip())
print("open descriptors:", sorted(os.listdir(f"/proc/{child.pid}/fd")))
child.terminate()
child.wait()
```

```text {filename="Output"}
name: sleep | state: S (S = sleeping)
command line: sleep 30
open descriptors: ['0', '1', '2']
```

`strace` shows which files a program touches:

```bash {output=auto}
printf 'hello\n' > data.txt
strace -e trace=openat -o trace.txt cat data.txt > /dev/null
grep 'data.txt' trace.txt
```

```text {filename="Output"}
openat(AT_FDCWD, "data.txt", O_RDONLY)  = 3
```

`ss` and `lsof` show who listens on a port. This program opens a listener on a free port, and then looks at itself from the outside:

```python {output=auto}
import socket
import subprocess

server = socket.socket()
server.bind(("127.0.0.1", 0))
server.listen()
port = server.getsockname()[1]

ss = subprocess.run(["ss", "-ltnH", "sport", "=", f":{port}"], capture_output=True, text=True)
print("ss sees a LISTEN socket:", "LISTEN" in ss.stdout)
lsof = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True, text=True)
print("lsof names the owner:", "python3" in lsof.stdout)
server.close()
```

```text {filename="Output"}
ss sees a LISTEN socket: True
lsof names the owner: True
```

{{< part "ops" "Use the tools carefully" >}}

- **`strace` slows the process a lot.** On a busy production service it can make things worse. Attach for a short time, and filter (`-e trace=network`, `-e trace=file`).
- **Permissions:** you can trace your own processes. For others you need `root` or `ptrace` rights (`/proc/sys/kernel/yama/ptrace_scope`).
- **Read the last call:** if `strace -p` shows `read(7, ...)` blocked, descriptor 7 is the thing it waits for. Then `lsof -p <pid>` or `ls -l /proc/<pid>/fd/7` shows what descriptor 7 is.

```bash {norun=true}
strace -f -p 1234 -e trace=network -tt         # what is it doing on the network?
ls -l /proc/1234/fd | head                      # which files and sockets does it hold?
ss -ltnp                                        # who listens on which port (needs root to see other users' processes)
lsof +L1                                        # deleted files that still use disk space
dmesg -T | tail                                 # kernel messages: OOM kills, disk errors
```

| Symptom | Likely cause | First action |
|---|---|---|
| Process hangs, CPU is idle | Blocked in a read, or waiting for a lock | `strace -p`: which call? Then `lsof -p` for the descriptor |
| `Address already in use` | Another process holds the port | `ss -ltnp \| grep :PORT` |
| Disk full after deleting files | A process holds the deleted file open | `lsof +L1`, restart that process |
| Process disappears with no log | OOM kill, or a signal | `dmesg -T`, check the exit status |

{{< part "impact" "What you can do now" >}}

- Apply the observe, hypothesize, test loop to a problem.
- Use `/proc`, `strace`, `lsof` and `ss` to see state, files, syscalls and sockets.
- Use `strace` safely, and match each symptom to a first action.

{{< callout type="exercise" title="Exercise: List the listening ports from /proc" >}}
`ss` reads kernel tables. You can read them yourself. Write `listening_ports()` that parses `/proc/net/tcp` and `/proc/net/tcp6` and returns the set of local **port numbers** whose state is `0A` (LISTEN). The port is the hexadecimal number after the colon in the second column. Show that a socket you open is found.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import socket
from pathlib import Path

def listening_ports() -> set[int]:
    ports: set[int] = set()
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        path = Path(table)
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines()[1:]:
            fields = line.split()
            local_address, state = fields[1], fields[3]
            if state == "0A":                                  # LISTEN
                ports.add(int(local_address.rsplit(":", 1)[1], 16))
    return ports

server = socket.socket()
server.bind(("127.0.0.1", 0))
server.listen()
port = server.getsockname()[1]
assert port in listening_ports()
server.close()
assert port not in listening_ports()
```

</details>

{{< quiz id="trb1" q="What is the first thing strace -p shows for a hung process?" options="The system call it is blocked in|The source code|The memory size" answer="1" explain="The last system call tells you what the process is waiting for." >}}

**Further reading**

- [Linux man-pages: strace](https://man7.org/linux/man-pages/man1/strace.1.html)
- [Linux man-pages: ss](https://man7.org/linux/man-pages/man8/ss.8.html)
- [Linux man-pages: lsof](https://man7.org/linux/man-pages/man8/lsof.8.html)
