---
title: "Virtual Environments"
linkTitle: "Virtual Environments"
description: "Learn how a virtual environment isolates the packages of each project, how to create and use one with venv, and how to keep environments reproducible."
weight: 5
---

{{< part "concept" "Why every project needs its own environment" >}}

Imagine two projects. One needs version 1 of a package, and the other needs version 2. If both install into the same Python, one of them breaks. And if you install into the system Python, you can break the tools of your operating system.

A **virtual environment** (venv) solves this. It is a **folder with its own copy (or link) of Python and its own `site-packages` folder**. Packages that you install while it is **active** go into that folder only. Every project gets its own, so versions never collide, and you can delete the folder and start again without any harm.

How it works:
- `python3 -m venv .venv` creates the environment in the folder `.venv`.
- **Activating** it (`source .venv/bin/activate`, or `.venv\Scripts\activate` on Windows) puts its `bin` folder first on your `PATH`, so `python` and `pip` now mean the environment's ones. You can also skip activation and run `.venv/bin/python` directly.
- The file `pyvenv.cfg` inside the folder records which base Python it came from.
- `deactivate` leaves it.

The environment is a **disposable build product**. What you keep in Git is the **list of requirements**, not the `.venv` folder.

Each project has its own environment, so versions do not clash.

```mermaid
flowchart LR
  P1["Project A"] --> V1[".venv A: requests 2.x"]
  P2["Project B"] --> V2[".venv B: requests 3.x"]
  V1 --> S["System Python"]
  V2 --> S
```

{{< part "code" "Create one and look inside" >}}

These commands are for your terminal:

```bash {norun=true}
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python3 -m pip install requests
python3 -m pip freeze > requirements.txt
deactivate
echo ".venv/" >> .gitignore      # never commit the environment itself
```

Python can create and inspect an environment too. This creates one in a temporary folder (without pip, to be quick), looks at its parts, and then asks its interpreter if it runs inside a virtual environment:

```python {output=auto}
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

def in_virtualenv() -> bool:
    return sys.prefix != sys.base_prefix

print("this process is in a virtual environment:", in_virtualenv())

with tempfile.TemporaryDirectory() as folder:
    venv.create(folder, with_pip=False)
    root = Path(folder)
    print(sorted(path.name for path in root.iterdir() if path.name in ("bin", "Scripts", "lib", "pyvenv.cfg")))
    config = (root / "pyvenv.cfg").read_text()
    print("pyvenv.cfg records the base Python:", "home =" in config)

    python = root / ("Scripts" if sys.platform == "win32" else "bin") / ("python.exe" if sys.platform == "win32" else "python")
    result = subprocess.run(
        [str(python), "-c", "import sys; print(sys.prefix != sys.base_prefix)"],
        capture_output=True, text=True,
    )
    print("the environment's python says it is in a venv:", result.stdout.strip())
```

```text {filename="Output"}
this process is in a virtual environment: False
['bin', 'lib', 'pyvenv.cfg']
pyvenv.cfg records the base Python: True
the environment's python says it is in a venv: True
```

- `sys.prefix` is the environment, and `sys.base_prefix` is the Python that it was made from. They differ inside a virtual environment. This is the standard test.

{{< part "ops" "Working with environments every day" >}}

- **One environment per project,** in a folder inside the project (`.venv`). Editors find it there, and you can delete it any time.
- **Do not commit `.venv`.** Add it to `.gitignore`. Commit `requirements.txt` (or `pyproject.toml` and a lock file) and recreate the environment from it.
- **Rebuild instead of repair.** If an environment becomes strange, delete the folder, create it again, and reinstall from the requirements. Repeatable builds are the goal.
- **Environments are not portable.** Do not copy a `.venv` to another machine or folder, because it contains absolute paths. Recreate it there.
- **In CI and containers** create the environment (or install into the image) from the locked requirements, so that test runs and production use the same versions.
- **Several Python versions:** create the environment with the interpreter that you want (`python3.12 -m venv .venv`). Tools like `pyenv` and `uv` manage versions for you.
- **Newer systems may refuse global installs** (`externally-managed-environment`, PEP 668). This is on purpose. Use a virtual environment.
- **Do not store secrets in the environment folder or in `requirements.txt`.** Use environment variables or a secrets manager.
- **Modern tools** (`uv`, `poetry`, `pipenv`, `hatch`) create and manage environments and lock files for you. They build on the same idea.

| Symptom | Likely cause | First action |
|---|---|---|
| Packages are not found after activation | The shell uses another Python (not activated) | Check `which python` and `sys.executable` |
| `pip` installs to the wrong place | `pip` is from another environment | Use `python -m pip` from the active environment |
| An environment copied to another machine fails | Absolute paths inside the environment | Recreate it from the requirements |
| `.venv` is in the Git history | It was committed by mistake | Remove it, and add it to `.gitignore` |

{{< part "impact" "What you can do now" >}}

- Create, activate and delete virtual environments, and explain what they isolate.
- Check from Python whether code runs inside an environment.
- Keep projects reproducible: requirements in Git, and the environment as a disposable folder.

{{< callout type="exercise" title="Exercise: Find the python of an environment" >}}
Write `venv_python(folder)` that returns the path of the Python executable inside the virtual environment `folder`, for the current operating system (`Scripts/python.exe` on Windows, `bin/python` elsewhere). Create an environment in a temporary folder with `venv.create(..., with_pip=False)`, call your function, check that the file exists, and run it with `subprocess` to confirm that it reports `True` for being inside a virtual environment.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

def venv_python(folder) -> Path:
    root = Path(folder)
    if sys.platform == "win32":
        return root / "Scripts" / "python.exe"
    return root / "bin" / "python"

with tempfile.TemporaryDirectory() as folder:
    venv.create(folder, with_pip=False)
    python = venv_python(folder)
    assert python.exists()
    result = subprocess.run(
        [str(python), "-c", "import sys; print(sys.prefix != sys.base_prefix)"],
        capture_output=True, text=True,
    )
    assert result.stdout.strip() == "True", result.stderr
    print("found:", python.name)
```

</details>

{{< quiz id="venv1" q="What should you commit to Git: the .venv folder or the requirements?" options="The requirements, because the environment can be recreated|The .venv folder|Both" answer="0" explain="Environments are disposable and not portable. The requirements file describes how to rebuild one." >}}

**Further reading**

- [Python Library: venv](https://docs.python.org/3/library/venv.html)
- [Python Tutorial: Virtual environments and packages](https://docs.python.org/3/tutorial/venv.html)
- [PEP 668: Marking Python base environments as externally managed](https://peps.python.org/pep-0668/)
