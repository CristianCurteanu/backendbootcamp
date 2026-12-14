---
title: 'Inspect live objects'
description: 'Look inside live Python objects with inspect. Read signatures, docstrings, source code and members, and write tools that adapt to the functions they receive.'
linkTitle: 'Inspect live objects'
weight: 12
---

{{< part "concept" "Why inspect" >}}

Frameworks need to know about your code: web frameworks read function **signatures** to decide which parameters to pass; test tools list the methods of a class. **inspect** gives you this information at run time. It is the base of dependency injection, automatic documentation and plug-in loaders.

{{< part "code" "Signatures, members and source" >}}

```python {output=auto}
import inspect

class Service:
    """A tiny service."""

    def start(self, port: int = 8000) -> None:
        """Start listening."""

    def stop(self) -> None:
        pass

def handler(user_id: int, verbose: bool = False, *tags: str) -> dict:
    return {}

sig = inspect.signature(handler)
for name, param in sig.parameters.items():
    print(name, param.kind.name, param.annotation.__name__, param.default is inspect.Parameter.empty)
print(sig.return_annotation.__name__)

methods = [n for n, f in inspect.getmembers(Service, inspect.isfunction)]
print(methods)
print(inspect.getdoc(Service), "|", inspect.getdoc(Service.start))
print(inspect.getsource(handler).splitlines()[0])
print(inspect.iscoroutinefunction(handler), inspect.isclass(Service))
```

```text {filename="Output"}
user_id POSITIONAL_OR_KEYWORD int True
verbose POSITIONAL_OR_KEYWORD bool False
tags VAR_POSITIONAL str True
dict
['start', 'stop']
A tiny service. | Start listening.
def handler(user_id: int, verbose: bool = False, *tags: str) -> dict:
False True
```

- `inspect.signature(func)` returns parameters with their kind, annotation and default.
- `getmembers(obj, predicate)` lists the members that match, for example `inspect.isfunction`.
- `getdoc` returns a cleaned docstring. `getsource` returns the source text of a function or class.
- `iscoroutinefunction`, `isclass`, `isfunction` and similar tests tell you what kind of object you have.

{{< part "ops" "Pitfalls and checks" >}}

- `getsource` fails (`OSError`) for code with no file: built-ins, code written in the interactive shell, or compiled code without source.
- Inspecting is **slow**. Do it once at start-up and cache the result, not on every request.
- `inspect.stack()` captures many frames and reads files. It is **expensive**. Use `sys._getframe` or `inspect.currentframe()` for a single frame, and delete frame references afterwards to avoid reference cycles.
- `inspect.signature` does not work for some built-ins. Handle `ValueError`.

```python {output=auto}
import inspect

try:
    print(inspect.getsource(len))
except TypeError as error:
    print("TypeError:", error)
```

```text {filename="Output"}
TypeError: module, class, method, function, traceback, frame, or code object was expected, got builtin_function_or_method
```

{{< part "impact" "What you can do now" >}}

- Read function signatures and docstrings in code.
- List and filter the members of classes.
- Know why inspection should be cached.

{{< quiz id="ins1" q="Which function returns the parameters of a function?" options="inspect.signature|inspect.params|inspect.args" answer="1" explain="`inspect.signature(func)` returns a Signature with its parameters." >}}
