---
title: 'Exit handlers'
description: 'Run cleanup code when Python exits with atexit. Register handlers, know their order, and understand when they do not run.'
linkTitle: 'Exit handlers'
weight: 9
---

{{< part "concept" "Why atexit" >}}

Some cleanup should happen at the end of the program: flush a buffer, close a connection, write a summary. **atexit** lets you **register functions** that Python calls when the interpreter shuts down normally.

{{< part "code" "Register exit handlers" >}}

```python {output=auto}
import atexit

def save_state(name: str) -> None:
    print("saving", name)

def close_connection() -> None:
    print("closing connection")

atexit.register(close_connection)
atexit.register(save_state, "session-42")

@atexit.register
def last_words() -> None:
    print("goodbye")

print("program body finished")
```

```text {filename="Output"}
program body finished
goodbye
saving session-42
closing connection
```

- `atexit.register(func, *args)` adds a handler. It also works as a decorator.
- Handlers run in **reverse order** (last registered, first run): `goodbye`, then `saving`, then `closing connection`.
- They run after your main code ends, or after `sys.exit()`.

{{< part "ops" "Pitfalls and checks" >}}

- Handlers **do not run** if the process is killed by a signal (`SIGKILL`, and `SIGTERM` without a handler), if Python crashes, or if `os._exit()` is used.
- For services, handle `SIGTERM` with `signal` and exit normally, so `atexit` can run.
- Keep handlers **short and safe**. An error in a handler is printed, and the other handlers still run.
- Do not start new threads or do slow network calls in a handler.
- For cleanup that belongs to a block of code, use a `with` statement instead of `atexit`.

| Situation | `atexit` runs? |
|---|---|
| Normal end of the script | Yes |
| `sys.exit()` | Yes |
| Unhandled exception | Yes |
| `os._exit()`, `kill -9` | No |

{{< part "impact" "What you can do now" >}}

- Register cleanup functions for the end of a program.
- Predict their order.
- Know when they are skipped.

{{< quiz id="at1" q="In which order do atexit handlers run?" options="Last registered first|First registered first|Random" answer="1" explain="They run in reverse order of registration." >}}
