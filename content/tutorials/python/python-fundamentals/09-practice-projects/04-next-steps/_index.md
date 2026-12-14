---
title: "Next Steps"
linkTitle: "Next Steps"
description: "Plan what to learn after Python Fundamentals: testing, project structure, the standard library and backend topics, with a tested project template."
weight: 4
---

{{< part "concept" "Why the next steps matter" >}}

You can now write Python programs: you know the syntax, data structures, functions, files, classes and errors, and you have built a command-line tool, an analysis script and a scraper. That is the foundation. A **backend engineer** needs more than code that works once. The gap between a script and a production system is made of habits:

- **Tests.** Code that you cannot test, you cannot change with confidence.
- **Structure.** A project with a clear layout, a dependency list and a way to install and run it.
- **Operations.** How the code behaves when it runs for months: logging, configuration, errors, performance and security.
- **Systems knowledge.** How computers, operating systems and networks work, because backend code runs on them and fails because of them.

A good plan is to **build, then deepen**. Pick a small project that matters to you, and each time you hit something you do not understand, go and study it. This is faster than reading everything first.

Where to go on this site:
- **Python Standard Library** tutorial: the tools of the language, module by module, with exercises.
- **Computer Science Fundamentals**: algorithms, data structures, memory and how programs run.
- **Operating Systems**: processes, memory, files and Linux in practice.
- **Network and Web Protocols**: DNS, TCP, HTTP, TLS and how data travels.

More tutorials are planned. The **Tutorials** page shows the full learning map with what is available now.

{{< part "code" "A project template with a test" >}}

This creates a small, well-structured project in a temporary folder and runs its tests, as a real project would. It is the structure to copy for your next project.

```python {output=auto}
import subprocess
import sys
import tempfile
from pathlib import Path

FILES = {
    "README.md": "# shopcalc\n\nSmall price calculator.\n",
    "pyproject.toml": '[project]\nname = "shopcalc"\nversion = "0.1.0"\nrequires-python = ">=3.10"\n',
    ".gitignore": ".venv/\n__pycache__/\n",
    "src/shopcalc/__init__.py": "",
    "src/shopcalc/pricing.py": (
        "def total(prices, tax_rate=0.2):\n"
        "    if tax_rate < 0:\n"
        "        raise ValueError('tax_rate must not be negative')\n"
        "    return round(sum(prices) * (1 + tax_rate), 2)\n"
    ),
    "tests/test_pricing.py": (
        "import unittest\n"
        "from shopcalc.pricing import total\n\n"
        "class TotalTest(unittest.TestCase):\n"
        "    def test_adds_tax(self):\n"
        "        self.assertEqual(total([10, 5]), 18.0)\n\n"
        "    def test_empty_basket(self):\n"
        "        self.assertEqual(total([]), 0)\n\n"
        "    def test_negative_tax_is_rejected(self):\n"
        "        with self.assertRaises(ValueError):\n"
        "            total([1], tax_rate=-0.1)\n"
    ),
}

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    for name, text in FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    layout = sorted(str(path.relative_to(root)) for path in root.rglob("*") if path.is_file())
    print("\n".join(layout))

    result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                            cwd=folder, capture_output=True, text=True, env={"PYTHONPATH": "src", "PATH": ""})
    lines = (result.stdout + result.stderr).strip().splitlines()
    print([line for line in lines if line.startswith("test_")])
    print(lines[-1], "| exit code", result.returncode)
```

```text {filename="Output"}
.gitignore
README.md
pyproject.toml
src/shopcalc/__init__.py
src/shopcalc/pricing.py
tests/test_pricing.py
['test_adds_tax (test_pricing.TotalTest.test_adds_tax) ... ok', 'test_empty_basket (test_pricing.TotalTest.test_empty_basket) ... ok', 'test_negative_tax_is_rejected (test_pricing.TotalTest.test_negative_tax_is_rejected) ... ok']
OK | exit code 0
```

The layout has everything a project needs: a **README** (what it is and how to run it), **pyproject.toml** (name, version and dependencies), a **source package**, **tests** that run with one command, and a **.gitignore**. Add version control (`git init`), a virtual environment, a linter and a formatter (`ruff`), and a type checker (`mypy`), and you have the base of a professional project.

A learning path of this kind has an order: some topics need others first. This function finds out which topics are ready to start:

```python {output=auto}
PLAN = {
    "testing": [],
    "git": [],
    "http-basics": ["files"],
    "web-framework": ["http-basics", "testing", "classes"],
    "databases": ["files", "classes"],
    "deployment": ["git", "web-framework"],
}

def ready(plan, done):
    return sorted(topic for topic, needs in plan.items() if topic not in done and all(need in done for need in needs))

done = {"files", "classes", "functions"}                       # what Python Fundamentals taught you
print(ready(PLAN, done))
done |= {"testing", "http-basics"}
print(ready(PLAN, done))
```

```text {filename="Output"}
['databases', 'git', 'http-basics', 'testing']
['databases', 'git', 'web-framework']
```

{{< part "ops" "Habits that make you a professional" >}}

- **Write tests as you go.** Start with a few cases for the code that matters most: the normal case, the borders and the errors. Run them before every commit. `unittest` is built in, and `pytest` is a popular, shorter alternative.
- **Use version control (Git) for everything,** even for small projects. Make small commits with clear messages. It is your undo button and your history of decisions.
- **Automate checks.** A linter (`ruff`), a formatter, a type checker and the tests can run on every commit and in continuous integration. People then review ideas, not formatting.
- **Handle configuration and secrets properly.** Use environment variables or a settings file for what changes between machines, and a secrets manager for passwords. Never commit secrets. If you do, change the secret at once, because it is in the history.
- **Log, do not print.** Use the `logging` module with levels, so that you can see what a program did when it runs unattended.
- **Read other people's code.** Open the source of the standard library and of popular packages. It is the best way to learn style and design.
- **Know your Python version and your dependencies.** Pin versions, update them regularly, and check for known vulnerabilities (`pip-audit`).
- **Measure before you optimise.** Use `timeit` and `cProfile` to find the real slow part. Most speed problems are an algorithm or a database query, not the language.
- **Build a portfolio of small, finished projects,** each with a README that says what it does, how to run it, and how to test it.
- **Keep learning in layers.** Fundamentals first, then the standard library, then one web framework, then databases, then deployment. Add systems knowledge (operating systems, networks) alongside.

| Symptom | Likely cause | First action |
|---|---|---|
| Fear of changing old code | No tests | Add tests around it first |
| "It works on my machine" | Unrecorded dependencies or versions | Pin dependencies, use a virtual environment and a clean install test |
| Learning feels scattered | No project to apply it to | Choose one small project and build it end to end |
| A secret was committed | Credentials in the code | Rotate it immediately, then remove it from the code |

{{< part "impact" "What you can do now" >}}

- Set up a project with a clear layout, a test and a dependency file.
- Plan what to learn next, in the right order, with a project to drive it.
- Apply the habits of professional engineers: tests, version control, logging, configuration and measurement.

{{< callout type="exercise" title="Exercise: Plan a learning path" >}}
Write `learning_order(plan)` that takes a dictionary that maps each topic to the list of topics that must be learned first, and returns **one valid order** in which to learn all topics (every topic after its prerequisites). When several topics are ready, choose them in alphabetical order, so that the result is the same every time. Raise `ValueError` if the plan has a cycle (topics that need each other), or if a prerequisite is not a topic of the plan.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def learning_order(plan: dict[str, list[str]]) -> list[str]:
    for topic, needs in plan.items():
        for need in needs:
            if need not in plan:
                raise ValueError(f"{topic!r} needs unknown topic {need!r}")
    order: list[str] = []
    remaining = {topic: set(needs) for topic, needs in plan.items()}
    while remaining:
        ready = sorted(topic for topic, needs in remaining.items() if not needs)
        if not ready:
            raise ValueError("the plan has a cycle: " + ", ".join(sorted(remaining)))
        topic = ready[0]
        order.append(topic)
        del remaining[topic]
        for needs in remaining.values():
            needs.discard(topic)
    return order

plan = {
    "deployment": ["git", "web-framework"],
    "web-framework": ["http-basics", "testing"],
    "http-basics": [],
    "testing": [],
    "git": [],
}
assert learning_order(plan) == ["git", "http-basics", "testing", "web-framework", "deployment"]
assert learning_order({}) == []
for bad in ({"a": ["b"], "b": ["a"]}, {"a": ["missing"]}):
    try:
        learning_order(bad)
    except ValueError:
        continue
    raise AssertionError(f"{bad!r} must be rejected")
print(learning_order(plan))
```

</details>

{{< quiz id="next1" q="Which habit lets you change code with confidence?" options="Writing tests and running them often|Avoiding all changes|Adding comments only" answer="0" explain="Tests tell you at once when a change breaks something, so you can improve code safely." >}}

**Further reading**

- [The Python Tutorial](https://docs.python.org/3/tutorial/)
- [Python Packaging User Guide](https://packaging.python.org/en/latest/)
- [Python Library: unittest](https://docs.python.org/3/library/unittest.html)
