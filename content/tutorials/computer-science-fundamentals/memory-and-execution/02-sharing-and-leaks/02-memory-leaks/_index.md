---
title: "Memory Leaks"
linkTitle: "Memory Leaks"
description: "Learn how programs lose memory even with garbage collection, how to find the leak with tracemalloc, and how to fix caches, listeners and cycles."
weight: 2
---

{{< part "concept" "What a leak is" >}}

A **memory leak** is memory that the program **no longer needs, but still holds**. The memory use grows over time until the process is slow or is killed for using too much.

In C, a leak usually means you forgot to call `free`. In Python and other languages with **garbage collection**, a leak means something still **references** the object, so the collector is not allowed to free it. The usual causes:

- A **cache or global list** that only grows.
- **Listeners and callbacks** that were never removed.
- **Closures and exceptions** that keep large objects alive.
- **Cycles** involving objects with special cleanup code (rarer in modern Python).

A leak is memory that is still reachable, so it is never freed.

```mermaid
flowchart LR
  R["Global cache"] --> O1["old entry 1"]
  R --> O2["old entry 2"]
  R --> O3["old entry 3"]
  Q["Nothing removes entries, so memory grows"] -.-> R
```

{{< part "code" "Find a leak with snapshots" >}}

```python {output=auto}
import linecache
import tracemalloc

class RequestLog:
    def __init__(self) -> None:
        self.entries: list[str] = []          # grows forever

    def record(self, request_id: int) -> None:
        self.entries.append(f"request {request_id} " * 10)

log = RequestLog()
tracemalloc.start()
before = tracemalloc.take_snapshot()

for request_id in range(5_000):
    log.record(request_id)

after = tracemalloc.take_snapshot()
tracemalloc.stop()

top = after.compare_to(before, "lineno")[0]
print("memory grew:", top.size_diff > 100_000)
frame = top.traceback[0]
print("grew at:", linecache.getline(frame.filename, frame.lineno).strip())
print("entries held:", len(log.entries))
```

```text {filename="Output"}
memory grew: True
grew at: self.entries.append(f"request {request_id} " * 10)
entries held: 5000
```

- Take a snapshot, run the suspect work, take a second snapshot, and **compare**. The largest growth points to the line that allocates the memory that is kept.
- The leak here is the list that keeps every entry. Nothing is "lost": it is **reachable**, so it is never freed.

The fix is to **bound** what you keep:

```python {output=auto}
from collections import OrderedDict, deque

class BoundedLog:
    def __init__(self, limit: int) -> None:
        self.entries: deque[str] = deque(maxlen=limit)

    def record(self, text: str) -> None:
        self.entries.append(text)

log = BoundedLog(limit=100)
for i in range(5_000):
    log.record(f"request {i}")
print(len(log.entries), log.entries[0])
```

```text {filename="Output"}
100 request 4900
```

{{< part "ops" "Leaks in running services" >}}

- **Unbounded caches** are the most common cause. Always set a size limit and, if data changes, an expiry.
- **Forgotten callbacks:** an object registered in an event list stays alive as long as the list does. Unsubscribe, or keep a **weak reference** (`weakref.WeakSet`, `WeakValueDictionary`).
- **Watch the trend, not the number.** Memory that rises and falls is normal. Memory that rises after every request and never falls is a leak. Plot it in your monitoring.
- **`gc.collect()` is not a fix.** If the objects are still referenced, the collector cannot free them.

```python {output=auto}
import gc
import weakref

class Listener:
    pass

class EventBus:
    def __init__(self) -> None:
        self.strong: list[Listener] = []
        self.weak: weakref.WeakSet[Listener] = weakref.WeakSet()

bus = EventBus()
a, b = Listener(), Listener()
bus.strong.append(a)
bus.weak.add(b)
del a, b
gc.collect()
print("strong list still holds:", len(bus.strong), "| weak set holds:", len(bus.weak))
```

```text {filename="Output"}
strong list still holds: 1 | weak set holds: 0
```

| Symptom | Likely cause | First action |
|---|---|---|
| Memory grows with every request | Something stores data per request | Compare `tracemalloc` snapshots around one request |
| Memory grows only after errors | Exceptions hold frames and locals | Clear references in `finally`, avoid storing exceptions |
| `gc.collect()` frees nothing | Objects are still referenced | Find the holder with `gc.get_referrers` |

{{< part "impact" "What you can do now" >}}

- Explain that a garbage-collected leak is memory that is still referenced.
- Find the growing allocation with `tracemalloc` snapshots.
- Fix leaks with bounded caches, weak references and unsubscribing.

{{< callout type="exercise" title="Exercise: A cache that cannot grow forever" >}}
This cache keeps every result. Write `LRUCache(max_size)` with `get(key)` (returns `None` when missing) and `put(key, value)`. When the cache is full, `put` must remove the **least recently used** key. Reading a key makes it the most recent.
```python
class Cache:
    def __init__(self) -> None:
        self.data = {}          # grows forever
```
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from collections import OrderedDict

class LRUCache:
    def __init__(self, max_size: int) -> None:
        self.max_size = max_size
        self._data: OrderedDict = OrderedDict()

    def get(self, key):
        if key not in self._data:
            return None
        self._data.move_to_end(key)               # now the most recent
        return self._data[key]

    def put(self, key, value) -> None:
        self._data[key] = value
        self._data.move_to_end(key)
        if len(self._data) > self.max_size:
            self._data.popitem(last=False)        # drop the oldest

    def __len__(self) -> int:
        return len(self._data)

cache = LRUCache(2)
cache.put("a", 1)
cache.put("b", 2)
assert cache.get("a") == 1          # "a" is now more recent than "b"
cache.put("c", 3)                   # evicts "b"
assert cache.get("b") is None
assert cache.get("a") == 1 and cache.get("c") == 3
for i in range(1000):
    cache.put(i, i)
assert len(cache) == 2
```

</details>

{{< quiz id="leak1" q="Why does garbage collection not stop all leaks?" options="Objects that are still referenced are never freed|It is too slow|It only works for numbers" answer="1" explain="The collector frees only unreachable objects. A forgotten reference keeps an object reachable." >}}

**Further reading**

- [Python Library: tracemalloc](https://docs.python.org/3/library/tracemalloc.html)
- [Python Library: gc](https://docs.python.org/3/library/gc.html)
- [Python Library: weakref](https://docs.python.org/3/library/weakref.html)
