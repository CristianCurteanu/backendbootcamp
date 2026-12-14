---
title: "Command-Line Tool"
linkTitle: "Command-Line Tool"
description: "Build logstat, a small command-line tool that summarises a log file, with arguments, standard input, exit codes and error messages like a professional tool."
weight: 1
---

{{< part "concept" "Why build command-line tools" >}}

A **command-line tool** is a program that you run in a terminal, with arguments: `logstat app.log --level ERROR`. A lot of backend work is done by such tools: deployment scripts, data imports, maintenance jobs, health checks. They are the simplest useful programs you can write, and they use everything from this tutorial: functions, files, dictionaries, errors and modules.

A good tool follows a **contract** that every user of the terminal expects:
- It takes **arguments and options** (`--top 5`), and prints a clear **help** text for `--help`. The `argparse` module does the parsing, the help and the error messages for you.
- It reads from **files or standard input**, so that it works in a pipeline: `cat app.log | logstat`.
- It writes **results to standard output** and **messages for humans to standard error**, so that `logstat app.log > report.txt` writes only the results into the file.
- It ends with an **exit code**: `0` for success, and non-zero for a problem. Scripts, schedulers and CI systems use the code to decide what to do next. By convention `2` means a usage error.

The project: **logstat** reads log lines such as `2025-03-14 12:00:00 ERROR payment failed`, counts the lines per level, and shows the most frequent messages. It exits with `1` when it finds errors, which lets a script react to it.

The tool reads arguments and a file or stdin, writes results to stdout, messages to stderr, and ends with an exit code.

```mermaid
flowchart LR
  A["Arguments"] --> M["main()"]
  F["File or stdin"] --> M
  M --> O["stdout: results"]
  M --> E["stderr: messages"]
  M --> X["Exit code 0, 1 or 2"]
```

{{< part "code" "The whole tool, and how it behaves" >}}

The tool is the text in `SOURCE` below. Copy it into a file named `logstat.py` to use it. The rest of the program writes it to a temporary folder, and runs it the way a terminal would, so that you see its real behaviour, including its exit codes.

### The program: parsing and summarising

The tool is stored as a string, beginning with the parser and the summary function.

```python {output=auto}
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = '''
"""logstat: summarise a log file. Exit code 0 = clean, 1 = errors found, 2 = usage problem."""
import argparse
import collections
import json
import sys

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


def parse_line(line):
    """Return (level, message) for a line like '2025-03-14 12:00:00 ERROR disk full', or None."""
    parts = line.rstrip("\\n").split(" ", 3)
    if len(parts) < 4 or parts[2] not in LEVELS:
        return None
    return parts[2], parts[3]


def summarise(lines, level=None, top=3):
    levels = collections.Counter()
    messages = collections.Counter()
    skipped = 0
    for line in lines:
        if not line.strip():
            continue
        parsed = parse_line(line)
        if parsed is None:
            skipped += 1
            continue
        line_level, message = parsed
        levels[line_level] += 1
        if level is None or line_level == level:
            messages[message] += 1
    return {"levels": dict(levels), "top": messages.most_common(top), "skipped": skipped}


```

### The program: arguments and main

An argparse parser and a main function that returns an exit code.

```python {cont=true}
def build_parser():
    parser = argparse.ArgumentParser(prog="logstat", description="Summarise a log file.")
    parser.add_argument("file", nargs="?", help="log file (standard input if omitted)")
    parser.add_argument("--level", choices=LEVELS, help="rank only messages of this level")
    parser.add_argument("--top", type=int, default=3, help="how many messages to show")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.top < 1:
        print("logstat: --top must be at least 1", file=sys.stderr)
        return 2
    try:
        if args.file:
            with open(args.file, encoding="utf-8") as handle:
                report = summarise(handle, args.level, args.top)
        else:
            report = summarise(sys.stdin, args.level, args.top)
    except FileNotFoundError:
        print(f"logstat: no such file: {args.file}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        for name in LEVELS:
            if name in report["levels"]:
                print(f"{name:<9}{report['levels'][name]}")
        for message, count in report["top"]:
            print(f"{count:>4}  {message}")
        if report["skipped"]:
            print(f"({report['skipped']} unreadable lines skipped)", file=sys.stderr)
    return 1 if report["levels"].get("ERROR") or report["levels"].get("CRITICAL") else 0


if __name__ == "__main__":
    sys.exit(main())
'''

```

### Run it in a temporary folder

A sample log and a list of cases run the tool as a subprocess.

```python {cont=true}
LOG = """2025-03-14 12:00:00 INFO started
2025-03-14 12:00:01 ERROR payment failed
2025-03-14 12:00:02 ERROR payment failed
2025-03-14 12:00:03 WARNING slow query
garbage line
2025-03-14 12:00:04 INFO started
"""

with tempfile.TemporaryDirectory() as folder:
    tool = Path(folder, "logstat.py")
    tool.write_text(SOURCE.lstrip("\n"))
    Path(folder, "app.log").write_text(LOG)
    Path(folder, "clean.log").write_text("2025-03-14 12:00:00 INFO ok\n")

    def run(*args, stdin=None):
        result = subprocess.run([sys.executable, str(tool), *args], capture_output=True, text=True, input=stdin, cwd=folder)
        return result.returncode, result.stdout, result.stderr

    cases = [["app.log"], ["app.log", "--level", "ERROR", "--top", "1"], ["app.log", "--json"], ["clean.log"],
             ["missing.log"], ["--top", "0", "app.log"], ["app.log", "--level", "LOUD"]]
    for args in cases:
        code, out, err = run(*args)
        print("$ logstat", " ".join(args), "-> exit", code)
        for line in out.splitlines():
            print("   ", line)
        for line in err.strip().splitlines()[-1:]:
            print("   stderr:", line)
    print("from standard input, exit code:", run(stdin=LOG)[0])
```

```text {filename="Output"}
$ logstat app.log -> exit 1
    INFO     2
    WARNING  1
    ERROR    2
       2  started
       2  payment failed
       1  slow query
   stderr: (1 unreadable lines skipped)
$ logstat app.log --level ERROR --top 1 -> exit 1
    INFO     2
    WARNING  1
    ERROR    2
       2  payment failed
   stderr: (1 unreadable lines skipped)
$ logstat app.log --json -> exit 1
    {"levels": {"ERROR": 2, "INFO": 2, "WARNING": 1}, "skipped": 1, "top": [["started", 2], ["payment failed", 2], ["slow query", 1]]}
$ logstat clean.log -> exit 0
    INFO     1
       1  ok
$ logstat missing.log -> exit 2
   stderr: logstat: no such file: missing.log
$ logstat --top 0 app.log -> exit 2
   stderr: logstat: --top must be at least 1
$ logstat app.log --level LOUD -> exit 2
   stderr: logstat: error: argument --level: invalid choice: 'LOUD' (choose from 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL')
from standard input, exit code: 1
```

Read the results as a user would:
- The default run lists the counts per level and the top messages. The unreadable line is reported on **standard error**, so it does not pollute the results.
- `--level ERROR --top 1` ranks only the error messages, and shows one.
- `--json` prints the same report in a machine-readable form.
- The exit code is `1` when the log has errors, `0` when it is clean, and `2` for a missing file or a bad option. `argparse` produced the last error message by itself.

{{< part "ops" "Making a tool that others can rely on" >}}

- **Keep logic out of `main`.** `summarise` and `parse_line` are plain functions that take lines and return data. You can test them without a terminal. `main` only connects arguments, files and printing.
- **Test `main` too.** Pass the arguments as a list (`main(["app.log", "--json"])`) and check the return value. Pass in the streams (stdin, stdout) as parameters if you need to capture the output.
- **Exit codes are part of your interface.** Document them. Do not change what a code means later. Scripts and CI jobs depend on it. Use `sys.exit(main())`, and never print an error and then exit with `0`.
- **Messages for humans go to stderr, results go to stdout.** A tool that mixes them breaks pipelines.
- **Help is documentation.** Every option has a `help=` text. `--help` should show an example for the common case.
- **Install it as a command.** In `pyproject.toml`, an entry point (`[project.scripts] logstat = "logstat:main"`) makes `pip install .` create a real `logstat` command.
- **Handle large inputs.** The tool reads line by line, so a 10 GB log uses the same memory as a small one. Avoid `read()` on input of unknown size.
- **Handle the pipe being closed.** `logstat app.log | head -1` closes the pipe early. A robust tool catches `BrokenPipeError` and exits quietly.
- **Do not trust arguments.** A file name from the command line may be a path that you should not open. For tools that run with high privileges (cron as root), validate paths and never build shell commands from arguments.
- **Do not print secrets.** Pass secrets through environment variables or files with strict permissions, and not as arguments (arguments are visible in `ps`).

| Symptom | Likely cause | First action |
|---|---|---|
| The tool hangs when started with no file | It is waiting for standard input | Press Ctrl-D, or pass a file |
| A script cannot tell success from failure | The tool always exits with `0` | Return proper exit codes |
| `> report.txt` contains warnings | Messages are printed to stdout | Print them to stderr |
| `BrokenPipeError` with `| head` | The reader closed the pipe | Catch it and exit |

{{< part "impact" "What you can do now" >}}

- Build a tool with `argparse`, standard input and output, error messages and exit codes.
- Separate logic from the command-line layer so that both can be tested.
- Plan how a tool is documented, installed and run safely in automation.

{{< callout type="exercise" title="Exercise: A word-frequency tool" >}}
Write `main(argv=None, stdin=None, stdout=None)` for a tool `wordfreq` that counts the words in a text. It takes an optional file name (if there is none, it reads `stdin`) and `--top N` (default 3). It prints lines like `3 the` (count, then word, most frequent first, ties in alphabetical order), with words made lower case and punctuation removed from the edges. It returns `0`, or `2` and prints a message to `stderr` for a missing file. Use `argparse`, and accept the streams as parameters so that you can test the tool in memory.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import argparse
import collections
import io
import sys
import tempfile
from pathlib import Path

def main(argv=None, stdin=None, stdout=None) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    parser = argparse.ArgumentParser(prog="wordfreq")
    parser.add_argument("file", nargs="?")
    parser.add_argument("--top", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        if args.file:
            with open(args.file, encoding="utf-8") as handle:
                text = handle.read()
        else:
            text = stdin.read()
    except FileNotFoundError:
        print(f"wordfreq: no such file: {args.file}", file=sys.stderr)
        return 2
    words = [word.strip(".,;:!?\"'()").lower() for word in text.split()]
    counts = collections.Counter(word for word in words if word)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    for word, count in ranked[:args.top]:
        print(count, word, file=stdout)
    return 0

out = io.StringIO()
assert main(["--top", "2"], stdin=io.StringIO("The cat. The dog! the end, cat?"), stdout=out) == 0
assert out.getvalue() == "3 the\n2 cat\n"

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "text.txt")
    path.write_text("b a b a c", encoding="utf-8")
    out = io.StringIO()
    assert main([str(path)], stdout=out) == 0
    assert out.getvalue() == "2 a\n2 b\n1 c\n"                  # ties: alphabetical order
    assert main([str(Path(folder, "missing.txt"))], stdout=io.StringIO()) == 2
print("wordfreq works in memory and with files")
```

</details>

{{< quiz id="cli1" q="Where should a command-line tool print error messages?" options="To standard error|To standard output|Into the result file" answer="0" explain="Errors go to stderr so that redirecting stdout to a file keeps results and messages apart." >}}

**Further reading**

- [Python Library: argparse](https://docs.python.org/3/library/argparse.html)
- [Python Tutorial: Command line arguments](https://docs.python.org/3/tutorial/stdlib.html#command-line-arguments)
- [Command Line Interface Guidelines](https://clig.dev/)
