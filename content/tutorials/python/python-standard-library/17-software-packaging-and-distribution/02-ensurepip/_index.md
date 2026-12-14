---
title: 'Bootstrapping the pip installer'
description: 'Install or repair pip with ensurepip. Learn when you need it, how to run it, and why some Linux systems ship it in a separate package.'
linkTitle: 'Bootstrapping the pip installer'
weight: 2
---

{{< part "concept" "Why ensurepip" >}}

**pip** installs Python packages. If a Python installation has no pip, or a broken pip, **ensurepip** installs the pip version that is **bundled inside Python**. It works **offline**: the pip files are part of the Python installation.

Virtual environments use `ensurepip` automatically when you create them with pip.

{{< part "code" "Bootstrap pip" >}}

Run it from the terminal (not run here, because it changes the installation):

```bash
python -m ensurepip --upgrade          # install or upgrade pip to the bundled version
python -m pip --version                # check that pip works
python -m pip install --upgrade pip    # get the newest pip from the internet
```

From Python code, you can ask which version is bundled (this needs `ensurepip` to be present):

```python {norun=true}
import ensurepip

print(ensurepip.version())      # for example: 24.0
ensurepip.bootstrap(upgrade=True)
```

- Always use `python -m pip`, not just `pip`. It makes sure pip belongs to the **same Python** you are running.
- `ensurepip` installs the version bundled **with that Python release**. It may be older than the newest pip.

{{< part "ops" "Pitfalls and checks" >}}

- On **Debian and Ubuntu**, `ensurepip` and `venv` are in a separate package: `sudo apt install python3-venv`. Without it, you see `No module named ensurepip` or "ensurepip is not available".
- If your system Python is **externally managed** (PEP 668), pip refuses to install into it with `externally-managed-environment`. Use a virtual environment instead of `--break-system-packages`.
- Do not run `ensurepip` on a system Python that your operating system manages. Use a virtual environment.

| Symptom | Likely cause | First action |
|---|---|---|
| `No module named pip` | pip not installed | `python -m ensurepip --upgrade` |
| `No module named ensurepip` | Distribution split the package | Install `python3-venv` |
| `externally-managed-environment` | OS protects its Python | Create a venv |

{{< part "impact" "What you can do now" >}}

- Install or repair pip offline.
- Use `python -m pip` to match the right interpreter.
- Fix the Debian and Ubuntu "ensurepip" message.

{{< quiz id="ep1" q="Why use python -m pip instead of pip?" options="It matches the Python you run|It is faster|It needs no network" answer="1" explain="It makes sure pip belongs to the same interpreter." >}}
