---
title: "Logs and Monitoring"
linkTitle: "Logs and Monitoring"
description: "Learn where Linux logs live, how to read and summarize them from the shell, and which numbers (load, memory, disk) show that a server is in trouble."
weight: 3
---

{{< part "concept" "Why you need both logs and metrics" >}}

When something goes wrong you ask two questions:
- **"What happened?"** The answer is in **logs**: one line (an **event**) for each thing that happened. Good for details and causes.
- **"How is it doing over time?"** The answer is in **metrics**: numbers measured at intervals (CPU, memory, requests per second). Good for trends and alerts.

On Linux, system and service logs go to the **journal** (read with `journalctl`) and to files in `/var/log`. Your application should write its logs to **standard output**; systemd or the container runtime collects them.

A useful small set of numbers is the **four golden signals**: **latency**, **traffic**, **errors** and **saturation** (how full the resources are).

Programs write logs, an agent collects them, and alerts fire on thresholds.

```mermaid
flowchart LR
  A["Application logs and metrics"] --> B["journald or log agent"] --> C["Storage and search"] --> D["Dashboard"]
  C --> E["Alert rule"] --> F["On-call person"]
```

{{< part "code" "Summarize a log, and read system numbers" >}}

First, analyze an access log with ordinary tools:

```bash {output=auto}
cat > access.log <<'LOG'
10.0.0.1 GET /home 200
10.0.0.2 GET /api/orders 200
10.0.0.1 GET /api/orders 500
10.0.0.3 POST /api/orders 201
10.0.0.2 GET /missing 404
10.0.0.1 GET /api/orders 500
LOG

echo "requests per status code:"
awk '{print $4}' access.log | sort | uniq -c | sort -rn
echo "5xx errors: $(awk '$4 >= 500' access.log | wc -l) of $(wc -l < access.log)"
echo "busiest path:"
awk '{print $3}' access.log | sort | uniq -c | sort -rn | head -n 1
```

```text {filename="Output"}
requests per status code:
      2 500
      2 200
      1 404
      1 201
5xx errors: 2 of 6
busiest path:
      4 /api/orders
```

Now read two system numbers from the kernel:

```python {output=auto}
import os
from pathlib import Path

load1, load5, load15 = (float(x) for x in Path("/proc/loadavg").read_text(encoding="utf-8").split()[:3])
cpus = os.cpu_count() or 1
print("load per CPU is a number:", isinstance(load1 / cpus, float))

meminfo: dict[str, int] = {}
for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
    key, _, rest = line.partition(":")
    meminfo[key] = int(rest.split()[0])
used = 100 - 100 * meminfo["MemAvailable"] / meminfo["MemTotal"]
print("memory used is between 0 and 100 percent:", 0 <= used <= 100)

disk = os.statvfs("/")
print("root disk used percent is between 0 and 100:", 0 <= 100 - 100 * disk.f_bavail / disk.f_blocks <= 100)
```

```text {filename="Output"}
load per CPU is a number: True
memory used is between 0 and 100 percent: True
root disk used percent is between 0 and 100: True
```

- The **load average** counts tasks that are running **or waiting** (including waiting for disk). Compare it with the **number of CPUs**: load 8 on 4 CPUs means the queue is twice the capacity.
- Use `MemAvailable`, not `MemFree`, to judge memory (the page cache is not waste).

{{< part "ops" "Reading the signs and keeping logs under control" >}}

- **Disks fill up with logs.** Use log rotation (`logrotate`) and journal limits (`journalctl --disk-usage`, `SystemMaxUse=` in `journald.conf`).
- **Alert on symptoms,** such as error rate and latency that users feel, not on every CPU spike.
- **Load vs CPU use:** a high load with low CPU usually means tasks are waiting for **disk or locks**.
- **Log what you will need:** a request ID, the user (not the secret), the error and the traceback. Never log passwords or tokens.

```bash {norun=true}
journalctl -u orders --since "10 min ago" -p warning     # warnings and errors of one service
journalctl -k -n 50                                       # kernel messages
journalctl --disk-usage
df -h                                                     # disk space per file system
free -h                                                   # memory (read the "available" column)
```

| Symptom | Likely cause | First action |
|---|---|---|
| Load is high, CPU is low | Waiting on disk, network or locks | Check disk latency and the `D` process state |
| "No space left on device" | Logs or temp files filled the disk | `du -sh /var/log/*`, rotate or delete, add limits |
| Memory is almost full but the system is fine | The page cache | Look at `available`, not `free` |

{{< part "impact" "What you can do now" >}}

- Explain logs and metrics, and name the four golden signals.
- Summarize an access log from the shell: status codes, error rate, busiest path.
- Read load, memory and disk numbers, and decide when they signal trouble.

{{< callout type="exercise" title="Exercise: Compute the memory used from /proc/meminfo text" >}}
Write `parse_meminfo(text)` that returns a dict of key to integer kB, and `memory_used_percent(info)` that returns the percentage of memory in use, based on `MemTotal` and `MemAvailable`, rounded to one decimal. Test it with a fixed sample.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def parse_meminfo(text: str) -> dict[str, int]:
    info: dict[str, int] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, _, rest = line.partition(":")
        info[key.strip()] = int(rest.split()[0])
    return info

def memory_used_percent(info: dict[str, int]) -> float:
    return round(100 * (info["MemTotal"] - info["MemAvailable"]) / info["MemTotal"], 1)

SAMPLE = """MemTotal:       16000000 kB
MemFree:         2000000 kB
MemAvailable:    4000000 kB
Cached:          3000000 kB
SwapTotal:       2000000 kB
"""
info = parse_meminfo(SAMPLE)
assert info["Cached"] == 3_000_000 and len(info) == 5
assert memory_used_percent(info) == 75.0
assert memory_used_percent({"MemTotal": 8, "MemAvailable": 8}) == 0.0
```

</details>

{{< quiz id="log1" q="Which memory number tells you how much a program can still get?" options="MemAvailable|MemFree|SwapTotal" answer="1" explain="MemAvailable includes memory that the kernel can reclaim from caches." >}}

**Further reading**

- [Linux man-pages: journalctl](https://man7.org/linux/man-pages/man1/journalctl.1.html)
- [Linux man-pages: proc_loadavg and proc_meminfo](https://man7.org/linux/man-pages/man5/proc_loadavg.5.html)
- [Google SRE Book: Monitoring Distributed Systems (the four golden signals)](https://sre.google/sre-book/monitoring-distributed-systems/)
