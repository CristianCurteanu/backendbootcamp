---
title: "Swap and the OOM Killer"
linkTitle: "Swap and the OOM Killer"
description: "Learn what happens when RAM runs out: swap, memory limits that fail politely, and the OOM killer, and how to recognize each one."
weight: 2
---

{{< part "concept" "Why running out of memory is not one event" >}}

RAM is limited. When it fills up, the kernel has options, in this order:

1. **Drop cached file pages** (the page cache). They can be read again from disk.
2. **Move rarely used pages to swap** (a space on disk). The program continues, but a later access is a **major page fault** and is slow. If many pages move back and forth, the system is **thrashing**.
3. **Kill a process.** If nothing can be freed, the **OOM killer** picks a process by its **OOM score** (mostly the memory it uses) and sends `SIGKILL`.

Programs may also meet a **limit** before the machine runs out: a per-process limit (`ulimit -v`) or a **container (cgroup) limit**. A limit makes allocations fail with `MemoryError` (process limit), or triggers an OOM kill **inside the container** (cgroup limit).

When memory runs out, the kernel swaps pages out, and as a last resort kills a process.

```mermaid
flowchart TD
  A["Memory request"] --> B{"free RAM?"}
  B -->|"yes"| OK["allocate"]
  B -->|"no"| C{"can reclaim cache or swap?"}
  C -->|"yes"| OK
  C -->|"no"| K["OOM killer ends a process"]
```

{{< part "code" "Read the numbers, and hit a limit politely" >}}

```python {output=auto}
def meminfo() -> dict[str, int]:
    values = {}
    for line in open("/proc/meminfo", encoding="utf-8"):
        key, _, rest = line.partition(":")
        values[key] = int(rest.split()[0])            # all values are in kB
    return values

info = meminfo()
print("keys present:", all(k in info for k in ("MemTotal", "MemAvailable", "SwapTotal")))
available = round(100 * info["MemAvailable"] / info["MemTotal"])
print("available memory is a percentage between 0 and 100:", 0 <= available <= 100)

with open("/proc/self/oom_score_adj", encoding="utf-8") as f:
    print("oom_score_adj of this process:", f.read().strip())
```

```text {filename="Output"}
keys present: True
available memory is a percentage between 0 and 100: True
oom_score_adj of this process: 0
```

- `MemAvailable` is the best "free" number: memory a program can get without swapping.
- `oom_score_adj` runs from -1000 (never kill) to 1000 (kill first). Services that must survive can get a negative value.

A **process limit** fails politely with `MemoryError`. We set it in a child process so that our own process is safe:

```python {output=auto}
import subprocess
import sys

code = """
import resource
resource.setrlimit(resource.RLIMIT_AS, (300 * 1024 * 1024,) * 2)   # 300 MB of address space
try:
    block = bytearray(500 * 1024 * 1024)
    print("allocated")
except MemoryError:
    print("MemoryError: the limit stopped the allocation")
"""
print(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30).stdout.strip())
```

```text {filename="Output"}
MemoryError: the limit stopped the allocation
```

{{< part "ops" "Recognizing an OOM kill" >}}

An OOM kill is **not** a Python exception. The process simply disappears. How to see it:

- **Exit code 137** in a container or shell: 128 + 9, which means it was killed by `SIGKILL`.
- **Kernel log:** `dmesg | grep -i "killed process"` or `journalctl -k` (needs permission; shown, not run).
- **Kubernetes:** the pod status says `OOMKilled`.

```bash {norun=true}
dmesg | grep -i "out of memory"
journalctl -k | grep -i "killed process"
cat /sys/fs/cgroup/memory.max       # the memory limit of this container or service (cgroup v2)
cat /sys/fs/cgroup/memory.events    # the counter "oom_kill" increases after each kill
```

| Symptom | Likely cause | First action |
|---|---|---|
| Process vanishes, exit code 137 | OOM kill (host or container limit) | Read the kernel log, and compare peak memory with the limit |
| Everything is very slow, disk is busy | Thrashing in swap | Reduce memory use, or add memory. Check `vmstat` |
| `MemoryError` in Python | A process limit, or no address space left | Check `ulimit -v`, and whether the allocation is really needed |

Prevent surprises: set **memory limits** that match the peak use, **monitor** `MemAvailable` and the container memory, and use **bounded** caches.

{{< part "impact" "What you can do now" >}}

- Describe the three steps when RAM runs out: drop cache, swap, OOM kill.
- Read `/proc/meminfo` and the OOM settings of a process.
- Recognize an OOM kill from exit code 137 and the kernel log.

{{< callout type="exercise" title="Exercise: Run code under a memory limit" >}}
Write `fits_in_memory(code, limit_mb)`. It runs the Python source `code` in a child process with a `RLIMIT_AS` of `limit_mb`, and returns `True` if the code finishes without `MemoryError`, otherwise `False`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import subprocess
import sys

def fits_in_memory(code: str, limit_mb: int) -> bool:
    wrapper = (
        "import resource\n"
        f"resource.setrlimit(resource.RLIMIT_AS, ({limit_mb} * 1024 * 1024,) * 2)\n"
        "try:\n"
        + "".join("    " + line + "\n" for line in code.splitlines())
        + "except MemoryError:\n"
        "    raise SystemExit(42)\n"
    )
    result = subprocess.run([sys.executable, "-c", wrapper], capture_output=True, timeout=60)
    return result.returncode != 42

assert fits_in_memory("data = bytearray(10 * 1024 * 1024)", 400) is True
assert fits_in_memory("data = bytearray(600 * 1024 * 1024)", 400) is False
```

</details>

{{< quiz id="oom1" q="What exit code shows that a process was killed by SIGKILL?" options="137|1|0" answer="1" explain="137 is 128 plus signal 9. It is typical for an OOM kill." >}}

**Further reading**

- [Linux kernel documentation: Out of memory management](https://docs.kernel.org/admin-guide/mm/concepts.html#oom-killer)
- [Linux man-pages: setrlimit](https://man7.org/linux/man-pages/man2/getrlimit.2.html)
- [Linux kernel documentation: Control Group v2, memory controller](https://docs.kernel.org/admin-guide/cgroup-v2.html#memory)
