---
title: 'Tk themed widgets'
description: 'Use tkinter.ttk themed widgets for a native look. Build a form with Combobox, Treeview and Progressbar and switch themes.'
linkTitle: 'Tk themed widgets'
weight: 2
---

{{< part "concept" "Why ttk" >}}

Classic Tk widgets look old. **tkinter.ttk** adds **themed** widgets that use the look of your operating system. It also adds widgets that Tk did not have: **Combobox** (drop-down list), **Treeview** (table and tree), **Notebook** (tabs) and **Progressbar**.

Use `ttk` for new tools. Use plain `tkinter` only for things `ttk` does not have (for example `Canvas`, `Text`).

{{< part "code" "A table with a drop-down filter" >}}

This code opens a window, so it is not run here.

```python {norun=true}
import tkinter as tk
from tkinter import ttk

ROWS = [("api", "running", 3), ("worker", "stopped", 0), ("scheduler", "running", 1)]

root = tk.Tk()
root.title("Services")

filter_box = ttk.Combobox(root, values=["all", "running", "stopped"], state="readonly")
filter_box.set("all")
filter_box.pack(fill="x", padx=8, pady=8)

table = ttk.Treeview(root, columns=("name", "state", "count"), show="headings", height=5)
for column, title in (("name", "Service"), ("state", "State"), ("count", "Instances")):
    table.heading(column, text=title)
    table.column(column, width=110)
table.pack(fill="both", expand=True, padx=8)

def refresh(event: object = None) -> None:
    table.delete(*table.get_children())
    chosen = filter_box.get()
    for name, state, count in ROWS:
        if chosen in ("all", state):
            table.insert("", "end", values=(name, state, count))

filter_box.bind("<<ComboboxSelected>>", refresh)
refresh()

bar = ttk.Progressbar(root, mode="determinate", maximum=100, value=40)
bar.pack(fill="x", padx=8, pady=8)

style = ttk.Style()
print(style.theme_names())         # the themes available on this system
root.mainloop()
```

- `Combobox(values=[...], state="readonly")` is a drop-down that does not allow free typing.
- `Treeview` shows rows and columns. `insert("", "end", values=(...))` adds a row.
- `<<ComboboxSelected>>` is the event sent when the user picks a value.
- `ttk.Style().theme_use("clam")` changes the theme.

{{< part "ops" "Pitfalls and checks" >}}

- Many options (`bg`, `fg`) from classic widgets do **not** exist in ttk. Colors and fonts are set through **styles**: `style.configure("TButton", padding=6)`.
- `Treeview` stores values as **text**. Convert numbers when you read them back.
- Update widgets only from the **main thread**. For background work, put results in a `queue.Queue` and read it with `root.after(100, poll)`.
- `ttk` widgets do not have a `text=` change for state: use `widget.state(["disabled"])` or `widget.configure(state="disabled")`.
- Same display and install rules as `tkinter`: the code needs a screen and Tk installed.

{{< part "impact" "What you can do now" >}}

- Build forms and tables with ttk widgets.
- React to selection events.
- Use styles instead of widget color options.

{{< quiz id="ttk1" q="Which ttk widget shows a table?" options="Treeview|Listbox|Combobox" answer="1" explain="`ttk.Treeview` displays rows and columns." >}}
