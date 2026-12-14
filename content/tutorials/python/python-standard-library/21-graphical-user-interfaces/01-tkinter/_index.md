---
title: 'Python interface to Tcl/Tk'
description: 'Build desktop windows with tkinter, Python''s built-in GUI toolkit. Create widgets, handle button clicks and use grid layout, with install tips.'
linkTitle: 'Python interface to Tcl/Tk'
weight: 1
---

{{< part "concept" "Why tkinter" >}}

**tkinter** is Python's standard toolkit for desktop windows: buttons, text fields, menus. It is a thin layer over **Tk** and works on Windows, macOS and Linux. For backend engineers it is useful for **small internal tools**: a deploy helper, a log viewer, a data-entry form.

For anything customer-facing, build a web interface. A GUI needs a screen, so it cannot run on a server.

{{< part "code" "A window with a form" >}}

This code opens a window, so it is not run here.

```python {norun=true}
import tkinter as tk
from tkinter import messagebox

def greet() -> None:
    name = entry.get().strip()
    if not name:
        messagebox.showwarning("Missing name", "Please type your name.")
        return
    result.config(text=f"Hello, {name}!")

root = tk.Tk()
root.title("Greeter")
root.geometry("320x160")

tk.Label(root, text="Your name:").grid(row=0, column=0, padx=8, pady=8, sticky="e")
entry = tk.Entry(root, width=22)
entry.grid(row=0, column=1, padx=8, pady=8)
entry.focus()

tk.Button(root, text="Greet", command=greet).grid(row=1, column=0, columnspan=2, pady=4)
result = tk.Label(root, text="")
result.grid(row=2, column=0, columnspan=2, pady=8)

root.bind("<Return>", lambda event: greet())
root.mainloop()               # start the event loop
```

- `tk.Tk()` is the main window. `mainloop()` waits for clicks and keys. Code after it runs **when the window closes**.
- **Widgets** (`Label`, `Entry`, `Button`) are placed with a layout manager: `grid`, `pack` or `place`. Do not mix `grid` and `pack` in one container.
- `command=function` runs when the button is clicked. Pass the function, **without** `()`.
- `bind("<Return>", handler)` connects a key press to a function.

{{< part "ops" "Pitfalls and checks" >}}

- `ModuleNotFoundError: No module named 'tkinter'`: install Tk. On Debian and Ubuntu: `sudo apt install python3-tk`. On Windows and macOS installers, Tk is normally included.
- **Do not block the window.** A slow task inside a click handler freezes the whole window. Run it in a thread and send results back with `root.after(...)`. Only the main thread should change widgets.
- `TclError: no display name` means there is no screen (SSH, container, CI). Run on a desktop, or use a virtual display (Xvfb) for automated tests.
- Create **one** `Tk()` object per program. Use `Toplevel` for extra windows.
- Keep the logic (calculations, file access) in normal functions, and the window code thin. Then you can test the logic without a GUI.

| Symptom | Likely cause | First action |
|---|---|---|
| Window freezes during a task | Slow work in the event loop | Use a thread and `after()` |
| Button runs at start | Wrote `command=greet()` | Write `command=greet` |

{{< part "impact" "What you can do now" >}}

- Create a window with labels, fields and buttons.
- Use `grid` layout and event handlers.
- Avoid freezing the interface.

{{< quiz id="tk1" q="What does root.mainloop() do?" options="Starts the event loop and waits for events|Closes the window|Creates the window" answer="1" explain="The program handles clicks and keys until the window closes." >}}
