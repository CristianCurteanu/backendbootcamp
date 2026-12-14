---
title: 'Creation of virtual environments'
description: 'Create isolated Python environments with venv. Keep each project''s packages separate, activate them and recreate them from a requirements file.'
linkTitle: 'Creation of virtual environments'
weight: 3
---

{{< part "concept" "Why virtual environments" >}}

Project A needs `requests 2.28`. Project B needs `requests 2.32`. If both install into the same Python, one breaks. A **virtual environment** is a private folder with its own Python and its own packages. Each project gets one.

Rule: **never install project packages into the system Python.**

{{< part "code" "Create and use an environment" >}}

From the terminal (not run here):

```bash
python -m venv .venv               # create the environment in .venv
source .venv/bin/activate          # Linux and macOS
.venv\Scripts\activate             # Windows
python -m pip install requests     # installs only into .venv
python -m pip freeze > requirements.txt
deactivate                         # leave the environment
```

The same from Python code, in a temporary folder:

```python {output=auto}
import tempfile
import venv
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    env_dir = Path(folder, ".venv")
    venv.create(env_dir, with_pip=False)

    config = (env_dir / "pyvenv.cfg").read_text(encoding="utf-8")
    keys = [line.split("=")[0].strip() for line in config.splitlines() if "=" in line]
    print(sorted(keys)[:3])
    print("has a Python:", any((env_dir / d).exists() for d in ("bin", "Scripts")))
```

```text {filename="Output"}
['command', 'executable', 'home']
has a Python: True
```

- `pyvenv.cfg` marks the folder as a virtual environment and records the base Python.
- `with_pip=True` (the default in the command line) installs pip. It needs `ensurepip`.
- You do not need to activate: `.venv/bin/python app.py` runs with the environment directly.

{{< part "ops" "Pitfalls and checks" >}}

- Add `.venv/` to `.gitignore`. Do not commit it. Commit `requirements.txt` or `pyproject.toml`.
- A venv is **tied to a Python version and a path**. Do not move or copy the folder. Recreate it.
- If `pip install` seems to change the wrong Python, check `which python` (or `where python`), and run `python -m pip`.
- In Docker or CI, create a venv or use `pip install --no-cache-dir -r requirements.txt` in a clean image.
- For faster, locked installs, tools such as `uv` or `pip-tools` build on this idea.

| Symptom | Likely cause | First action |
|---|---|---|
| Package is installed but import fails | Wrong interpreter | Print `sys.executable` |
| `venv` creation fails on Ubuntu | `python3-venv` missing | `sudo apt install python3-venv` |

{{< part "impact" "What you can do now" >}}

- Create, use and recreate environments.
- Keep dependencies per project.
- Know what to commit and what to ignore.

{{< quiz id="venv1" q="Should you commit the .venv folder to Git?" options="Yes|No, commit requirements instead|Only on Windows" answer="2" explain="The folder depends on your machine. Recreate it from the requirements file." >}}
