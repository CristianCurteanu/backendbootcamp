---
title: 'Scrolled Text Widget'
description: 'Show long text with scrollbars using tkinter.scrolledtext. Build a read-only log viewer, append lines and keep the view at the end.'
linkTitle: 'Scrolled Text Widget'
weight: 4
---

{{< part "concept" "Why scrolledtext" >}}

The `Text` widget shows many lines, but a scrollbar needs extra code. **ScrolledText** is a `Text` widget **with a vertical scrollbar already attached**. It is perfect for **log viewers**, output windows and notes in small tools.

{{< part "code" "A read-only log window" >}}

This code opens a window, so it is not run here.

```python {norun=true}
import tkinter as tk
from datetime import datetime
from tkinter import scrolledtext

root = tk.Tk()
root.title("Log viewer")

log = scrolledtext.ScrolledText(root, width=70, height=15, wrap="word", state="disabled")
log.pack(fill="both", expand=True, padx=8, pady=8)

def append(line: str) -> None:
    log.configure(state="normal")          # unlock to write
    log.insert("end", f"{datetime.now():%H:%M:%S}  {line}\n")
    log.configure(state="disabled")        # lock so users cannot edit
    log.see("end")                         # scroll to the newest line

for i in range(1, 4):
    append(f"service started, instance {i}")

tk.Button(root, text="Add line", command=lambda: append("manual entry")).pack(pady=(0, 8))
root.mainloop()
```

- `ScrolledText` accepts the options of `Text`: `width` and `height` (in characters), `wrap`, `state`.
- `insert("end", text)` adds text. `see("end")` scrolls to the end. `get("1.0", "end")` reads everything.
- Positions look like `"line.column"`: `"1.0"` is the start.
- `state="disabled"` makes it read-only. You must set `state="normal"` **before** inserting text, and lock it again afterwards.

{{< part "ops" "Pitfalls and checks" >}}

- Insert into a **disabled** widget and nothing happens, and no error appears. This is the most common mistake.
- A very large number of lines (hundreds of thousands) makes the widget slow. Keep only the last N lines: `log.delete("1.0", "2.0")` removes the first line.
- Update from the **main thread** only. For a log that comes from a background thread, use a `queue.Queue` and `root.after(...)` to read it.
- `ScrolledText` has only a **vertical** scrollbar. For long lines, use `wrap="word"`, or build a `Text` widget with a horizontal `ttk.Scrollbar`.
- For a full table of log events, use `ttk.Treeview`.

| Symptom | Likely cause | First action |
|---|---|---|
| Text does not appear | Widget is disabled | Set `state="normal"` before insert |
| View does not follow new lines | Missing `see("end")` | Call `log.see("end")` |

{{< part "impact" "What you can do now" >}}

- Show scrolling text in a small tool.
- Keep a read-only log that updates.
- Avoid the disabled-widget and thread mistakes.

{{< quiz id="sct1" q="Why does insert do nothing on a disabled Text widget?" options="Disabled widgets ignore edits|It needs a scrollbar|It needs a thread" answer="1" explain="Set `state='normal'` first, then insert, then lock it again." >}}
