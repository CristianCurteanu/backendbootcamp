---
title: 'Extension widgets for Tk'
description: 'tkinter.tix was removed in Python 3.13. Use tkinter.ttk widgets and custom frames instead, with a replacement table for the old tix widgets.'
linkTitle: 'Extension widgets for Tk'
weight: 3
---

{{< part "concept" "Removed in Python 3.13" >}}

{{< callout type="warning" title="Removed module" >}}
`tkinter.tix` was **deprecated in Python 3.6 and removed in Python 3.13**. `from tkinter import tix` raises an `ImportError` on new versions. Tix needed a separate Tcl package that was no longer maintained. Use `tkinter.ttk`.
{{< /callout >}}

Tix added extra widgets on top of Tk, such as `ComboBox`, `NoteBook`, `Balloon` and `ScrolledWindow`. Today `ttk` has replacements for the most important ones.

{{< part "code" "Replace the common widgets" >}}

This code opens a window, so it is not run here.

```python {norun=true}
import tkinter as tk
from tkinter import ttk

root = tk.Tk()

notebook = ttk.Notebook(root)                 # tix.NoteBook
tab_one = ttk.Frame(notebook)
tab_two = ttk.Frame(notebook)
notebook.add(tab_one, text="Settings")
notebook.add(tab_two, text="Logs")
notebook.pack(fill="both", expand=True)

combo = ttk.Combobox(tab_one, values=["dev", "prod"])    # tix.ComboBox
combo.pack(padx=10, pady=10)

root.mainloop()
```

| Old `tix` widget | Replacement |
|---|---|
| `tix.ComboBox` | `ttk.Combobox` |
| `tix.NoteBook` | `ttk.Notebook` |
| `tix.Tree`, `tix.HList` | `ttk.Treeview` |
| `tix.ScrolledText` | `tkinter.scrolledtext.ScrolledText` |
| `tix.Balloon` | A small `Toplevel` tooltip, or a third-party tooltip package |
| `tix.Meter` | `ttk.Progressbar` |

Check the version rule without opening a window:

```python {output=auto}
import sys

removed = sys.version_info >= (3, 13)
print("Python", ".".join(map(str, sys.version_info[:2])), "- tkinter.tix is removed:", removed)
```

```text {filename="Output"}
Python 3.12 - tkinter.tix is removed: False
```

{{< part "ops" "Pitfalls and checks" >}}

- Old code that fails with `ImportError: cannot import name 'tix'` or `No module named 'tkinter.tix'` is using a removed module. Port it with the table above.
- Do not pin an old Python only for `tix`. Porting a small tool takes less time than maintaining an old interpreter.
- `ttk` widgets use styles instead of direct options. Read the `ttk` lesson before you port.
- Test the tool on every operating system you support. Themes differ.

{{< part "impact" "What you can do now" >}}

- Recognize `tix` code and why it fails on Python 3.13.
- Replace each `tix` widget with a `ttk` or `tkinter` equivalent.
- Check for a module without importing it.

{{< quiz id="tix1" q="Which module replaces tix.NoteBook?" options="ttk.Notebook|tkinter.Tabs|tix.Tabs" answer="1" explain="`ttk.Notebook` provides tabbed pages." >}}
