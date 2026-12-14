---
title: 'System-specific parameters and functions'
description: 'Use the sys module to read command-line arguments, exit with a status code, inspect modules and the Python version, and write to stdout and stderr.'
linkTitle: 'System-specific parameters and functions'
weight: 1
---

{{< part "concept" "Why sys" >}}

**sys** gives your program access to the Python interpreter itself: the command-line arguments (`sys.argv`), the version, the import path, the standard streams (`stdin`, `stdout`, `stderr`) and the way to **exit with a status code**. Every command-line tool and many services use it.

{{< part "code" "Arguments, streams, exit codes and modules" >}}

```python {output=auto}
import sys

def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: tool NAME", file=sys.stderr)
        return 2
    print(f"Hello, {argv[1]}!")
    return 0

print(main(["tool", "Ana"]))
print(main(["tool"]))

print(sys.version_info >= (3, 11), sys.version_info[:2] >= (3, 11))
print("json" in sys.modules, "json" in sys.stdlib_module_names)
import json
print("json" in sys.modules)
sys.stdout.write("written without a newline")
sys.stdout.write("\n")
print(sys.getrecursionlimit(), sys.getsizeof([1, 2, 3]) > 0)
```

```text {filename="Output"}
Hello, Ana!
0
2
True True
False True
True
written without a newline
1000 True
```

- `sys.argv` is the list of arguments. `argv[0]` is the script name.
- Return an **exit code** from `main` and call `sys.exit(main(sys.argv))`. `0` means success. Any other value means failure.
- Write errors and messages for people to `sys.stderr`. Keep `stdout` for data that other programs read.
- `sys.modules` is the dictionary of modules that are already imported.

{{< part "ops" "Pitfalls and checks" >}}

- `sys.exit("message")` prints the message to stderr and exits with code `1`.
- `sys.exit()` raises `SystemExit`. A bare `except:` catches it by mistake.
- Do not change `sys.path` to fix imports in a project. Install the package properly (editable install) or use `python -m`.
- For real argument parsing, use `argparse` instead of reading `sys.argv` by hand.
- Check the version with a tuple: `sys.version_info >= (3, 11)`, not with text.

```python {output=auto}
import sys

try:
    sys.exit(3)
except SystemExit as error:
    print("exit code would be", error.code)
```

```text {filename="Output"}
exit code would be 3
```

{{< part "impact" "What you can do now" >}}

- Read arguments and return correct exit codes.
- Send data to stdout and messages to stderr.
- Check the Python version and imported modules.

{{< quiz id="sys1" q="What does exit code 0 mean?" options="Success|Failure|Warning" answer="1" explain="By convention, 0 is success. Other numbers are failures." >}}
