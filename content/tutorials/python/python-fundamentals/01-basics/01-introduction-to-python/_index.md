---
title: "Introduction to Python"
linkTitle: "Introduction to Python"
description: "Learn what Python is, how the interpreter runs your code, why backend teams choose it, and what you will build in this tutorial from first script to real tools."
weight: 1
---

{{< part "concept" "Why Python for backend work" >}}

**Python** is a general-purpose programming language that is designed to be read like plain instructions. A backend engineer builds the part of an application that users never see: the code that stores data, answers API requests, runs jobs and talks to other systems. Python is used for this work in companies of every size, because it is quick to write, has a very large library ecosystem, and is easy for a team to read and review.

Three ideas explain how Python works:
- **It is interpreted.** You do not build a separate program first. The **interpreter** (the `python` program) reads your source file and runs it. It first translates the code into **bytecode**, a compact list of instructions, and then a virtual machine executes that bytecode.
- **It is dynamically typed.** A value knows its own type, and a name can later point to a value of another type. You do not write type declarations.
- **It comes with "batteries included".** The standard library has modules for files, dates, JSON, networking, testing and much more, so you can do real work with no extra downloads.

The trade-off is speed: Python is slower than languages such as Go or Rust for heavy computation. In practice most backend programs wait for databases and networks, and Python is fast enough. When it is not, you can move one small hot spot to faster code.

In this tutorial each lesson has four parts: **why** the idea exists, **how** to write it, **what happens when it runs** in a real program, and **what it lets you do**. Every example was run before it was published.

Python compiles source code to bytecode, and the virtual machine runs the bytecode.

```mermaid
flowchart LR
  A["hello.py (source)"] --> B["Compiler"] --> C["Bytecode (__pycache__)"] --> D["Python virtual machine"] --> E["Output"]
```

{{< part "code" "Run your first code, and look inside" >}}

Everything below is real, runnable code. Python evaluates each line from top to bottom.

```python {output=auto}
import sys

print("Hello, backend!")
print("Python major version:", sys.version_info.major)
print("2 + 3 * 4 =", 2 + 3 * 4)

name = "Ada"
print(f"Welcome, {name}.")
```

```text {filename="Output"}
Hello, backend!
Python major version: 3
2 + 3 * 4 = 14
Welcome, Ada.
```

- `print()` shows a value. The text `"Hello, backend!"` is a **string**.
- `sys.version_info` tells you which Python runs your code. This matters when you deploy: the version on a server must support what your code uses.
- The expression `2 + 3 * 4` follows the usual maths rules, so the answer is 14.
- `f"Welcome, {name}."` is an **f-string**: the name inside the braces is replaced by its value.

The standard library has a tool, `dis`, that shows the bytecode that the interpreter creates:

```python {output=auto}
import dis

def add(a, b):
    return a + b

dis.dis(add)
```

```text {filename="Output"}
  3           0 RESUME                   0

  4           2 LOAD_FAST                0 (a)
              4 LOAD_FAST                1 (b)
              6 BINARY_OP                0 (+)
             10 RETURN_VALUE
```

You do not need to read this. The point is that your function became a list of small instructions: load `a`, load `b`, add, return. The exact instructions and numbers differ between Python versions.

{{< part "ops" "What happens when Python runs" >}}

- **The version matters.** Python 3 is the only supported line. Use a currently supported release, and write down the version of your project, for example in a `.python-version` file or in your container image.
- **Scripts and modules.** A file that ends in `.py` can be run (`python3 hello.py`) or imported by other files. Later lessons show how to do both.
- **Errors stop the program** at the line where they happen, and Python prints a **traceback** that names the file and the line. Read tracebacks from the bottom: the last line is the error, the lines above show how the program got there.
- **Speed.** Python code is typically slower than compiled languages. Measure before you optimise, and remember that waiting for the network or a database is usually the real cost.
- **Packages come from the outside world.** Packages that you install from the internet run with your permissions. Later in this tutorial you will learn to install them in an isolated environment, and to check what you install.

| Symptom | Likely cause | First action |
|---|---|---|
| `python: command not found` | The command is `python3` on this system, or Python is not installed | Try `python3 --version` |
| `SyntaxError` before anything runs | A typo, or code for a newer Python version | Read the line number in the message |
| Works on your laptop, fails on the server | A different Python version | Compare `python3 --version` on both |

{{< part "impact" "What you can do now" >}}

- Explain what the interpreter does, and why Python is a common choice for backend work.
- Run a short Python program, and check which version runs it.
- Read the plan of this tutorial: four-part lessons, tested examples, and three projects at the end.

{{< callout type="exercise" title="Exercise: Report your environment" >}}
Write a program that prints one line in this form: `Python 3.12 on linux`, using the real major and minor version numbers and the real operating system name. Use `sys.version_info` and `sys.platform`. Then print `True` if the major version is at least 3.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import sys

line = f"Python {sys.version_info.major}.{sys.version_info.minor} on {sys.platform}"
print(line)
assert line.startswith("Python 3.")
assert sys.platform in line
print(sys.version_info.major >= 3)
assert sys.version_info.major >= 3
```

</details>

{{< quiz id="py1" q="What does the Python interpreter do with your source file?" options="It translates it to bytecode and runs that bytecode|It needs a separate build step to make an executable|It only checks the syntax" answer="0" explain="The interpreter compiles source to bytecode in memory, and a virtual machine runs the bytecode." >}}

**Further reading**

- [The Python Tutorial](https://docs.python.org/3/tutorial/)
- [Python Language Reference: Execution model](https://docs.python.org/3/reference/executionmodel.html)
- [The Zen of Python (PEP 20)](https://peps.python.org/pep-0020/)
