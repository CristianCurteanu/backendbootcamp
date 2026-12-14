---
title: 'Trace memory allocations'
description: 'Find memory leaks and big allocations with tracemalloc. Start tracing, take snapshots, compare them and see which lines allocate the most.'
linkTitle: 'Trace memory allocations'
weight: 6
---

{{< part "concept" "Why tracemalloc" >}}

When a service uses more and more memory, you need to know **which line of code** allocates it. **tracemalloc** records where Python allocates memory. You take a **snapshot**, run your code, take another, and compare. The difference shows where the growth comes from.

{{< part "code" "Measure and compare" >}}

```python {output=auto}
import tracemalloc

tracemalloc.start()
before = tracemalloc.take_snapshot()

cache: list[str] = []
for i in range(20_000):
    cache.append(f"user-{i}" * 3)

current, peak = tracemalloc.get_traced_memory()
after = tracemalloc.take_snapshot()
tracemalloc.stop()

print("allocated more than 500 KB:", current > 500_000)
print("peak >= current:", peak >= current)

top = after.compare_to(before, "lineno")[0]
print("biggest growth is positive:", top.size_diff > 0)
print("lines tracked:", top.traceback[0].lineno > 0)
```

```text {filename="Output"}
allocated more than 500 KB: True
peak >= current: True
biggest growth is positive: True
lines tracked: True
```

- `tracemalloc.start()` begins recording. Start it **early**, before the allocations you want to see.
- `take_snapshot()` captures the current allocations. `compare_to(old, "lineno")` shows the difference, sorted by size.
- `get_traced_memory()` returns the current and peak sizes in bytes.
- Print a statistic to see its file, line and size: `print(top)`.

{{< part "ops" "Pitfalls and checks" >}}

- Tracing adds **memory and CPU cost** (often 2x or more). Use it while investigating, not always in production. You can also start it with `python -X tracemalloc app.py` or `PYTHONTRACEMALLOC=1`.
- It only sees memory that **Python** allocates. Memory used by C libraries and the operating system may not show.
- A **leak** is memory that keeps growing between snapshots taken at the same point in the program, for example after each request. Compare snapshots from the same state.
- Use `tracemalloc.start(10)` to keep deeper stack frames, then `statistics("traceback")`.

| Symptom | Likely cause | First action |
|---|---|---|
| Memory grows with each request | A global list or cache without a limit | Compare snapshots, find the line |
| Number in `top` is small but memory is large | Memory outside Python (C extension) | Check the extension, use OS tools |

{{< part "impact" "What you can do now" >}}

- Find the line that allocates the most memory.
- Compare two snapshots to find growth.
- Start tracing at the right time.

{{< quiz id="tm2" q="When should tracemalloc.start() be called?" options="Early, before the allocations|After the leak|Never" answer="1" explain="It records only allocations that happen after it starts." >}}
