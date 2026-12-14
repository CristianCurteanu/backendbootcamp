---
title: 'Debugger framework'
description: 'Understand bdb, the base class under pdb. Build a tiny debugger that records each executed line, and see how breakpoints and stepping work.'
linkTitle: 'Debugger framework'
weight: 1
---

{{< part "concept" "Why bdb" >}}

**bdb** is the **debugger framework**. The `pdb` debugger is built on it. You rarely use `bdb` directly. You use it to **build your own tools**: a debugger for a web framework, a tool that records execution, or a teaching aid.

It works by hooking into Python's tracing system. For each line, call and return, it calls a method of your class.

{{< part "code" "Record every executed line" >}}

```python {output=auto}
import bdb

class LineRecorder(bdb.Bdb):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[tuple[str, int]] = []

    def user_line(self, frame) -> None:
        code = frame.f_code
        self.lines.append((code.co_name, frame.f_lineno - code.co_firstlineno))
        self.set_step()          # stop again on the next line

def compute(n: int) -> int:
    total = 0
    for i in range(n):
        total += i
    return total

recorder = LineRecorder()
result = recorder.runcall(compute, 3)
print(result)
print(recorder.lines)
```

```text {filename="Output"}
3
[('compute', 1), ('compute', 2), ('compute', 3), ('compute', 2), ('compute', 3), ('compute', 2), ('compute', 3), ('compute', 2), ('compute', 4)]
```

- `runcall(func, *args)` runs a function under the debugger.
- `user_line(frame)` is called **before each line** runs. The `frame` knows the file, the line and the local variables.
- `set_step()` continues to the next line. `set_continue()` runs to the next breakpoint. `set_break(filename, lineno)` adds a breakpoint.
- The numbers show the line **inside** the function (0 is the `def` line).

{{< part "ops" "Pitfalls and checks" >}}

- Tracing makes code **much slower**. Never leave it on in production.
- Only one debugger can use Python's trace hook at a time.
- `user_line` runs inside your program. An error there can break the debugged code. Keep it simple.
- To find the right method, read the docstrings of `bdb.Bdb`: `user_call`, `user_return`, `user_exception`.
- For real debugging, use `pdb` or an IDE.

{{< part "impact" "What you can do now" >}}

- Explain how debuggers use tracing hooks.
- Record execution with a `Bdb` subclass.
- Know when to use `pdb` instead.

{{< quiz id="bdb1" q="Which method does Bdb call before each executed line?" options="user_line|run_line|on_line" answer="1" explain="`user_line(frame)` is the line hook." >}}
