---
title: "CPU Scheduling"
linkTitle: "CPU Scheduling"
description: "Learn how the kernel chooses which thread runs next, how time slices, priorities and nice values work, and how to compare scheduling policies by waiting time."
weight: 3
---

{{< part "concept" "Why a scheduler is needed" >}}

A computer has a few CPU cores but many runnable threads. The **scheduler** is the part of the kernel that decides **which thread runs on which core, and for how long**.

A good scheduler balances three goals:
- **Fairness:** every thread gets a share of the CPU.
- **Responsiveness:** interactive work (a web request) starts quickly.
- **Throughput:** the CPU is not idle, and switching is not too frequent.

Key ideas:
- A **time slice** is how long a thread may run before it is **preempted** (stopped) so another can run.
- A **priority** or **nice value** (-20 to 19 on Linux; higher means "nicer", so less CPU) says which threads matter more.
- Linux's normal scheduler was **CFS** (Completely Fair Scheduler). Since kernel 6.6 it is **EEVDF**, which also tries to give low latency to tasks that sleep a lot.

The scheduler picks the next ready task from the run queue.

```mermaid
flowchart LR
  Q["Run queue: A, B, C"] --> S["Scheduler"] --> CPU["CPU runs A for one time slice"]
  CPU -->|"A goes to the back"| Q
```

{{< part "code" "Compare two policies by waiting time" >}}

This small simulation shows why the **order** matters. Four jobs arrive together. Each needs a number of time units (a *burst*).

```python {output=auto}
def average_wait_in_order(bursts: list[int]) -> float:
    """Jobs run to completion in the given order."""
    waited, clock = 0, 0
    for burst in bursts:
        waited += clock          # this job waited for all earlier jobs
        clock += burst
    return waited / len(bursts)

bursts = [6, 8, 7, 3]
print("first come, first served:", average_wait_in_order(bursts))
print("shortest job first:      ", average_wait_in_order(sorted(bursts)))

def round_robin_finish_times(bursts: list[int], quantum: int) -> list[int]:
    remaining = list(bursts)
    finish = [0] * len(bursts)
    clock = 0
    while any(remaining):
        for i, left in enumerate(remaining):
            if left:
                run = min(quantum, left)
                clock += run
                remaining[i] -= run
                if remaining[i] == 0:
                    finish[i] = clock
    return finish

print("round robin, quantum 2:", round_robin_finish_times([6, 8, 7, 3], 2))
```

```text {filename="Output"}
first come, first served: 10.25
shortest job first:       7.0
round robin, quantum 2: [17, 23, 24, 15]
```

- Running the **shortest job first** cuts the average waiting time, but long jobs may **starve** if short jobs keep arriving.
- **Round robin** gives each job a small time slice in turn. Short jobs finish early, and nobody starves, at the cost of more switching.

Real controls on Linux:

```python {output=auto}
import os

print("nice value now:", os.nice(0))
print("after os.nice(5):", os.nice(5))           # lower priority, allowed for any user
print("cpus I may use is at least 1:", len(os.sched_getaffinity(0)) >= 1)
```

```text {filename="Output"}
nice value now: 0
after os.nice(5): 5
cpus I may use is at least 1: True
```

{{< part "ops" "Scheduling in production" >}}

- **Starvation and priority:** a low-priority job may wait a long time when the machine is busy. Raise `nice` (lower priority) for background work such as backups.
- **Latency vs throughput:** many switches give a quick response but waste time. Long slices are efficient but feel slow.
- **CPU limits in containers:** if a container has a CPU limit, the kernel **throttles** it when it uses its share. The service becomes slow even though the host looks idle. Check the container's throttling metrics.
- **Real-time policies** (`SCHED_FIFO`) can freeze a machine if a task never yields. Use them only with great care.

```bash {output=auto}
ps -o pid,ni,comm -p $$ | tail -n 1 | awk '{print "nice of this shell:", $2}'
nice -n 10 sh -c 'ps -o ni= -p $$ | awk "{print \"nice inside nice -n 10:\", \$1}"'
```

```text {filename="Output"}
nice of this shell: 0
nice inside nice -n 10: 10
```

| Symptom | Likely cause | First action |
|---|---|---|
| Service is slow, host CPU looks idle | Container CPU throttling | Raise the limit, or reduce work per request |
| Background job slows the main service | Same priority | Run it with `nice -n 10` or `ionice` |
| High load average, low CPU use | Many tasks waiting for disk or locks | Check the `D` state and I/O wait with `top` |

{{< part "impact" "What you can do now" >}}

- Explain what the scheduler decides, and name its three goals.
- Compare scheduling orders by average waiting time.
- Lower the priority of background work, and spot CPU throttling.

{{< callout type="exercise" title="Exercise: Compute the average waiting time of two policies" >}}
Write `average_wait_fcfs(bursts)` (in the given order) and `average_wait_sjf(bursts)` (shortest job first). For `[6, 8, 7, 3]` the first must give `10.25` and the second `7.0`. Show that shortest-job-first is never worse than first-come-first-served.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import itertools
import random

def average_wait_fcfs(bursts: list[int]) -> float:
    waited, clock = 0, 0
    for burst in bursts:
        waited += clock
        clock += burst
    return waited / len(bursts)

def average_wait_sjf(bursts: list[int]) -> float:
    return average_wait_fcfs(sorted(bursts))

assert average_wait_fcfs([6, 8, 7, 3]) == 10.25
assert average_wait_sjf([6, 8, 7, 3]) == 7.0

rng = random.Random(1)
for _ in range(200):
    jobs = [rng.randint(1, 20) for _ in range(rng.randint(1, 7))]
    assert average_wait_sjf(jobs) <= average_wait_fcfs(jobs)
```

</details>

{{< quiz id="sch1" q="What does a higher nice value mean on Linux?" options="The process gets less CPU priority|The process runs faster|The process uses less memory" answer="1" explain="Nice means the process is nicer to others, so it has lower priority." >}}

**Further reading**

- [Linux man-pages: sched](https://man7.org/linux/man-pages/man7/sched.7.html)
- [Linux kernel documentation: EEVDF Scheduler](https://docs.kernel.org/scheduler/sched-eevdf.html)
- [Linux man-pages: nice](https://man7.org/linux/man-pages/man2/nice.2.html)
