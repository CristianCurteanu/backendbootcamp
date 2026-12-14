---
title: 'Access the import internals (legacy)'
description: 'imp was removed in Python 3.12. Replace load_source, find_module and reload with importlib, and import a module from a file path safely.'
linkTitle: 'Access the import internals (legacy)'
weight: 12
---

{{< part "concept" "Removed in Python 3.12" >}}

{{< callout type="warning" title="Removed module" >}}
`imp` was **deprecated in Python 3.4 and removed in Python 3.12**. It gave access to the import system: loading a module from a path, finding a module, reloading. On Python 3.12 and newer, `import imp` raises `ModuleNotFoundError`. Use **importlib**.
{{< /callout >}}

{{< part "code" "The importlib replacements" >}}

```python {output=auto}
import importlib
import importlib.util
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True      # no .pyc files: avoids a stale-cache surprise in this demo

def load_module_from_path(name: str, path: Path):
    """The replacement for imp.load_source(name, path)."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

with tempfile.TemporaryDirectory() as folder:
    plugin = Path(folder, "my_plugin.py")
    plugin.write_text("VERSION = 1\n\ndef run():\n    return 'plugin v' + str(VERSION)\n", encoding="utf-8")

    module = load_module_from_path("my_plugin", plugin)
    print(module.run())

    plugin.write_text("VERSION = 2\n\ndef run():\n    return 'plugin v' + str(VERSION)\n", encoding="utf-8")
    module = load_module_from_path("my_plugin", plugin)
    print(module.run())

print(importlib.import_module("json").dumps({"ok": True}))
print(importlib.util.find_spec("json") is not None, importlib.util.find_spec("no_such_module_xyz"))
```

```text {filename="Output"}
plugin v1
plugin v2
{"ok": true}
True None
```

| Old (`imp`) | New (`importlib`) |
|---|---|
| `imp.load_source(name, path)` | `spec_from_file_location` + `module_from_spec` + `exec_module` |
| `imp.find_module(name)` | `importlib.util.find_spec(name)` |
| `imp.reload(module)` | `importlib.reload(module)` |
| `__import__(name)` / `imp.load_module` | `importlib.import_module(name)` |

- `import_module("package.module")` imports by a **name** you build at run time. It is the right tool for plug-in systems.
- `find_spec(name)` checks if a module exists **without importing it**.

{{< part "ops" "Pitfalls and checks" >}}

{{< callout type="danger" title="Security" >}}
Loading a module **runs its code**. Never load a file from a path that a user can influence, and never from a folder that other users can write to.
{{< /callout >}}

- Register the module in `sys.modules` **before** `exec_module`, so imports inside the module can find it.
- `importlib.reload(module)` re-runs the module but keeps old references to **old objects** (for example classes you imported earlier). Restart the process for a clean state in production.
- Python caches compiled code in `__pycache__` and checks the **source file's time and size**. If you rewrite a file within the same second and the size stays the same, the old compiled code can be used. This can happen in tests that generate files. Set `sys.dont_write_bytecode = True` for such tests, as the example does.
- Call `importlib.invalidate_caches()` after you create **new files** in a folder that is already on `sys.path`, so the finder sees them.
- Use a unique module name per plug-in to avoid clashes in `sys.modules`.

{{< part "impact" "What you can do now" >}}

- Replace `imp.load_source`, `find_module` and `reload` with `importlib`.
- Load a plug-in from a path and reload it.
- Understand the security risk of dynamic imports.

{{< quiz id="imp1" q="Which function imports a module by a name string?" options="importlib.import_module|imp.load|importlib.find" answer="1" explain="`importlib.import_module(name)` is the standard way." >}}
