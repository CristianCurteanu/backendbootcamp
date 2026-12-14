---
title: "Syntax Basics"
linkTitle: "Syntax Basics"
description: "Learn the rules Python uses to read your code: indentation, statements, comments, names and keywords, and how to read a syntax error message."
weight: 3
---

{{< part "concept" "Why syntax rules matter" >}}

**Syntax** is the set of rules that decides what counts as a valid program. The interpreter is strict: one wrong character and nothing runs. Python also differs from many languages in one important way: **indentation is part of the syntax**. Other languages use braces `{}` to group code. Python uses the **spaces at the start of a line**, so the code you see is the structure that runs.

The main rules:
- A **statement** is one instruction, normally one line. A colon `:` at the end of a line (such as `if x > 0:`) opens a **block**, and the lines of the block are indented by the same amount, by convention **4 spaces**.
- **Comments** start with `#` and are ignored. They explain *why*, because the code already shows *what*.
- Names are **case-sensitive**: `total` and `Total` are different. Names use letters, digits and underscores, and cannot start with a digit.
- **Keywords** such as `if`, `for`, `class` and `return` have a fixed meaning and cannot be used as names.
- The style guide **PEP 8** says: `snake_case` for variables and functions, `CapitalizedWords` for classes, `UPPER_CASE` for constants.

{{< part "code" "Blocks, comments, names and keywords" >}}

```python {output=auto}
import keyword

# A comment explains why, not what.
price = 20          # a name bound to a value
quantity = 3

if quantity > 2:    # the colon opens a block
    discount = 0.1  # four spaces: this line belongs to the if
    print("bulk discount")
print("total:", price * quantity * (1 - discount))   # no indentation: outside the block

Total = 1           # a different name from "total"
total = 2
print(Total, total)

long_sum = (1 +
            2 +
            3)      # brackets let one statement continue on the next lines
print(long_sum)

print(keyword.iskeyword("class"), keyword.iskeyword("price"))
print(len(keyword.kwlist), "keywords, for example:", keyword.kwlist[:5])
```

```text {filename="Output"}
bulk discount
total: 54.0
1 2
6
True False
35 keywords, for example: ['False', 'None', 'True', 'and', 'as']
```

- Lines inside `( )`, `[ ]` or `{ }` can continue on the next line. Use this and not a backslash.
- Two statements on one line need a `;`, but this is rarely good style.

You can ask Python whether code is valid **without running it**. This is how editors find errors, and the same compiler step runs before your program starts:

```python {output=auto}
good = "total = 1 + 2"
bad_colon = "if True\n    print('x')"
bad_indent = "if True:\nprint('x')"
bad_keyword = "class = 5"

for label, source in [("good", good), ("missing colon", bad_colon), ("no indentation", bad_indent), ("keyword as name", bad_keyword)]:
    try:
        compile(source, "<demo>", "exec")
        print(f"{label}: valid")
    except SyntaxError as error:
        print(f"{label}: {type(error).__name__}: {error.msg} (line {error.lineno})")
```

```text {filename="Output"}
good: valid
missing colon: SyntaxError: expected ':' (line 1)
no indentation: IndentationError: expected an indented block after 'if' statement on line 1 (line 2)
keyword as name: SyntaxError: invalid syntax (line 1)
```

Each message names the problem and the line. Most syntax errors are a missing colon, a missing bracket, or inconsistent indentation.

{{< part "ops" "Reading and avoiding syntax problems" >}}

- **Never mix tabs and spaces.** Python 3 refuses to run code with inconsistent mixes (`TabError`). Set your editor to insert 4 spaces when you press Tab.
- **The reported line is where Python noticed the problem**, which may be one line after the real mistake. An unclosed bracket on line 5 is often reported on line 6 or later. Look above the line that is shown.
- **Use a formatter and a linter.** Tools such as `ruff` and `black` check and fix style for you, and teams run them automatically, so reviews are about logic and not about spaces.
- **Comments rot.** A comment that disagrees with the code is worse than none. Write comments about intent, and keep them short.
- **Python files are source code that anyone can read.** Do not put passwords or tokens in them, because they end up in version control.

| Symptom | Likely cause | First action |
|---|---|---|
| `IndentationError: unexpected indent` | A line has extra spaces at its start | Align it with the line above |
| `IndentationError: expected an indented block` | A block has no body after the colon | Indent the body, or use `pass` as a placeholder |
| `SyntaxError: invalid syntax` at a line that looks right | A problem on the line before, such as an unclosed bracket | Check the previous line |

{{< part "impact" "What you can do now" >}}

- Write correctly indented blocks, and comment code usefully.
- Choose valid names that follow PEP 8, and avoid keywords.
- Find a syntax error quickly from its message and line number.

{{< callout type="exercise" title="Exercise: Find the syntax errors" >}}
Write `check(source)` that returns `None` if the text is valid Python, and otherwise returns the line number of the syntax error. Test it with a valid snippet, with a snippet that has a missing colon on line 1, and with a snippet that is not indented on line 2.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def check(source: str) -> int | None:
    try:
        compile(source, "<check>", "exec")
    except SyntaxError as error:
        return error.lineno
    return None

assert check("x = 1\nprint(x)") is None
assert check("if True\n    pass") == 1
assert check("if True:\nprint('x')") == 2
assert check("for i in range(3):\n    print(i)\n") is None
print("all checks passed")
```

</details>

{{< quiz id="py3" q="How does Python know which lines belong inside an if block?" options="By their indentation|By curly braces|By the keyword end" answer="0" explain="Python uses the indentation at the start of each line to group a block." >}}

**Further reading**

- [Python Language Reference: Lexical analysis](https://docs.python.org/3/reference/lexical_analysis.html)
- [PEP 8: Style Guide for Python Code](https://peps.python.org/pep-0008/)
- [Python Tutorial: An informal introduction](https://docs.python.org/3/tutorial/introduction.html)
