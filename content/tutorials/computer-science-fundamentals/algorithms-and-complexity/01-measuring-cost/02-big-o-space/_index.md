---
title: "Big-O Space Complexity"
linkTitle: "Big-O Space Complexity"
description: "Learn to measure how much extra memory code needs as input grows, how to trade time for memory, and how to process big data with constant memory."
weight: 2
---

{{< part "concept" "Why memory growth matters" >}}

**Space complexity** is the same idea as time complexity, for **memory**. It asks: how much **extra** memory does the code need when the input grows?

- `O(1)` space: the same few variables, however large the input. Example: adding up numbers with a running total.
- `O(n)` space: memory grows with the input. Example: building a full copy of a list.
- The **recursion stack** also uses memory: a recursion `n` levels deep uses `O(n)` space.

Time and space often **trade against each other**: you can store results (more memory) to avoid calculating them again (less time).

Extra memory counted on top of the input: in-place versus copying.

```mermaid
flowchart TB
  I["Input list, n items"] --> P["In place: reverse by swapping, extra memory O(1)"]
  I --> Q["Copy: build a new list, extra memory O(n)"]
```

{{< part "code" "Measure memory with tracemalloc" >}}

```python {output=auto}
import tracemalloc

def squares_list(n: int) -> list[int]:
    return [i * i for i in range(n)]               # O(n) memory: holds all results

def squares_generator(n: int):
    for i in range(n):
        yield i * i                                 # O(1) memory: one value at a time

def peak_bytes(make) -> int:
    tracemalloc.start()
    total = sum(make())                             # same result either way
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return peak

list_peak = peak_bytes(lambda: squares_list(200_000))
gen_peak = peak_bytes(lambda: squares_generator(200_000))
print("list needs more than 1 MB:", list_peak > 1_000_000)
print("generator needs less than 10 KB:", gen_peak < 10_000)
print("ratio is at least 100:", list_peak / gen_peak >= 100)
```

```text {filename="Output"}
list needs more than 1 MB: True
generator needs less than 10 KB: True
ratio is at least 100: True
```

- A **generator** produces values one by one, so it never holds the whole sequence.
- The result of `sum(...)` is the same. The memory is not.

Time-space trade-off: remember results (memoization).

```python {output=auto}
from functools import lru_cache

calls = 0

def slow_fib(n: int) -> int:
    global calls
    calls += 1
    return n if n < 2 else slow_fib(n - 1) + slow_fib(n - 2)

@lru_cache(maxsize=None)
def fast_fib(n: int) -> int:
    return n if n < 2 else fast_fib(n - 1) + fast_fib(n - 2)

print(slow_fib(22), "calls:", calls)
print(fast_fib(22), "distinct results stored:", fast_fib.cache_info().currsize)
```

```text {filename="Output"}
17711 calls: 57313
17711 distinct results stored: 23
```

{{< part "ops" "Memory in real services" >}}

- **Reading a whole file into memory** (`file.read()`) uses `O(file size)`. Reading line by line uses `O(1)`.
- **Unbounded caches are memory leaks in disguise.** `lru_cache(maxsize=None)` keeps every result forever. Set a `maxsize` for input you do not control.
- **Copies add up.** `data[:]`, `list(data)`, and `sorted(data)` each allocate `O(n)`.
- **Peak memory matters, not only the final size.** A job can crash while building a result, even if the result fits.

```python {output=auto}
import sys

big = list(range(100_000))
copy = big[:]
print(sys.getsizeof(copy) == sys.getsizeof(big))      # a second list of the same size now exists
view = iter(big)                                       # O(1): just an iterator
print(sys.getsizeof(view) < 100)
```

```text {filename="Output"}
True
True
```

| Symptom | Likely cause | First action |
|---|---|---|
| Process killed with "out of memory" | Whole dataset loaded or copied | Stream the data: iterate, do not collect |
| Memory grows over days | Cache with no limit | Set `maxsize`, or add expiry |

{{< part "impact" "What you can do now" >}}

- State the extra memory of a function as `O(1)`, `O(n)` or more.
- Choose a generator or streaming approach for large inputs.
- Use caching on purpose, with a limit.

{{< callout type="exercise" title="Exercise: Running totals with constant extra memory" >}}
Write `running_totals(numbers)` as a **generator**: it yields the total so far after each number. Prove, with `tracemalloc`, that for 200,000 numbers it uses far less peak memory than the version that builds a list.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import tracemalloc

def running_totals(numbers):
    total = 0
    for number in numbers:
        total += number
        yield total

def running_totals_list(numbers) -> list[int]:
    result, total = [], 0
    for number in numbers:
        total += number
        result.append(total)
    return result

def peak(make) -> int:
    tracemalloc.start()
    last = None
    for last in make():
        pass
    peak_bytes = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return peak_bytes

assert list(running_totals([1, 2, 3, 4])) == [1, 3, 6, 10]
generator_peak = peak(lambda: running_totals(range(200_000)))
list_peak = peak(lambda: iter(running_totals_list(range(200_000))))
assert generator_peak * 50 < list_peak
```

</details>

{{< quiz id="bs1" q="Why can an unbounded cache be a problem?" options="It grows without limit|It is slow|It is not allowed" answer="1" explain="Every new key adds memory, and nothing is removed." >}}

**Further reading**

- [Python Library: tracemalloc](https://docs.python.org/3/library/tracemalloc.html)
- [Python Tutorial: Generators](https://docs.python.org/3/tutorial/classes.html#generators)
- [Python Library: functools.lru_cache](https://docs.python.org/3/library/functools.html#functools.lru_cache)
