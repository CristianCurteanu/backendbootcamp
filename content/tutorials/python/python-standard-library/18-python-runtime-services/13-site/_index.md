---
title: 'Site-specific configuration hook'
description: 'Learn how site sets up the import path at start-up. Find site-packages, use .pth files and the user site, and fix path problems with -S and -I.'
linkTitle: 'Site-specific configuration hook'
weight: 13
---

{{< part "concept" "Why site" >}}

When Python starts, it automatically imports **site**. This module builds `sys.path`: it adds the **site-packages** folder (where pip installs packages), the user's own packages folder, and any folders listed in `.pth` files. If an import fails with `ModuleNotFoundError`, the reason is often here.

{{< part "code" "Paths and .pth files" >}}

```python {output=auto}
import site
import sys
import tempfile
from pathlib import Path

print(isinstance(site.getsitepackages(), list), isinstance(site.USER_SITE, (str, type(None))))
print("site-packages in path:", any("site-packages" in p or "dist-packages" in p for p in sys.path))

with tempfile.TemporaryDirectory() as folder:
    extra = Path(folder, "extra_libs")
    extra.mkdir()
    Path(folder, "demo.pth").write_text(str(extra) + "\n", encoding="utf-8")

    print("before:", str(extra) in sys.path)
    site.addsitedir(folder)
    print("after: ", str(extra) in sys.path)
```

```text {filename="Output"}
True True
site-packages in path: True
before: False
after:  True
```

- `site.getsitepackages()` lists the global package folders. `site.getusersitepackages()` gives the per-user folder (`pip install --user`).
- A `.pth` file in a site folder lists **more folders to add** to `sys.path`, one per line. Editable installs use this.
- `site.addsitedir(path)` adds a folder **and** reads its `.pth` files.

{{< part "ops" "Pitfalls and checks" >}}

- **Virtual environments** have their own `site-packages`. If a package is "installed but not found", check which Python runs: `print(sys.executable)`.
- Start Python with `-S` to skip `site` (no site-packages), or with `-I` for **isolated mode** (ignores environment variables and the user site). Use `-I` in scripts that must run the same everywhere.
- Lines in a `.pth` file that start with `import` are **executed** at start-up. This is powerful and risky. Do not install packages you do not trust.
- A file named like a standard module (`random.py`, `json.py`) in your project folder hides the real module. Rename it.
- `usercustomize.py` and `sitecustomize.py` run at start-up. Use them only for administration tasks.

| Symptom | Likely cause | First action |
|---|---|---|
| Installed package not found | pip and Python are different installs | `python -m pip`, print `sys.executable` |
| Wrong version imported | Another folder earlier in `sys.path` | Print `module.__file__` |

{{< part "impact" "What you can do now" >}}

- Explain how `sys.path` is built at start-up.
- Use `.pth` files and `addsitedir`.
- Debug "installed but not found" problems.

{{< quiz id="site1" q="What does a .pth file contain?" options="Folders to add to sys.path|Passwords|Python bytecode" answer="1" explain="Each line names a folder that `site` adds to the import path." >}}
