---
title: 'Manage executable Python zip archives'
description: 'Package a Python program as one runnable .pyz file with zipapp. Create an archive with a main entry point and run it with python.'
linkTitle: 'Manage executable Python zip archives'
weight: 4
---

{{< part "concept" "Why zipapp" >}}

Sometimes you want to give someone **one file** that runs: an internal tool, a script with a few modules, a build helper. **zipapp** packs a folder of Python code into a single `.pyz` archive. Python can run a zip file that contains a `__main__.py`.

Limits: it works only with **pure Python** code, and the target needs a compatible Python installed. For bigger distribution, use wheels or containers.

{{< part "code" "Build and run an archive" >}}

```python {output=auto}
import subprocess
import sys
import tempfile
import zipapp
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    source = Path(folder, "app")
    source.mkdir()
    (source / "greeter.py").write_text("def hello(name):\n    return f'Hello, {name}!'\n", encoding="utf-8")
    (source / "__main__.py").write_text("import sys\nfrom greeter import hello\nprint(hello(sys.argv[1]))\n", encoding="utf-8")

    target = Path(folder, "hello.pyz")
    zipapp.create_archive(source, target, interpreter="/usr/bin/env python3")

    result = subprocess.run([sys.executable, str(target), "Ana"], capture_output=True, text=True, timeout=20)
    print(result.stdout.strip(), result.returncode)
    print("single file:", target.is_file(), target.stat().st_size > 0)
```

```text {filename="Output"}
Hello, Ana! 0
single file: True True
```

- The folder needs a `__main__.py`. It is the entry point.
- `interpreter=` adds a first line (`#!`) so you can run `./hello.pyz` on Linux and macOS.
- From the terminal: `python -m zipapp app -o hello.pyz -m "package.module:function"`.
- Run it with `python hello.pyz`.

{{< part "ops" "Pitfalls and checks" >}}

- Dependencies must be **inside** the archive. Install them into the folder first: `python -m pip install -r requirements.txt --target app/`. Packages with compiled parts (C extensions) do not work from a zip.
- Code cannot read **data files** from inside the zip with normal file paths. Use `importlib.resources`.
- The archive is **not encrypted or hidden**. Anyone can unzip it and read the code.
- Test on the oldest Python version you support.

| Need | Use |
|---|---|
| One file, pure Python, internal use | `zipapp` |
| Install with pip, dependencies resolved | wheel |
| Everything included, any language | container image |

{{< part "impact" "What you can do now" >}}

- Pack a Python app into one runnable file.
- Add a shebang line for direct execution.
- Know the limits of zip packaging.

{{< quiz id="za1" q="Which file must the folder contain?" options="__main__.py|setup.py|run.py" answer="1" explain="Python starts the archive by running `__main__.py`." >}}
