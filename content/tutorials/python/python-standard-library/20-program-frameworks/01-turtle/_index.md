---
title: 'Turtle graphics'
description: 'Learn programming with turtle graphics. Move a turtle to draw shapes, understand the commands, and see the same idea as pure geometry for servers.'
linkTitle: 'Turtle graphics'
weight: 1
---

{{< part "concept" "Why turtle" >}}

**turtle** is a teaching tool. You control a small "turtle" with commands like `forward` and `left`. It draws lines on a window. Beginners see the result of loops, functions and angles right away. It is based on **tkinter**, so it needs a screen.

It is not for backend services. But the idea (a position, a direction, and steps) is used in graphics, robotics and plotting code.

{{< part "code" "Draw a square and a star" >}}

This code opens a window, so it is not run here. It needs Python with `tkinter` and a desktop.

```python {norun=true}
import turtle

pen = turtle.Turtle()
pen.speed(3)

for _ in range(4):          # a square: 4 sides, 90-degree turns
    pen.forward(100)
    pen.left(90)

pen.penup()
pen.goto(-150, 0)
pen.pendown()
pen.color("orange")
for _ in range(5):          # a star: 5 points, 144-degree turns
    pen.forward(80)
    pen.right(144)

turtle.done()               # keep the window open until it is closed
```

- `forward(n)`, `backward(n)` move. `left(angle)`, `right(angle)` turn (in degrees).
- `penup()` and `pendown()` lift and lower the pen. `goto(x, y)` jumps to a position.
- A loop that repeats `forward` and `turn` draws a regular shape. The turning angle is `360 / sides`.

The same idea works **without a window**. This code calculates the corners of the square with plain geometry, so it runs on any server:

```python {output=auto}
import math

def turtle_path(steps: list[tuple[str, float]]) -> list[tuple[float, float]]:
    x = y = 0.0
    heading = 0.0
    points = [(x, y)]
    for command, value in steps:
        if command == "forward":
            x += value * math.cos(math.radians(heading))
            y += value * math.sin(math.radians(heading))
            points.append((round(x, 1) + 0.0, round(y, 1) + 0.0))
        elif command == "left":
            heading += value
    return points

square = [("forward", 100), ("left", 90)] * 4
print(turtle_path(square))
```

```text {filename="Output"}
[(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0), (0.0, 0.0)]
```

{{< part "ops" "Pitfalls and checks" >}}

- `ModuleNotFoundError: No module named 'tkinter'` or `_tkinter`: the system Python has no Tk. Install it (`sudo apt install python3-tk` on Debian and Ubuntu).
- On servers, containers and CI, there is **no display**. Turtle fails with `TclError: no display name`. Use it only on a desktop.
- Call `turtle.done()` (or `mainloop()`) at the end, or the window closes at once.
- Save a drawing: `turtle.getcanvas().postscript(file="drawing.ps")`.
- Running a script named `turtle.py` hides the real module. Never name your file `turtle.py`.
- For plots and images on servers, generate **SVG** text or use Matplotlib or Pillow.

| Symptom | Likely cause | First action |
|---|---|---|
| `No module named tkinter` | Tk not installed | Install the OS package for Tk |
| `no display name and no $DISPLAY` | Headless system | Run on a desktop, or generate SVG |

{{< part "impact" "What you can do now" >}}

- Draw shapes with turtle commands and loops.
- Calculate the same path with plain geometry.
- Fix the common installation and display errors.

{{< quiz id="tu1" q="How many degrees does the turtle turn for each corner of a square?" options="45|90|180" answer="2" explain="A regular square turns 360 / 4 = 90 degrees at each corner." >}}
