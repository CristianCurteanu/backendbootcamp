---
title: 'Trace or track Python statement execution'
description: 'Trace which lines of your code run with the trace module. Count executed lines, follow calls, and see which code your tests never reach.'
linkTitle: 'Trace or track Python statement execution'
weight: 5
---

{{< part "concept" "Why trace" >}}

Which lines ran? Which function called which? **trace** records this. It is a simple **coverage and call-tracing tool**: you see exactly which lines were executed and how often. Lines with a count of zero were never run.

For test coverage in real projects, use `coverage.py`. Use `trace` when you want a quick answer with no installation.

{{< part "code" "Count executed lines" >}}

```python {output=auto}
import trace

def classify(n: int) -> str:
    if n < 0:
        return "negative"
    if n == 0:
        return "zero"
    return "positive"

tracer = trace.Trace(count=True, trace=False)
for value in (5, 7, 0):
    tracer.runfunc(classify, value)

counts = tracer.results().counts
first = classify.__code__.co_firstlineno
hits = {line - first: n for (_file, line), n in counts.items() if first <= line <= first + 5}
print(dict(sorted(hits.items())))
```

```text {filename="Output"}
{1: 3, 3: 3, 4: 1, 5: 2}
```

- `Trace(count=True, trace=False)` counts executions without printing every line.
- `runfunc(func, *args)` runs a function under the tracer. `results().counts` maps `(file, line)` to a count.
- The numbers above are line offsets inside `classify`. The line `return "negative"` (offset 2) does not appear: it never ran.
- From the terminal: `python -m trace --count app.py` writes `.cover` files, and `python -m trace --trace app.py` prints every line as it runs.

{{< part "ops" "Pitfalls and checks" >}}

- Tracing is slow. Use it on small examples or in tests, not in production.
- The `--trace` output can be huge. Pipe it to a file and search it.
- Standard-library lines are included unless you ignore them: use `--ignore-dir` or `ignoredirs=`.
- For branch coverage and nice reports, use `coverage.py`.

| Need | Use |
|---|---|
| Quick line counts, no install | `trace` |
| Project test coverage reports | `coverage.py` |
| Function-level timing | `cProfile` |

{{< part "impact" "What you can do now" >}}

- See which lines of a function ran.
- Find code that your examples or tests never reach.
- Choose `trace`, `coverage.py` or `cProfile`.

{{< quiz id="trc1" q="What does a line missing from the counts mean?" options="It never ran|It ran once|It is a comment" answer="1" explain="Executed lines appear in the counts. Missing lines were not run." >}}
