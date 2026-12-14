---
title: "Threads and Context Switching"
linkTitle: "Threads and Context Switching"
description: "Learn how threads share memory inside a process, what a context switch costs, how concurrency differs from parallelism, and what the Python GIL changes."
weight: 2
---

{{< part "concept" "Why threads" >}}

A process has its own memory. A **thread** is a **path of execution inside a process**. All threads of a process **share the same memory and open files**, but each thread has its own **stack** and **CPU registers**.

Threads are lighter than processes: starting one is cheaper, and sharing data needs no copying. The price is that shared data needs **care** (next lessons).

The CPU runs one thread per **core** at a time. When there are more threads than cores, the kernel stops one thread, saves its state, and starts another. This is a **context switch**. It costs time, because the CPU caches become less useful.

Two words that are often confused:
- **Concurrency:** several tasks are **in progress** at the same time (they may take turns on one core).
- **Parallelism:** several tasks run **at the same instant** on different cores.

Threads share the memory of a process; a context switch saves and restores CPU state.

```mermaid
flowchart TB
  subgraph Proc["Process: shared memory and open files"]
    T1["thread 1: own stack and registers"]
    T2["thread 2: own stack and registers"]
  end
```

{{< part "code" "Threads share memory, and waiting lets others run" >}}

```python {output=auto}
import os
import resource
import threading
import time

seen: list[tuple[int, int]] = []
all_started = threading.Barrier(4)

def work() -> None:
    seen.append((os.getpid(), threading.get_ident()))      # all threads write to the same list
    all_started.wait()                                      # keep every thread alive until all have started

threads = [threading.Thread(target=work) for _ in range(4)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()

print("same process:", len({pid for pid, _ in seen}) == 1)
print("different threads:", len({tid for _, tid in seen}) == 4)

def wait() -> None:
    time.sleep(0.3)                                          # pretend to wait for a network reply

start = time.perf_counter()
waiters = [threading.Thread(target=wait) for _ in range(4)]
for waiter in waiters:
    waiter.start()
for waiter in waiters:
    waiter.join()
elapsed = time.perf_counter() - start
print("four 0.3 s waits took less than 0.6 s:", elapsed < 0.6)

before = resource.getrusage(resource.RUSAGE_SELF).ru_nvcsw
time.sleep(0.05)
after = resource.getrusage(resource.RUSAGE_SELF).ru_nvcsw
print("voluntary context switches happened:", after > before)
```

```text {filename="Output"}
same process: True
different threads: True
four 0.3 s waits took less than 0.6 s: True
voluntary context switches happened: True
```

- All four threads wrote to one list, and they all have the same PID. The barrier keeps them alive together, because the system may reuse the ID of a thread that has already finished.
- Four waits of 0.3 s ran **together**, so the total is about 0.3 s, not 1.2 s.
- A thread that waits **gives up the CPU voluntarily**. This is counted as a *voluntary context switch*.

{{< part "ops" "The GIL, and how many threads are too many" >}}

CPython has a **global interpreter lock (GIL)**: only one thread runs Python bytecode at a time. So:
- **Threads help with waiting** (network, disk, database): while one thread waits, another runs.
- **Threads do not speed up CPU-heavy Python code.** Use **processes** (`multiprocessing`, `ProcessPoolExecutor`) to use several cores.

Each thread also needs memory for its stack (often 8 MB of address space on Linux). Thousands of threads become expensive. Servers that need many connections use `asyncio` or a small pool of threads.

```python {output=auto}
import os
import threading
from multiprocessing import Pool

def current_pid(_: int) -> int:
    return os.getpid()

def main() -> None:
    print("threads in this process:", threading.active_count())
    with Pool(2) as pool:
        pids = set(pool.map(current_pid, range(20)))
    print("worker processes differ from the parent:", os.getpid() not in pids)
    print("a pool of 2 used at most 2 processes:", 1 <= len(pids) <= 2)

if __name__ == "__main__":
    main()
```

```text {filename="Output"}
threads in this process: 1
worker processes differ from the parent: True
a pool of 2 used at most 2 processes: True
```

| Symptom | Likely cause | First action |
|---|---|---|
| CPU-heavy code does not get faster with threads | The GIL | Use `multiprocessing`, or a native extension |
| Memory grows with the number of connections | One thread per connection | Use a thread pool with a limit, or `asyncio` |
| Strange, random wrong results | Threads change shared data without a lock | Read the next lesson on synchronization |

{{< part "impact" "What you can do now" >}}

- Explain the difference between a process and a thread, and what a context switch costs.
- Explain concurrency and parallelism, and what the GIL changes.
- Use threads for waiting tasks, and processes for CPU-heavy tasks.

{{< callout type="exercise" title="Exercise: Measure the gain from threads" >}}
Write `run_concurrently(delays)` that runs one `time.sleep(delay)` per item in a thread pool (`ThreadPoolExecutor`) and returns the **elapsed time**. For four tasks of 0.2 seconds, show that the result is smaller than half of the **sum** of the delays.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import time
from concurrent.futures import ThreadPoolExecutor

def run_concurrently(delays: list[float]) -> float:
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(delays)) as pool:
        list(pool.map(time.sleep, delays))
    return time.perf_counter() - start

delays = [0.2, 0.2, 0.2, 0.2]
elapsed = run_concurrently(delays)
assert elapsed < sum(delays) / 2          # 0.8 s of waiting finished in about 0.2 s
assert elapsed >= max(delays)             # but never faster than the longest wait
```

</details>

{{< quiz id="thr1" q="What do the threads of one process share?" options="Memory and open files|Their stacks|Their CPU registers" answer="1" explain="Threads share the process memory and file descriptors, but each has its own stack and registers." >}}

**Further reading**

- [Linux man-pages: pthreads](https://man7.org/linux/man-pages/man7/pthreads.7.html)
- [Python Library: threading](https://docs.python.org/3/library/threading.html)
- [Python Glossary: global interpreter lock](https://docs.python.org/3/glossary.html#term-global-interpreter-lock)
