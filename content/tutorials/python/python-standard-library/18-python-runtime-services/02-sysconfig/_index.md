---
title: Provide access to Python's configuration information'
description: 'Read how Python was built and where it installs files with sysconfig. Get install paths, scheme names and build variables for tools and diagnostics.'
linkTitle: Provide access to Python's configuration information'
weight: 2
---

{{< part "concept" "Why sysconfig" >}}

Where does this Python install packages? Which compiler flags built it? **sysconfig** answers these questions. Build tools (pip, setuptools) use it to find the right folders. You can use it for diagnostics and for scripts that must find `site-packages` or the scripts folder.

{{< part "code" "Install paths and variables" >}}

```python {output=auto}
import sysconfig

paths = sysconfig.get_paths()
print(sorted(paths)[:4])
print("purelib" in paths, "scripts" in paths)
print(sysconfig.get_python_version() >= "3.11")
print(sysconfig.get_platform() != "")
print(type(sysconfig.get_config_var("EXT_SUFFIX")).__name__)
```

```text {filename="Output"}
['data', 'include', 'platinclude', 'platlib']
True True
True
True
str
```

- `get_paths()` returns a dictionary: `stdlib`, `purelib` (pure Python packages), `platlib` (compiled packages), `scripts`, `include`, `data`.
- `get_platform()` returns the platform name, for example `linux-x86_64`. Wheels use it.
- `get_config_var("EXT_SUFFIX")` is the file ending for compiled extensions.
- Print the whole dictionary on your own computer to see the real paths: `print(sysconfig.get_paths())`.

{{< part "ops" "Pitfalls and checks" >}}

- Paths depend on the **scheme**. A virtual environment gives different paths than the system Python. Print them **inside** the environment you care about.
- Some Linux distributions patch the scheme names (for example `posix_local` on Debian and Ubuntu).
- Config variables may be `None` on some platforms (Windows has few). Use `.get` patterns and test for `None`.
- To find the interpreter that runs your code, use `sys.executable`. `sysconfig` is for **configuration**.

| Need | Use |
|---|---|
| Where do packages install? | `sysconfig.get_paths()["purelib"]` |
| Which interpreter runs now? | `sys.executable` |
| Which Python version? | `sys.version_info` |

{{< part "impact" "What you can do now" >}}

- Find install folders for the current Python.
- Read build variables for diagnostics.
- Choose `sysconfig`, `sys` or `site` for the question you have.

{{< quiz id="sc2" q="Which key holds the folder for pure Python packages?" options="purelib|stdlib|scripts" answer="1" explain="`purelib` is where pure Python packages are installed." >}}
