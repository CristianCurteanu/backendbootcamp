---
title: 'Simple lexical analysis'
description: 'Split and quote shell-like text safely with shlex. Parse command lines with quotes, build safe commands for subprocess and write simple config parsers.'
linkTitle: 'Simple lexical analysis'
weight: 3
---

{{< part "concept" "Why shlex" >}}

Splitting a command line with `text.split()` breaks on quotes: `say "hello world"` has **two** words, not three. **shlex** splits text like a Unix shell does. It also **quotes** values so that they are safe to put in a shell command.

Two jobs: parse user-written command lines, and build commands safely.

{{< part "code" "Split, join and quote" >}}

```python {output=auto}
import shlex

line = 'deploy --name "my app" --tag=v1.2 \'single quoted\''
parts = shlex.split(line)
print(parts)
print(line.split())

print(shlex.join(["echo", "hello world", "a;b"]))
print(shlex.quote("file name; rm -rf /"))

lexer = shlex.shlex("key = 'a value' # comment", posix=True)
lexer.whitespace_split = True
lexer.commenters = "#"
print(list(lexer))
```

```text {filename="Output"}
['deploy', '--name', 'my app', '--tag=v1.2', 'single quoted']
['deploy', '--name', '"my', 'app"', '--tag=v1.2', "'single", "quoted'"]
echo 'hello world' 'a;b'
'file name; rm -rf /'
['key', '=', 'a value']
```

- `shlex.split(text)` returns a list of words, with quotes removed.
- `shlex.quote(value)` makes one value safe for a shell. `shlex.join(list)` does it for a whole command.
- `shlex.shlex(...)` is a lexer for custom small languages. `commenters` sets the comment character.

{{< part "ops" "Pitfalls and checks" >}}

{{< callout type="danger" title="Security" >}}
`shlex.quote` protects values **only for POSIX shells** (`sh`, `bash`). It is not correct for Windows `cmd.exe` or PowerShell. The safest way to run a program is **no shell at all**: `subprocess.run(["tool", value])` with a list.
{{< /callout >}}

- `shlex.split` raises `ValueError: No closing quotation` when a quote is not closed. Catch it for user input.
- `shlex.split(..., comments=True)` also removes `# comments`. By default, `#` is kept.
- On Windows, use `shlex.split(line, posix=False)` as a start, but rules differ. Test on the target system.

```python {output=auto}
import shlex

try:
    shlex.split('say "unfinished')
except ValueError as error:
    print("ValueError:", error)
```

```text {filename="Output"}
ValueError: No closing quotation
```

{{< part "impact" "What you can do now" >}}

- Split command lines with quotes correctly.
- Build safe shell strings with `quote` and `join`.
- Prefer subprocess with a list over shell strings.

{{< quiz id="shl1" q="What does shlex.split give for: say 'a b' ?" options="['say', 'a b']|['say', 'a', 'b']|['say a b']" answer="1" explain="Quotes keep `a b` together as one word." >}}
