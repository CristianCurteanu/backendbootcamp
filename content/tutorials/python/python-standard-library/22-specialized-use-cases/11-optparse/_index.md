---
title: 'Parser for command line options (legacy)'
description: 'optparse is the older command-line parser. Read code that uses OptionParser, see its limits and move it to argparse with a comparison table.'
linkTitle: 'Parser for command line options (legacy)'
weight: 11
---

{{< part "concept" "Why you still meet optparse" >}}

**optparse** was Python's command-line parser before `argparse` (Python 2.7 and 3.2). It is **not removed**, but it is **soft-deprecated**: it gets no new features, and the documentation recommends `argparse`. A lot of old scripts still use it, so you should be able to read it and port it.

{{< part "code" "Parse options with OptionParser" >}}

```python {output=auto}
from optparse import OptionParser

parser = OptionParser(usage="usage: %prog [options] FILE", version="%prog 1.0")
parser.add_option("-v", "--verbose", action="store_true", dest="verbose", default=False, help="print more")
parser.add_option("-p", "--port", type="int", dest="port", default=8000, help="port number")
parser.add_option("-m", "--mode", choices=["dev", "prod"], dest="mode", default="dev")

options, args = parser.parse_args(["-v", "--port", "9000", "data.csv"])
print(options.verbose, options.port, options.mode)
print(args)
```

```text {filename="Output"}
True 9000 dev
['data.csv']
```

- `add_option(...)` defines an option. `dest` is the attribute name on the result.
- `parse_args(list)` returns `(options, args)`: parsed options, and the remaining **positional** arguments.
- With no list, it reads `sys.argv[1:]`.

{{< part "ops" "Pitfalls and checks" >}}

- `optparse` has **no subcommands** and no automatic positional-argument checks. You must check `len(args)` yourself.
- Do not start new code with it. Move old code to `argparse`.

| `optparse` | `argparse` |
|---|---|
| `OptionParser(usage=...)` | `ArgumentParser(usage=...)` |
| `add_option("-p", "--port", type="int")` | `add_argument("-p", "--port", type=int)` |
| `action="store_true"` | `action="store_true"` |
| `dest="port"` | `dest="port"` (default is the long name) |
| `(options, args) = parser.parse_args()` | `args = parser.parse_args()` |
| No positional arguments | `add_argument("file")` |
| No subcommands | `add_subparsers()` |

The same parser with `argparse`:

```python {output=auto}
import argparse

parser = argparse.ArgumentParser(usage="%(prog)s [options] FILE")
parser.add_argument("file")
parser.add_argument("-v", "--verbose", action="store_true")
parser.add_argument("-p", "--port", type=int, default=8000)
parser.add_argument("-m", "--mode", choices=["dev", "prod"], default="dev")

args = parser.parse_args(["-v", "--port", "9000", "data.csv"])
print(args.verbose, args.port, args.mode, args.file)
```

```text {filename="Output"}
True 9000 dev data.csv
```

{{< part "impact" "What you can do now" >}}

- Read code that uses `OptionParser`.
- Port options to `argparse` using the table.
- Gain positional arguments and subcommands in the port.

{{< quiz id="opt1" q="What does optparse.parse_args return?" options="(options, args)|A dict|A list" answer="1" explain="It returns the parsed options and the remaining positional arguments." >}}
