---
title: 'Dump the Python traceback'
description: 'Find crashes and hangs with faulthandler. Print Python tracebacks on fatal errors, on signals, and after a time-out.'
linkTitle: 'Dump the Python traceback'
weight: 2
---

{{< part "concept" "Why faulthandler" >}}

Some failures give no normal Python error: a **segmentation fault** in a C extension, a deadlock, a program that hangs. **faulthandler** prints the Python traceback **at that moment**, so you see which line was running. It is small, safe and very useful for production incidents.

{{< part "code" "Turn it on" >}}

```python {output=auto}
import faulthandler
import sys

faulthandler.enable()                       # dump on SIGSEGV, SIGFPE, SIGABRT...
print("enabled:", faulthandler.is_enabled())

faulthandler.dump_traceback_later(30, exit=False)   # dump if still running after 30 s
faulthandler.cancel_dump_traceback_later()          # the work finished in time
print("watchdog cancelled")
```

```text {filename="Output"}
enabled: True
watchdog cancelled
```

A traceback dump looks like this (the function and file names are examples):

```text {filename="Output"}
Fatal Python error: Segmentation fault

Current thread 0x00007f3a (most recent call first):
  File "app.py", line 12 in process
  File "app.py", line 20 in main
```

- `faulthandler.enable()` is the main call. Add it at the start of your program, or run `python -X faulthandler app.py`, or set `PYTHONFAULTHANDLER=1`.
- `dump_traceback_later(seconds)` is a **watchdog**: if the program is still busy after that time, it dumps all thread stacks. Use it to find hangs.
- `dump_traceback(file=...)` prints the stacks on demand.

{{< part "ops" "Pitfalls and checks" >}}

- By default the dump goes to **stderr**. Under Docker or systemd, make sure stderr is collected.
- To write to a file, keep the **file object open** for the life of the program: `faulthandler.enable(file=open("crash.log", "w"))`.
- `faulthandler.register(signal.SIGUSR1)` lets you ask a running process for its stacks with `kill -USR1 <pid>` (Linux and macOS).
- It does not fix anything. It tells you **where** to look.

| Symptom | Likely cause | First action |
|---|---|---|
| Process stops, no error | Deadlock or infinite wait | Use `dump_traceback_later` or `register` |
| "Segmentation fault" only | Bug in a C extension | Read the dumped stack |

{{< part "impact" "What you can do now" >}}

- Get tracebacks from crashes and hangs.
- Add a watchdog timer for stuck code.
- Ask a live process for its stacks with a signal.

{{< quiz id="fh1" q="What does dump_traceback_later help you find?" options="Hangs|Syntax errors|Slow imports" answer="1" explain="It dumps stacks if the program is still running after the delay." >}}
