---
title: 'Measure execution time of small code snippets'
description: 'Measure how fast small pieces of code run with timeit. Compare two versions fairly, repeat measurements and avoid common timing mistakes.'
linkTitle: 'Measure execution time of small code snippets'
weight: 4
---

{{< part "concept" "Why timeit" >}}

"Which is faster?" is a question to **measure**, not to guess. **timeit** runs a small piece of code many times, turns off the garbage collector during the test, and uses a precise clock. This gives a fair comparison.

Measure only after the code is correct, and only on code that is really slow in your program.

{{< part "code" "Compare two versions" >}}

```python {output=auto}
import timeit

setup = "words = ['backend'] * 1000"
join_time = min(timeit.repeat("''.join(words)", setup, number=2000, repeat=5))
concat_time = min(timeit.repeat("s = ''\nfor w in words: s += w", setup, number=2000, repeat=5))

print(f"join:   {join_time * 1000:.1f} ms for 2000 runs")
print(f"concat: {concat_time * 1000:.1f} ms for 2000 runs")
print("join is faster:", join_time < concat_time)
```

```text {filename="Output"}
join:   4.1 ms for 2000 runs
concat: 33.3 ms for 2000 runs
join is faster: True
```

- `timeit.timeit(stmt, setup, number)` returns the **total** time for `number` runs, in seconds.
- `timeit.repeat(..., repeat=5)` repeats the measurement. Use the **minimum**: slower runs only show noise from other programs.
- `setup` runs once and is **not** timed.
- From the terminal: `python -m timeit -s "x = list(range(1000))" "sum(x)"`.
{{< callout type="info" title="Your numbers will differ" >}}
The times depend on your computer and Python version. Look at the **ratio** between the two versions, not at the exact milliseconds.
{{< /callout >}}

{{< part "ops" "Pitfalls and checks" >}}

- Do not time **one** run. Short code finishes in microseconds, and noise is larger than the result.
- Keep `setup` outside the measured code, or you measure the setup.
- Compare under the same conditions: same data, same machine, no heavy programs running.
- A faster micro-benchmark does not always make the program faster. Use a **profiler** (`cProfile`) to find where the time really goes.

| Symptom | Likely cause | First action |
|---|---|---|
| Results change a lot between runs | Noise from other programs | Use `repeat` and the minimum |
| Both versions look the same | Too few runs | Increase `number` |

{{< part "impact" "What you can do now" >}}

- Compare code versions with real measurements.
- Use `repeat` and the minimum for stable results.
- Know when to use a profiler instead.

{{< quiz id="tim1" q="Which value should you take from repeat()?" options="The maximum|The minimum|The first" answer="2" explain="The fastest run has the least noise from other programs." >}}
