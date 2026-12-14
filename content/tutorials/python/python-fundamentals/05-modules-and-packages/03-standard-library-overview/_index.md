---
title: "Standard Library Overview"
linkTitle: "Standard Library Overview"
description: "Take a tour of the most useful Python standard library modules for files, data, dates, text, math and the system, with a tested example for each."
weight: 3
---

{{< part "concept" "Why know the standard library" >}}

Python is famous for **"batteries included"**: its standard library is a very large set of modules that install with Python itself. Before you look for a package on the internet, check if the standard library already does the job. A tool that is already installed is a tool with **no extra dependency to install, update or secure**.

A map of the modules you will use most often:
- **Data and structures:** `collections` (Counter, defaultdict, deque), `dataclasses`, `enum`, `itertools`, `functools`.
- **Files and paths:** `pathlib`, `shutil`, `tempfile`, `os`.
- **Formats:** `json`, `csv`, `configparser`, `tomllib` (read TOML).
- **Dates and numbers:** `datetime`, `zoneinfo`, `math`, `decimal`, `fractions`, `statistics`, `random`, `secrets`.
- **Text:** `re`, `string`, `textwrap`.
- **The system and the program:** `sys`, `os`, `subprocess`, `argparse`, `logging`, `time`.
- **Networking and the web:** `urllib`, `http`, `socket`, `email`, `smtplib`.
- **Quality:** `unittest`, `pdb`, `timeit`, `cProfile`.
- **Concurrency:** `threading`, `multiprocessing`, `asyncio`, `concurrent.futures`.

This lesson shows a short, working example of several of them. Each module has a full lesson in the **Python Standard Library** tutorial on this site.

{{< part "code" "A tour with real examples" >}}

```python {output=auto}
import json
import math
import re
import statistics
from collections import Counter, deque
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import PurePosixPath

print(math.floor(2.7), math.ceil(2.1), math.isclose(0.1 + 0.2, 0.3), round(math.hypot(3, 4)))
print(statistics.mean([2, 4, 6]), statistics.median([1, 9, 3]))
print(Decimal("0.1") + Decimal("0.2") == Decimal("0.3"))

today = date(2025, 3, 14)
print(today + timedelta(days=30), today.strftime("%A, %d %B %Y"))
moment = datetime(2025, 3, 14, 12, 0, tzinfo=timezone.utc)
print(moment.isoformat(), datetime.fromisoformat("2025-03-14T12:00:00+00:00") == moment)

record = {"user": "ada", "tags": ["a", "b"], "active": True}
text = json.dumps(record, sort_keys=True)
print(text, json.loads(text) == record)

print(re.findall(r"\d+", "order 66 and 7"), re.sub(r"\s+", " ", "a   b \n c"))
print(Counter("mississippi").most_common(2))

queue = deque([1, 2, 3], maxlen=3)
queue.append(4)
print(list(queue))

@dataclass
class Item:
    name: str
    price: float = 0.0

print(Item("pen", 1.5), PurePosixPath("/srv/app/data.csv").suffix)
```

```text {filename="Output"}
2 3 True 5
4 3
True
2025-04-13 Friday, 14 March 2025
2025-03-14T12:00:00+00:00 True
{"active": true, "tags": ["a", "b"], "user": "ada"} True
['66', '7'] a b c
[('i', 4), ('s', 4)]
[2, 3, 4]
Item(name='pen', price=1.5) .csv
```

These work on the system, the program and files:

```python {output=auto}
import argparse
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "notes.txt")
    path.write_text("one\ntwo\n", encoding="utf-8")
    print(path.read_text(encoding="utf-8").splitlines(), path.suffix, path.stat().st_size)
    print(sorted(p.name for p in Path(folder).glob("*.txt")))

parser = argparse.ArgumentParser(prog="tool")
parser.add_argument("name")
parser.add_argument("--times", type=int, default=1)
args = parser.parse_args(["Ada", "--times", "2"])
print(args.name, args.times)

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(levelname)s %(message)s")
logging.getLogger("demo").info("started")

start = time.perf_counter()
sum(range(10_000))
print("took less than a second:", time.perf_counter() - start < 1)
print(os.environ.get("DEFINITELY_NOT_SET", "default"), os.cpu_count() >= 1)
```

```text {filename="Output"}
['one', 'two'] .txt 8
['notes.txt']
Ada 2
INFO started
took less than a second: True
default True
```

{{< part "ops" "Using the standard library well" >}}

- **Try the standard library first.** Every extra package is code that you must update, review for security problems, and install in every environment. `urllib` and `json` are fine for simple jobs, and a package like `requests` or `httpx` is worth it when you need more.
- **Read the version notes.** Modules change over the years. New features have a "Added in version 3.x" note, and some modules are deprecated. Check the notes if your code must run on several Python versions.
- **Prefer the modern tool:** `pathlib` over `os.path`, `subprocess.run` over `os.system`, f-strings over `%`, `datetime` with time zones over naive datetimes, `secrets` over `random` for security.
- **Know the traps of a few modules:** `random` is not secure (use `secrets`), `pickle` can run code when loading untrusted data, `subprocess` with `shell=True` and user text allows command injection, and `datetime.now()` has no time zone.
- **Do not shadow standard modules** with your own file names.
- **Use `help()` and the documentation.** `help(str.split)` in a terminal, and the docs at docs.python.org, are the best way to learn what a module offers.

| Symptom | Likely cause | First action |
|---|---|---|
| `ModuleNotFoundError` for a standard module | The Python build lacks an optional part (for example `tkinter`), or a file shadows it | Check `module.__file__`, install the system package |
| A date is off by hours | A naive `datetime` and a time zone mismatch | Use time-zone-aware datetimes |
| A security scanner flags `random` | Used for tokens or passwords | Use `secrets` |

{{< part "impact" "What you can do now" >}}

- Name the standard library module for most common jobs, and see a working use of each.
- Choose between the standard library and a package, and avoid the known traps.
- Find the full lessons in the Python Standard Library tutorial.

{{< callout type="exercise" title="Exercise: Summarise a log with the standard library" >}}
Write `summarise(lines)` where each line looks like `2025-03-14T12:00:00 ERROR payment failed`. Return a dictionary with three keys: `"levels"` (a `Counter`-like dict of level counts), `"first"` and `"last"` (the first and last timestamps as `datetime` objects). Use `datetime.fromisoformat` and `collections.Counter`. An empty list gives `None` for the times and an empty `levels`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from collections import Counter
from datetime import datetime

def summarise(lines: list[str]) -> dict:
    stamps, levels = [], Counter()
    for line in lines:
        stamp, level, *_ = line.split(" ", 2)
        stamps.append(datetime.fromisoformat(stamp))
        levels[level] += 1
    return {
        "levels": dict(levels),
        "first": min(stamps) if stamps else None,
        "last": max(stamps) if stamps else None,
    }

lines = [
    "2025-03-14T12:00:05 ERROR payment failed",
    "2025-03-14T12:00:00 INFO started",
    "2025-03-14T12:01:00 ERROR timeout",
]
result = summarise(lines)
assert result["levels"] == {"ERROR": 2, "INFO": 1}
assert result["first"] == datetime(2025, 3, 14, 12, 0, 0)
assert result["last"] == datetime(2025, 3, 14, 12, 1, 0)
assert summarise([]) == {"levels": {}, "first": None, "last": None}
print(result["levels"], result["first"].isoformat())
```

</details>

{{< quiz id="std1" q="Why check the standard library before you install a package?" options="It is already installed, so there is nothing extra to update or secure|It is always faster|Packages are not allowed" answer="0" explain="Standard library modules ship with Python, so you add no new dependency to maintain." >}}

**Further reading**

- [The Python Standard Library](https://docs.python.org/3/library/index.html)
- [Python Module of the Week (archive)](https://pymotw.com/3/)
- [Backend Bootcamp: Python Standard Library tutorial](/python/python-standard-library/)
