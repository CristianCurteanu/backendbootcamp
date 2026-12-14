---
title: 'Performance analysis'
description: 'Find slow functions with cProfile and pstats. Read call counts and times, sort the report and decide what to optimize first.'
linkTitle: 'Performance analysis'
weight: 7
---

{{< part "concept" "Why profile" >}}

Programs are slow in surprising places. A **profiler** measures **where time goes**: which functions run, how many times, and how long. **cProfile** is the fast profiler (written in C). **pstats** reads and sorts its results. The older `profile` module does the same in pure Python, but it is slower, so use `cProfile`.

Rule: **measure first, then optimize**. Fix the biggest cost, not the code that "looks slow".

{{< part "code" "Profile a function" >}}

```python {output=auto}
import cProfile
import pstats

def slow_square_sum(n: int) -> int:
    return sum(square(i) for i in range(n))

def square(x: int) -> int:
    return x * x

def run() -> None:
    for _ in range(3):
        slow_square_sum(1000)

profiler = cProfile.Profile()
profiler.enable()
run()
profiler.disable()

stats = pstats.Stats(profiler)
rows = {func[2]: data for func, data in stats.stats.items() if func[2] in ("square", "slow_square_sum", "run")}
for name in ("run", "slow_square_sum", "square"):
    calls = rows[name][1]
    print(f"{name:16} calls={calls}")
```

```text {filename="Output"}
run              calls=1
slow_square_sum  calls=3
square           calls=3000
```

- `profiler.enable()` and `disable()` bracket the code you measure. `cProfile.run("code", sort="cumulative")` is a short form.
- `ncalls` is the number of calls. `tottime` is time **inside** the function. `cumtime` includes the functions it calls.
- Print a report: `stats.sort_stats("cumulative").print_stats(10)`.
- From the terminal: `python -m cProfile -s cumulative app.py`.

{{< part "ops" "Pitfalls and checks" >}}

- Profiling adds overhead. The ratios are useful, the absolute times are not.
- Sort by `cumulative` to find the slow **paths**, and by `tottime` to find the slow **functions**.
- A function called millions of times with tiny cost each can be the real problem: look at `ncalls`.
- Profile with **realistic data**. A tiny test input hides the real hot spots.
- For visual reports, use tools like `snakeviz` on the saved file: `profiler.dump_stats("out.prof")`.

| Symptom | Likely cause | First action |
|---|---|---|
| One function has huge `tottime` | Slow code inside it | Optimize or replace the algorithm |
| One function has huge `ncalls` | Called in a loop too often | Call it less, cache the result |
| Large `cumtime`, small `tottime` | Slow code in what it calls | Look at its children |

{{< part "impact" "What you can do now" >}}

- Profile code and read `ncalls`, `tottime` and `cumtime`.
- Find the real hot spot before you change code.
- Save profiles for visual tools.

{{< quiz id="prf1" q="Which column includes time spent in called functions?" options="tottime|cumtime|ncalls" answer="2" explain="`cumtime` is cumulative: the function plus everything it calls." >}}
