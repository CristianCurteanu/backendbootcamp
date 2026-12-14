---
title: 'The Python Debugger'
description: 'Debug Python step by step with pdb. Set breakpoints with breakpoint(), step through code, print variables and use post-mortem debugging.'
linkTitle: 'The Python Debugger'
weight: 3
---

{{< part "concept" "Why pdb" >}}

`print()` debugging is slow: you add a line, run, read, remove the line, repeat. The **pdb** debugger lets you **stop** the program at a line and look around: read variables, run code, and step forward line by line.

{{< part "code" "Start the debugger" >}}

In your code, add one line. When Python reaches it, the program pauses with a `(Pdb)` prompt:

```python {norun=true}
def average(values: list[int]) -> float:
    total = sum(values)
    breakpoint()                 # stops here
    return total / len(values)

average([])
```

Common commands at the prompt:

| Command | What it does |
|---|---|
| `p expr` | Print a value: `p total` |
| `n` | Run the next line (**n**ext) |
| `s` | Step **into** a function |
| `c` | **C**ontinue until the next breakpoint |
| `l` | **L**ist the code around the current line |
| `w` | Show the call stack (**w**here) |
| `q` | **Q**uit |

A scripted session, so you can see it work without typing:

```python {output=auto}
import io
import pdb

def average(values: list[int]) -> float:
    total = sum(values)
    count = len(values)
    return total / count

commands = io.StringIO("n\nn\np total\np count\nc\n")
output = io.StringIO()
debugger = pdb.Pdb(stdin=commands, stdout=output, nosigint=True)
result = debugger.runcall(average, [4, 6, 8])

lines = output.getvalue().replace("(Pdb) ", "\n").splitlines()
answers = [line for line in lines if line.strip().isdigit()]
print("printed values:", answers)   # p total -> 18, p count -> 3
print("result:", result)
```

```text {filename="Output"}
printed values: ['18', '3']
result: 6.0
```

{{< part "ops" "Pitfalls and checks" >}}

- After a crash, start the debugger on the error: run `python -m pdb app.py`, then `c`. When the program fails, you land at the failing line (**post-mortem**). In code, call `pdb.post_mortem()` inside an `except` block.
- Set `PYTHONBREAKPOINT=0` to switch **all** `breakpoint()` calls off, for example in production. Do not leave breakpoints in released code.
- Use `ipdb` or an IDE for a nicer interface.
- A debugger that waits for keyboard input blocks a server. Use it only on your own computer or in a dev container.

```python {output=auto}
import os

print(os.environ.get("PYTHONBREAKPOINT", "(not set)"))
```

```text {filename="Output"}
(not set)
```

{{< part "impact" "What you can do now" >}}

- Pause code with `breakpoint()` and inspect variables.
- Step through code and read the call stack.
- Debug after a crash with post-mortem mode.

{{< quiz id="pdb1" q="Which command continues until the next breakpoint?" options="c|n|s" answer="1" explain="`c` continues. `n` runs one line. `s` steps into a call." >}}
