---
title: "Install External Packages"
linkTitle: "Install External Packages"
description: "Learn how pip installs third-party packages, how to declare and pin dependencies, and how to choose and check packages to keep your supply chain safe."
weight: 4
---

{{< part "concept" "Why external packages" >}}

The standard library does a lot, but not everything. Other developers publish packages for web frameworks, database drivers, data analysis, and much more, on the **Python Package Index (PyPI)**. **`pip`** is the tool that downloads a package and its **dependencies** (the packages that it needs) and installs them into the current Python environment.

The basic commands:
- `python3 -m pip install requests` installs the latest version. `python3 -m pip install "requests==2.32.3"` installs an exact version, and `"requests>=2.31,<3"` a range.
- `python3 -m pip list` shows what is installed, and `pip show requests` shows details.
- `python3 -m pip uninstall requests` removes it.
- `python3 -m pip install -r requirements.txt` installs everything that a file lists.

Always write **`python3 -m pip`** (and not plain `pip`): it uses the pip of the **same Python** that you will run your code with. Install into a **virtual environment** (next lesson), never into the system Python.

A **requirements file** lists the packages of your project. **Pinning** (exact versions, `package==1.2.3`) makes installs **repeatable**: the same versions today, on a colleague's machine and on the server.

{{< part "code" "Commands, and reading a requirements file" >}}

These commands are for your terminal. They are shown, but not run here.

```bash {norun=true}
python3 -m venv .venv                          # an isolated environment (next lesson)
source .venv/bin/activate                      # on Windows: .venv\Scripts\activate
python3 -m pip install requests                # install
python3 -m pip install "requests==2.32.3"      # an exact version
python3 -m pip freeze > requirements.txt       # save the installed versions
python3 -m pip install -r requirements.txt     # install them again somewhere else
python3 -m pip install --upgrade requests
python3 -m pip check                           # are the installed packages compatible?
```

A requirements file is plain text. This code reads one and tells you which lines are pinned. Python can also tell you what is installed with `importlib.metadata`.

```python {output=auto}
from importlib import metadata

requirements = """\
# web
requests==2.32.3
flask>=3.0,<4
pytest          # not pinned
-r other.txt
"""

for raw in requirements.splitlines():
    line = raw.split("#", 1)[0].strip()
    if not line or line.startswith("-"):
        continue
    for marker in ("==", ">=", "<=", "~=", "<", ">"):
        if marker in line:
            name = line.split(marker, 1)[0]
            break
    else:
        name = line
    print(f"{name:10} pinned exactly: {'==' in line}")

try:
    metadata.version("package-that-is-not-installed")
except metadata.PackageNotFoundError as error:
    print("PackageNotFoundError:", error)

installed = {dist.metadata["Name"] for dist in metadata.distributions()}
print("importlib.metadata can list installed packages:", isinstance(installed, set))
```

```text {filename="Output"}
requests   pinned exactly: True
flask      pinned exactly: False
pytest     pinned exactly: False
PackageNotFoundError: No package metadata was found for package-that-is-not-installed
importlib.metadata can list installed packages: True
```

{{< part "ops" "Installing packages safely" >}}

- **Use a virtual environment for every project,** so that projects do not break each other, and the system Python stays clean. Never use `sudo pip install`.
- **Pin your dependencies.** Without pins, a new release of any package can break your build tomorrow. Keep two levels: the packages you chose (**direct**), and a fully pinned list of everything installed (**locked**), made with tools such as `pip-tools`, `uv`, `poetry` or `pip freeze`.
- **Packages run code,** at install time and at import time. A malicious or typo-squatted package (`reqeusts` instead of `requests`) can steal secrets. Check the exact name, the project page, the number of releases and downloads, and the maintainers before you add a dependency.
- **Verify what you install.** Use `pip install --require-hashes` with hashes in the requirements for production, and scan dependencies for known vulnerabilities (`pip-audit`).
- **Fewer dependencies is better.** Each one is code to update and trust. Remove the ones that you do not use.
- **Keep updating.** Old versions collect security problems. Update on a schedule, run the tests, and read the change notes for major versions.
- **Private indexes and tokens.** If you install from a private index, keep the token in a secret store, never in the requirements file or in Git.
- **Match Python versions.** Packages declare which Python versions they support. An error such as `No matching distribution found` often means that your Python is too old or too new for the package.

| Symptom | Likely cause | First action |
|---|---|---|
| `ModuleNotFoundError` after `pip install` | pip and python are from different environments | Use `python3 -m pip install ...`, check `sys.executable` |
| `externally-managed-environment` error | The system Python protects itself | Create a virtual environment |
| `No matching distribution found` | A wrong name, or an unsupported Python version | Check the spelling and the supported versions |
| A build works today and fails next week | Unpinned dependencies | Pin the versions |

{{< part "impact" "What you can do now" >}}

- Install, upgrade and remove packages, and save and restore dependencies.
- Explain pinning, and why `python3 -m pip` and virtual environments matter.
- Judge a dependency before you add it, and know the main supply-chain risks.

{{< callout type="exercise" title="Exercise: Parse a requirements file" >}}
Write `parse_requirements(text)` that returns a list of `(name, specifier)` tuples. Ignore blank lines, comments (also after a `#` on the same line) and option lines that start with `-`. The specifier is the text after the name, for example `==2.32.3` or `>=3.0,<4`, and it is an empty string if there is none. Then write `unpinned(requirements)` that returns the names that do not use `==`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import re

def parse_requirements(text: str) -> list[tuple[str, str]]:
    result = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(.*)$", line)
        if match:
            result.append((match.group(1), match.group(2).replace(" ", "")))
    return result

def unpinned(requirements: list[tuple[str, str]]) -> list[str]:
    return [name for name, spec in requirements if not spec.startswith("==")]

text = "# web\nrequests==2.32.3\nflask >= 3.0, < 4\n\npytest  # tests\n-r other.txt\n"
parsed = parse_requirements(text)
assert parsed == [("requests", "==2.32.3"), ("flask", ">=3.0,<4"), ("pytest", "")]
assert unpinned(parsed) == ["flask", "pytest"]
assert parse_requirements("") == [] and unpinned([]) == []
print(parsed)
```

</details>

{{< quiz id="pip1" q="Why write python3 -m pip and not only pip?" options="It makes sure that pip belongs to the same Python that will run your code|It is faster|pip does not exist" answer="0" explain="The pip command may belong to a different Python. python3 -m pip always matches the interpreter." >}}

**Further reading**

- [pip documentation](https://pip.pypa.io/en/stable/)
- [Python Package Index (PyPI)](https://pypi.org/)
- [Python Packaging User Guide: Requirements files](https://pip.pypa.io/en/stable/reference/requirements-file-format/)
