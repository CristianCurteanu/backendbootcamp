---
title: "Using the Python Debugger"
linkTitle: "Using the Python Debugger"
description: "Learn to stop a program with breakpoint, step through code with pdb, inspect variables, use post-mortem debugging, and read a session transcript."
weight: 5
---

{{< part "concept" "Why use a debugger" >}}

Printing values works, but each print means editing the code and running it again. A **debugger** lets you **stop the running program at any line, look at every variable, and move forward one step at a time**. You ask questions about the live program, and you do not need to guess in advance which values matter.

Python comes with a debugger, **`pdb`**. The simplest way to use it is to write **`breakpoint()`** in your code. When Python reaches it, the program stops and shows a `(Pdb)` prompt. Or start a whole script under it: `python3 -m pdb script.py`.

The commands to know (the first letter is enough):
- `n` (**next**): run the current line, and stop at the next line in this function.
- `s` (**step**): go **into** the function that the line calls.
- `c` (**continue**): run until the next breakpoint or the end.
- `b 12` or `b file.py:12`: set a **breakpoint** at a line. `b` with no argument lists them.
- `p expression` and `pp expression`: **print** a value, or pretty-print it. You can evaluate any expression.
- `l` (**list**): show the code around the current line. `w` (**where**): show the call stack.
- `u` and `d`: go **up** or **down** in the call stack.
- `r` (**return**): run until the current function returns.
- `q` (**quit**): leave and stop the program.

**Post-mortem debugging** opens the debugger **after** an exception, at the line where the error happened: `python3 -m pdb script.py` does this automatically when the script fails, and `pdb.post_mortem()` does it from your code.

{{< part "code" "A scripted debugging session" >}}

A debugger is normally interactive. To show it in a document, this program runs `pdb` on a small script, and sends commands as if you typed them. In your terminal you type them yourself.

```python {output=auto}
import subprocess
import sys
import tempfile
from pathlib import Path

script = '''def average(values):
    total = 0
    for value in values:
        total += value
    return total / len(values)

print(average([2, 4, 6]))
'''

commands = ["break 4", "continue", "p value", "p total", "next", "p total", "continue", "continue", "quit"]

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "script.py")
    path.write_text(script)
    result = subprocess.run([sys.executable, "-m", "pdb", str(path)], input="\n".join(commands) + "\n",
                            capture_output=True, text=True, cwd=folder)
    chunks = result.stdout.replace(folder, "<dir>").split("(Pdb) ")
    for command, reply in zip(commands, chunks[1:]):
        lines = [line for line in reply.strip().splitlines() if line.strip()]
        print(f"(Pdb) {command}")
        for line in lines:
            print("   ", line)
```

```text {filename="Output"}
(Pdb) break 4
    Breakpoint 1 at <dir>/script.py:4
(Pdb) continue
    > <dir>/script.py(4)average()
    -> total += value
(Pdb) p value
    2
(Pdb) p total
    0
(Pdb) next
    > <dir>/script.py(3)average()
    -> for value in values:
(Pdb) p total
    2
(Pdb) continue
    > <dir>/script.py(4)average()
    -> total += value
(Pdb) continue
    > <dir>/script.py(4)average()
    -> total += value
(Pdb) quit
```

Reading the transcript: the breakpoint stopped inside `average`, on line 4, in the first round. `p value` shows `2`, and `p total` shows `0`. After `next` (the line `total += value` has run), `total` is `2`. You looked at the live program, and changed nothing in the file.

Post-mortem debugging opens the debugger on the failing line after a crash:

```python {output=auto}
import io
import pdb
import sys

def divide_all(numbers, divisor):
    results = []
    for number in numbers:
        results.append(number / divisor)
    return results

try:
    divide_all([1, 2, 3], 0)
except ZeroDivisionError:
    traceback = sys.exc_info()[2]
    output = io.StringIO()
    debugger = pdb.Pdb(stdin=io.StringIO("p divisor\np number\np results\nq\n"), stdout=output)
    debugger.reset()
    debugger.interaction(None, traceback)                  # what pdb.post_mortem() does
    answers = [chunk.strip() for chunk in output.getvalue().split("(Pdb) ")[1:4]]
    print("divisor, number, results:", answers)
```

```text {filename="Output"}
divisor, number, results: ['0', '1', '[]']
```

The debugger opened at the failing line inside `divide_all`. It shows that `divisor` is `0`, that the first `number` is `1`, and that `results` is still empty: the first division already failed.

{{< part "ops" "Debugging in practice" >}}

- **Use `breakpoint()`, and remove it before you commit.** A forgotten breakpoint stops a production service and waits for a keyboard that nobody has. Set the environment variable `PYTHONBREAKPOINT=0` to turn all breakpoints off, and add a check for `breakpoint()` to your linter or pre-commit hooks.
- **Production services need other tools.** You cannot attach `pdb` to a running server in most deployments. Use structured logs, error tracking, tracing, and metrics. For a stuck process, `faulthandler` (`python -X faulthandler`, or `faulthandler.dump_traceback_later`) prints where every thread is.
- **Use the debugger of your editor** (VS Code, PyCharm). It has the same ideas with a visual interface: breakpoints, a variables panel, a call stack, and conditional breakpoints.
- **Conditional breakpoints** stop only when a condition is true (`b 12, value > 100`). They are very useful in loops that run thousands of times.
- **Debug tests, not only the program.** `pytest --pdb` opens the debugger at the first failing test. That is the fastest way into a failing case.
- **Remote and containers:** you can expose a debugger port (`debugpy`) in a development container. Never leave it open in production, because it gives full control over the process.
- **A debugger changes timing.** Bugs that depend on threads or time may disappear while you step. For those, use logging with timestamps.
- **Sensitive data on the screen and in history:** a session shows real values. Be careful when you debug with production data.
- **Learn five commands first:** `n`, `s`, `c`, `p`, `q`. The rest you can look up with `help`.

| Symptom | Likely cause | First action |
|---|---|---|
| A service hangs and waits | A `breakpoint()` was left in the code | Remove it, set `PYTHONBREAKPOINT=0` in production |
| `n` skips past the interesting code | `n` does not enter calls | Use `s` to step into the function |
| The debugger stops at every loop round | An unconditional breakpoint in a loop | Make it conditional, or use `until` |
| The program is stuck, with no error | A deadlock or a blocking call | Use `faulthandler` to dump the stack of all threads |

{{< part "impact" "What you can do now" >}}

- Stop a program with `breakpoint()` or `python3 -m pdb`, and move through code with `n`, `s`, `c`, `p`, `l` and `q`.
- Use breakpoints with conditions, and post-mortem debugging after a crash.
- Choose the right tool for production problems: logs, tracing and `faulthandler`.

{{< callout type="exercise" title="Exercise: Drive the debugger from code" >}}
Write `inspect_at_line(script_text, line, expressions)` that runs `script_text` under `python -m pdb` in a temporary folder, sets a breakpoint at `line`, continues to it, evaluates each text in `expressions` with `p`, and returns a list of the printed answers (as strings, in order). Use `subprocess.run` with the commands as input. Test it with the `average` script from the lesson: at line 4 the first values are `value = 2` and `total = 0`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import subprocess
import sys
import tempfile
from pathlib import Path

def inspect_at_line(script_text: str, line: int, expressions: list[str]) -> list[str]:
    commands = [f"break {line}", "continue", *[f"p {expression}" for expression in expressions], "quit"]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "script.py")
        path.write_text(script_text)
        result = subprocess.run(
            [sys.executable, "-m", "pdb", str(path)],
            input="\n".join(commands) + "\n", capture_output=True, text=True, cwd=folder, timeout=20,
        )
    chunks = result.stdout.split("(Pdb) ")
    answers = chunks[3:3 + len(expressions)]                  # skip: location, break reply, continue reply
    return [chunk.strip().splitlines()[0] for chunk in answers]

script = """def average(values):
    total = 0
    for value in values:
        total += value
    return total / len(values)

print(average([2, 4, 6]))
"""
assert inspect_at_line(script, 4, ["value", "total", "len(values)"]) == ["2", "0", "3"]
assert inspect_at_line(script, 5, ["total"]) == ["12"]
print("debugger driven from code")
```

</details>

{{< quiz id="pdb1" q="Which pdb command steps into a called function?" options="s (step)|n (next)|c (continue)" answer="0" explain="The s command goes into the function that the current line calls. n runs the call as one step." >}}

**Further reading**

- [Python Library: pdb, the Python debugger](https://docs.python.org/3/library/pdb.html)
- [Python Library: breakpoint](https://docs.python.org/3/library/functions.html#breakpoint)
- [Python Library: faulthandler](https://docs.python.org/3/library/faulthandler.html)
