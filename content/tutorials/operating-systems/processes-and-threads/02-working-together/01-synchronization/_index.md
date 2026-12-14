---
title: "Synchronization"
linkTitle: "Synchronization"
description: "Learn why threads that share data need locks, see a race condition happen, and use locks, semaphores and lock ordering to avoid wrong results and deadlocks."
weight: 1
---

{{< part "concept" "Why threads need synchronization" >}}

When two threads change the same data at the same time, the result can be wrong. This is a **race condition**: the outcome depends on the **timing** of the threads. The classic case is `counter += 1`: it reads the value, adds one, and writes it back. If two threads read the same old value, one update is **lost**.

The part of code that touches shared data is a **critical section**. **Synchronization** makes sure only the allowed number of threads are in it:
- A **lock (mutex)** lets **one** thread in.
- A **semaphore** lets up to **N** threads in.

Locks have their own danger: a **deadlock** happens when threads wait for each other **forever**, for example A holds lock 1 and waits for lock 2, while B holds lock 2 and waits for lock 1.

Without a lock, two threads can read the same value and lose an update.

```mermaid
sequenceDiagram
  participant T1 as Thread 1
  participant V as counter
  participant T2 as Thread 2
  T1->>V: read 0
  T2->>V: read 0
  T1->>V: write 1
  T2->>V: write 1
  Note over V: one increment is lost
```

{{< part "code" "A lost update, and the fix" >}}

A short `sleep` makes the thread switch certain, so the bug shows every time.

```python {output=auto}
import threading
import time

counter = 0

def unsafe_increment() -> None:
    global counter
    value = counter
    time.sleep(0.001)              # another thread runs here
    counter = value + 1

threads = [threading.Thread(target=unsafe_increment) for _ in range(20)]
for t in threads: t.start()
for t in threads: t.join()
print("without a lock: expected 20, got", counter, "-> updates lost:", counter < 20)

safe_counter = 0
lock = threading.Lock()

def safe_increment() -> None:
    global safe_counter
    with lock:                     # only one thread at a time
        value = safe_counter
        time.sleep(0.001)
        safe_counter = value + 1

threads = [threading.Thread(target=safe_increment) for _ in range(20)]
for t in threads: t.start()
for t in threads: t.join()
print("with a lock: expected 20, got", safe_counter)
```

```text {filename="Output"}
without a lock: expected 20, got 3 -> updates lost: True
with a lock: expected 20, got 20
```

A semaphore limits how many threads work at once, for example calls to a slow service:

```python {output=auto}
import threading
import time

limit = threading.Semaphore(2)
active = 0
peak = 0
guard = threading.Lock()

def call_service() -> None:
    global active, peak
    with limit:
        with guard:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        with guard:
            active -= 1

threads = [threading.Thread(target=call_service) for _ in range(8)]
for t in threads: t.start()
for t in threads: t.join()
print("at most 2 calls at the same time:", peak <= 2, "| peak was", peak)
```

```text {filename="Output"}
at most 2 calls at the same time: True | peak was 2
```

{{< part "ops" "Deadlocks and good habits" >}}

A deadlock needs four things together: a resource held by one thread at a time, threads that **hold and wait**, no forced release, and a **circular wait**. Break one of them. The easiest: **always take locks in the same order**.

This example **forces** the bad order with a barrier, and uses a timeout to detect the deadlock instead of hanging:

```python {output=auto}
import threading

lock_a, lock_b = threading.Lock(), threading.Lock()
barrier = threading.Barrier(2)
results: list[str] = []

def worker(first: threading.Lock, second: threading.Lock, name: str) -> None:
    with first:
        barrier.wait()                              # both threads now hold their first lock
        if second.acquire(timeout=0.5):             # the other thread holds it: times out
            second.release()
            results.append(f"{name}: ok")
        else:
            results.append(f"{name}: deadlock detected (timeout)")

t1 = threading.Thread(target=worker, args=(lock_a, lock_b, "T1"))
t2 = threading.Thread(target=worker, args=(lock_b, lock_a, "T2"))
t1.start(); t2.start(); t1.join(); t2.join()
print(sorted(results))
```

```text {filename="Output"}
['T1: ok', 'T2: deadlock detected (timeout)']
```

`T2` gave up after the timeout. Leaving its `with` block released its first lock, so `T1` could continue. **Without the timeout, both threads would wait forever.**

- Use `with lock:` so the lock is released even when an error happens.
- Keep the critical section **short**. Do not do network calls while holding a lock.
- Prefer **no shared state**: pass data in queues (`queue.Queue`).

| Symptom | Likely cause | First action |
|---|---|---|
| Rare, wrong numbers | Race condition | Protect the shared data with a lock |
| Program hangs, CPU is idle | Deadlock | Dump all stacks (`faulthandler.dump_traceback_later`), check the lock order |
| Everything is slow | One big lock for everything | Use smaller locks, or less sharing |

{{< part "impact" "What you can do now" >}}

- Explain a race condition and show a lost update.
- Protect shared data with `Lock`, and limit concurrency with `Semaphore`.
- Avoid deadlocks with a fixed lock order, and detect them with timeouts.

{{< callout type="exercise" title="Exercise: Transfer money without deadlock" >}}
Write `transfer(a, b, amount)` for accounts with `.id`, `.balance` and `.lock`. It must be safe when two threads transfer in **opposite directions** at the same time: take the two locks in order of `id`. Run 1,000 transfers in each direction in two threads, and check that no thread hangs and the total stays the same.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import threading
from dataclasses import dataclass, field

@dataclass
class Account:
    id: int
    balance: int
    lock: threading.Lock = field(default_factory=threading.Lock)

def transfer(source: Account, target: Account, amount: int) -> None:
    first, second = sorted((source, target), key=lambda account: account.id)
    with first.lock:
        with second.lock:
            source.balance -= amount
            target.balance += amount

a, b = Account(1, 5_000), Account(2, 5_000)

def move(x: Account, y: Account) -> None:
    for _ in range(1_000):
        transfer(x, y, 1)

t1 = threading.Thread(target=move, args=(a, b))
t2 = threading.Thread(target=move, args=(b, a))
t1.start(); t2.start()
t1.join(timeout=10); t2.join(timeout=10)
assert not t1.is_alive() and not t2.is_alive()      # no deadlock
assert a.balance + b.balance == 10_000
assert a.balance == 5_000 and b.balance == 5_000
```

</details>

{{< quiz id="syn1" q="How do you avoid a deadlock between two locks?" options="Always take them in the same order|Use more threads|Sleep longer" answer="1" explain="A fixed global lock order removes the circular wait." >}}

**Further reading**

- [Python Library: threading, lock objects](https://docs.python.org/3/library/threading.html#lock-objects)
- [Python Library: threading, semaphore objects](https://docs.python.org/3/library/threading.html#semaphore-objects)
- [Wikipedia: Deadlock (computer science)](https://en.wikipedia.org/wiki/Deadlock_(computer_science))
