---
title: 'Garbage Collector interface'
description: 'Understand Python''s garbage collector with gc. See reference counting versus cycle collection, find leaks and control collection in rare cases.'
linkTitle: 'Garbage Collector interface'
weight: 11
---

{{< part "concept" "Why gc" >}}

Python frees most objects at once, using **reference counting**: when the count reaches zero, the memory is released. But objects that point to each other (a **cycle**) never reach zero. The **garbage collector** (module **gc**) finds and frees such cycles.

You rarely touch it. You use it to **investigate memory problems**.

{{< part "code" "Cycles and collection" >}}

```python {output=auto}
import gc
import weakref

class Node:
    def __init__(self) -> None:
        self.other: "Node | None" = None

a, b = Node(), Node()
a.other, b.other = b, a              # a cycle: a -> b -> a
probe = weakref.ref(a)

del a, b
print("still alive after del:", probe() is not None)
found = gc.collect()
print("collected objects:", found > 0)
print("alive after gc.collect():", probe() is not None)

print(gc.isenabled(), len(gc.get_threshold()))
```

```text {filename="Output"}
still alive after del: True
collected objects: True
alive after gc.collect(): False
True 3
```

- `del a, b` removes the names, but the cycle keeps both objects alive.
- `gc.collect()` finds the cycle and frees it. It returns the number of unreachable objects found.
- The collector also runs **automatically** when allocations reach a threshold (`gc.get_threshold()`).
- A **weak reference** (`weakref.ref`) lets you check if an object is still alive, without keeping it alive.

{{< part "ops" "Pitfalls and checks" >}}

- Do not call `gc.collect()` in a loop to "fix" memory. Find **why** objects stay alive: a global list, a cache, a cycle with `__del__`, or a reference in a traceback.
- `gc.get_objects()` and `gc.get_referrers(obj)` help you find who holds an object. Use `tracemalloc` to see where it was created.
- `gc.disable()` can speed up allocation-heavy code, but then **you** must call `gc.collect()`. Measure first.
- In pre-fork servers (Gunicorn), `gc.freeze()` before forking reduces copy-on-write memory growth. Read the server documentation first.

| Symptom | Likely cause | First action |
|---|---|---|
| Memory grows, never drops | Objects referenced from a global or cache | `tracemalloc`, `gc.get_referrers` |
| Objects with `__del__` in cycles | Ordering problems in old Python versions | Use context managers instead of `__del__` |

{{< part "impact" "What you can do now" >}}

- Explain reference counting and cycle collection.
- Use `gc.collect()` and weak references to test for leaks.
- Avoid unneeded `gc` tricks.

{{< quiz id="gc1" q="Why do objects in a cycle need the garbage collector?" options="Their reference count never reaches zero|They are too big|They use threads" answer="1" explain="Objects that reference each other keep each other's counts above zero." >}}
