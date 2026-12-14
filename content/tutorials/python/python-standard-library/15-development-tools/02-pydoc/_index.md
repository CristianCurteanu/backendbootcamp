---
title: 'Documentation generator and online help system'
description: 'Read and generate Python documentation with pydoc and docstrings. Use help(), the pydoc command, and write docstrings that tools can show.'
linkTitle: 'Documentation generator and online help system'
weight: 2
---

{{< part "concept" "Why pydoc" >}}

Python builds help from **docstrings**, the text in triple quotes at the top of a module, class or function. **pydoc** shows that help in the terminal, in a browser, or as an HTML file. `help(thing)` in the Python shell uses it. Good docstrings are the cheapest documentation you can write.

{{< part "code" "Write a docstring and read it" >}}

```python {output=auto}
import inspect
import pydoc

def convert(amount: float, rate: float = 1.0) -> float:
    """Convert an amount with an exchange rate.

    Args:
        amount: The value to convert.
        rate: Units of the target currency per source unit.

    Returns:
        The converted value.
    """
    return amount * rate

print(inspect.getdoc(convert).splitlines()[0])
text = pydoc.plain(pydoc.render_doc(convert))
print(text.splitlines()[2].strip())
```

```text {filename="Output"}
Convert an amount with an exchange rate.
convert(amount: float, rate: float = 1.0) -> float
```

From the terminal (not run here):

```bash
python -m pydoc json            # show help for the json module
python -m pydoc -w mymodule     # write mymodule.html
python -m pydoc -b              # open a local documentation server in the browser
python -m pydoc -k password     # search the first line of every module
```

- The **first line** is a short summary. Then a blank line. Then details.
- Google style (`Args:`, `Returns:`, `Raises:`) is easy to read and many tools understand it.
- `help(convert)` in the shell shows the signature and the docstring.

{{< part "ops" "Pitfalls and checks" >}}

- Docstrings are **run-time data**: if they are wrong, `help()` is wrong. Update them with the code.
- Docstrings are not removed by default. With `python -OO` they are, so never depend on them for logic.
- `pydoc -w` imports the module. Importing runs top-level code. Guard scripts with `if __name__ == "__main__":`.
- For project websites, generate docs with Sphinx or MkDocs from the same docstrings.

| Need | Use |
|---|---|
| Quick help in a terminal | `help(x)` or `python -m pydoc x` |
| Read docstring text in code | `inspect.getdoc(x)` |
| A documentation website | Sphinx, MkDocs |

{{< part "impact" "What you can do now" >}}

- Write docstrings in a clear format.
- Read help for any module from the terminal.
- Choose pydoc or a documentation generator.

{{< quiz id="pyd1" q="Where does pydoc get its text?" options="From docstrings|From comments|From the internet" answer="1" explain="It reads the docstrings of modules, classes and functions." >}}
