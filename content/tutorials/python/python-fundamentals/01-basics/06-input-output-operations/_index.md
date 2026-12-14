---
title: "Input and Output"
linkTitle: "Input and Output"
description: "Learn how a program reads input and writes output with input and print, formats text with f-strings, and why standard streams matter for real tools."
weight: 6
---

{{< part "concept" "Why input and output matter" >}}

A program that cannot take data in or show results is of no use. **Input** is data that comes into the program: what a user types, a file, a request from the network. **Output** is what goes out: text on the screen, a file, a response.

In Python the two basic tools are:
- `print(...)` writes text to **standard output** (`stdout`).
- `input(prompt)` reads one line from **standard input** (`stdin`) and returns it as a **string**, without the line break.

Both of these use **standard streams**, one of the oldest ideas of Unix. A program writes normal output to `stdout` and error messages to **`stderr`**, and reads from `stdin`. The shell can connect them to files or to other programs (`python3 app.py > out.txt`, `cat data | python3 app.py`). Because of this, a program that uses these streams can be combined with others, in a script or a pipeline.

Remember that **`input()` always returns text**. If you need a number, convert it, and decide what to do when the text is not a number.

{{< part "code" "Read, convert and format" >}}

`input()` waits for a person, so to make this example run on its own, we give the program a fake keyboard by replacing `sys.stdin`. In a real script you would not do this.

```python {output=auto}
import io
import sys

sys.stdin = io.StringIO("Ada\n36\nnot a number\n")      # a fake keyboard, for this demo only

name = input("Name: ")                                    # the prompt goes to stdout
age = int(input("Age: "))
print()
print(f"{name} is {age} years old.")

raw = input("Next age: ")
try:
    next_age = int(raw)
except ValueError:
    print(f"{raw!r} is not a whole number")
```

```text {filename="Output"}
Name: Age: 
Ada is 36 years old.
Next age: 'not a number' is not a whole number
```

The fake keyboard gave the answers `Ada`, `36` and `not a number`. Notice what is going on: the conversion `int(...)` fails on bad input, and the program handles it. The prompts appear in the output because `input` writes them to `stdout`.

`print` and f-strings give you control over the format:

```python {output=auto}
import sys

print("a", "b", "c")                         # a space between values
print("a", "b", "c", sep="-")                # a custom separator
print("no newline", end=" | ")
print("same line")
print("to stderr", file=sys.stderr)          # error messages go to stderr, not stdout

price, quantity = 4.5, 3
print(f"{price:.2f} x {quantity} = {price * quantity:8.2f}")      # 2 decimals, width 8
print(f"{1234567.891:,.1f}")                                      # thousands separators
print(f"{'left':<8}|{'right':>8}|{'mid':^8}|")                    # alignment
print(f"{255:#x} {255:08b} {0.256:.1%}")                          # hex, binary, percent
print(f"{price=}")                                                # name and value, useful for debugging
```

```text {filename="Output"}
a b c
a-b-c
no newline | same line
4.50 x 3 =    13.50
1,234,567.9
left    |   right|  mid   |
0xff 11111111 25.6%
price=4.5
```

Only the lines that go to `stdout` are shown in the output block. The `stderr` line is shown on a terminal, but it is a separate stream.

{{< part "ops" "Input and output in real programs" >}}

- **Never trust input.** Anything a user, a file or a network sends can be wrong, too long, or hostile. Validate it, convert it with care, and give a clear message.
- **`input()` blocks.** A script that calls `input()` waits forever when it runs in a scheduler, a container or a pipeline with no keyboard. Real tools take **arguments** (the `argparse` module, module 9) and read files or `stdin` instead.
- **Use `stderr` for messages and `stdout` for results.** Then `python3 tool.py > result.txt` writes only the results to the file, and the warnings remain on the screen.
- **`print` is not logging.** For a real application use the `logging` module: it adds time, level and destination, and you can turn it on or off without changing code.
- **Do not print secrets.** Passwords and tokens that you print end up in logs and terminals. For a password prompt use `getpass.getpass()`, which does not show the typed characters.
- **Buffering.** Output may be held in a buffer and appear late when a program writes to a file or a pipe. Use `print(..., flush=True)` when timing matters, for example a progress line.
- **Encoding.** Text is written in the encoding of the terminal or file, normally UTF-8. A wrong encoding shows as strange characters or `UnicodeEncodeError`.

| Symptom | Likely cause | First action |
|---|---|---|
| `ValueError: invalid literal for int()` | Text that is not a number was converted | Catch `ValueError`, and ask again or report |
| A script hangs in a scheduled job | It is waiting in `input()` | Use arguments or files instead of prompts |
| Output is missing in a log file | Buffering | Use `flush=True`, or `python3 -u` |

{{< part "impact" "What you can do now" >}}

- Read and convert input safely, and handle values that are not valid.
- Format output precisely with f-strings, and use `stdout` and `stderr` correctly.
- Explain why real tools use arguments and streams, not prompts.

{{< callout type="exercise" title="Exercise: Validate a quantity" >}}
Write `read_quantity(prompt, source)` that reads from a file-like `source` (use `io.StringIO` in tests). It asks until the text is a whole number from 1 to 100, and returns that integer. Return the number of attempts together with the value, as a tuple. Use `source.readline()` and raise `EOFError` if the input ends before a valid value.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import io

def read_quantity(prompt: str, source) -> tuple[int, int]:
    attempts = 0
    while True:
        line = source.readline()
        if line == "":
            raise EOFError("input ended")
        attempts += 1
        text = line.strip()
        if text.isdigit() and 1 <= int(text) <= 100:
            return int(text), attempts

assert read_quantity("Qty: ", io.StringIO("5\n")) == (5, 1)
assert read_quantity("Qty: ", io.StringIO("abc\n0\n101\n-3\n42\n")) == (42, 5)
try:
    read_quantity("Qty: ", io.StringIO("abc\n"))
except EOFError:
    print("EOF handled")
else:
    raise AssertionError("expected EOFError")
```

</details>

{{< quiz id="py6" q="What type does input() always return?" options="str, a string|int|It depends on what the user types" answer="0" explain="input returns text. You must convert it yourself, for example with int()." >}}

**Further reading**

- [Python Tutorial: Input and output](https://docs.python.org/3/tutorial/inputoutput.html)
- [Python Library: print](https://docs.python.org/3/library/functions.html#print)
- [Format String Syntax](https://docs.python.org/3/library/string.html#format-string-syntax)
