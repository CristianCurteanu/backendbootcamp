---
title: 'Fast XML parsing using Expat'
description: 'Use the low-level expat parser from xml.parsers.expat for fast XML event handling, and understand what the higher-level modules are built on.'
linkTitle: 'Fast XML parsing using Expat'
weight: 13
---

{{< part "concept" "Why expat" >}}

**Expat** is the C XML parser that `ElementTree`, `minidom` and `SAX` all use. The module **xml.parsers.expat** gives direct access to it. It is the fastest and lowest-level option: you set callback functions and feed bytes.

Use it for speed-critical tools, or when you need very exact control. For normal work, use ElementTree.

{{< part "code" "Callbacks on expat" >}}

```python {output=auto}
from xml.parsers import expat

events: list[str] = []

def start(name: str, attrs: dict[str, str]) -> None:
    events.append(f"start {name} {attrs}")

def end(name: str) -> None:
    events.append(f"end {name}")

def text(data: str) -> None:
    if data.strip():
        events.append(f"text {data.strip()}")

parser = expat.ParserCreate()
parser.StartElementHandler = start
parser.EndElementHandler = end
parser.CharacterDataHandler = text
parser.Parse("<a id='1'><b>hello</b></a>", True)
print("\n".join(events))
```

```text {filename="Output"}
start a {'id': '1'}
start b {}
text hello
end b
end a
```

- `ParserCreate()` makes a parser. You assign functions to `StartElementHandler`, `EndElementHandler` and `CharacterDataHandler`.
- `Parse(data, isfinal)` accepts text or bytes. Pass `True` for the last piece.
- Attributes arrive as a dictionary.

{{< part "ops" "Pitfalls and checks" >}}

- Errors raise `expat.ExpatError`. The error has `.lineno` and `.offset`.
- `CharacterDataHandler` can be called several times for one text. Join the parts.
- Expat has protections against entity attacks in recent versions, but the standard recommendation still applies: use `defusedxml` for untrusted input.
- You get **no tree** and no namespace helpers by default. Use `ParserCreate(namespace_separator=" ")` for namespaces.

```python {output=auto}
from xml.parsers import expat

parser = expat.ParserCreate()
try:
    parser.Parse("<a><b></a>", True)
except expat.ExpatError as error:
    print("line", error.lineno, "col", error.offset, "-", expat.ErrorString(error.code))
```

```text {filename="Output"}
line 1 col 8 - mismatched tag
```

{{< part "impact" "What you can do now" >}}

- Parse XML with direct callbacks.
- Read error line and position.
- Explain how the other XML modules relate to expat.

{{< quiz id="ex1" q="Which exception does expat raise on bad XML?" options="ValueError|ExpatError|XMLError" answer="2" explain="`expat.ExpatError` carries the line and column." >}}
