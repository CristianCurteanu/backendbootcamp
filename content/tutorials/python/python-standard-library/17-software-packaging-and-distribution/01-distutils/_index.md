---
title: 'Building and installing Python modules'
description: 'distutils was removed in Python 3.12. Package your project with pyproject.toml and setuptools instead, and build wheels with python -m build.'
linkTitle: 'Building and installing Python modules'
weight: 1
---

{{< part "concept" "Removed in Python 3.12" >}}

{{< callout type="warning" title="Removed module" >}}
`distutils` was **deprecated in Python 3.10 and removed in Python 3.12**. A `setup.py` that does `from distutils.core import setup` fails on 3.12 with `ModuleNotFoundError`. Packaging is now done with **`pyproject.toml`** and a build backend such as **setuptools**.
{{< /callout >}}

Packaging means: turn your code into a **wheel** (`.whl`) or source file (`.tar.gz`) that others can install with `pip`.

{{< part "code" "A modern package" >}}

A minimal `pyproject.toml`:

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "bootcamp-demo"
version = "0.1.0"
description = "A small demo package"
requires-python = ">=3.11"
dependencies = ["requests>=2.31"]

[project.scripts]
demo = "bootcamp_demo.cli:main"
```

Check the file with the standard library (Python 3.11+):

```python {output=auto}
import tomllib

text = """
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "bootcamp-demo"
version = "0.1.0"
requires-python = ">=3.11"
"""
config = tomllib.loads(text)
print(config["project"]["name"], config["project"]["version"])
print(config["build-system"]["build-backend"])
```

```text {filename="Output"}
bootcamp-demo 0.1.0
setuptools.build_meta
```

Build and install (not run here):

```bash
python -m pip install build
python -m build                 # creates dist/*.whl and dist/*.tar.gz
python -m pip install dist/bootcamp_demo-0.1.0-py3-none-any.whl
```

- `[build-system]` tells pip which tool builds the package.
- `[project]` holds the name, version and dependencies. This replaces the arguments of `setup()`.
- `[project.scripts]` creates a command-line command.

{{< part "ops" "Pitfalls and checks" >}}

- Old code that imports `distutils` can often change to `from setuptools import setup`, but moving to `pyproject.toml` is the better fix.
- Always build in a **clean virtual environment** and test the wheel by installing it somewhere else.
- Pin lower bounds for dependencies (`>=`), not exact versions, in libraries. Applications can pin exact versions in a lock file.
- Other build backends are also fine: `hatchling`, `flit-core`, `poetry-core`.

| Old (`distutils`) | New |
|---|---|
| `setup.py` with `setup(...)` | `pyproject.toml` |
| `python setup.py install` | `python -m pip install .` |
| `python setup.py sdist` | `python -m build` |

{{< part "impact" "What you can do now" >}}

- Explain why `distutils` code fails on Python 3.12.
- Write a basic `pyproject.toml`.
- Build and install a wheel.

{{< quiz id="dis1" q="Which file replaces setup.py in modern projects?" options="pyproject.toml|requirements.txt|MANIFEST.in" answer="1" explain="`pyproject.toml` describes the build system and project metadata." >}}
