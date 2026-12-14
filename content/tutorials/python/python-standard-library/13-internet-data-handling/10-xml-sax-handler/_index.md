---
title: 'Base classes for SAX handlers'
description: 'Learn the handler classes of xml.sax: ContentHandler, ErrorHandler, and feature flags, to control parsing and report errors clearly.'
linkTitle: 'Base classes for SAX handlers'
weight: 10
---

{{< part "concept" "Why xml.sax.handler" >}}

The **xml.sax.handler** module defines the base classes you subclass to react to parsing: **ContentHandler** (document events), **ErrorHandler** (warnings and errors), and the **feature** names that switch parser behavior.

{{< part "code" "Content and error handlers" >}}

```python {output=auto}
import xml.sax
from xml.sax.handler import ContentHandler, ErrorHandler

class Outline(ContentHandler):
    def __init__(self) -> None:
        super().__init__()
        self.depth = 0
        self.lines: list[str] = []

    def startDocument(self) -> None:
        self.lines.append("start")

    def startElement(self, name: str, attrs) -> None:
        self.lines.append("  " * self.depth + f"<{name}> attrs={dict(attrs.items())}")
        self.depth += 1

    def endElement(self, name: str) -> None:
        self.depth -= 1

    def endDocument(self) -> None:
        self.lines.append("end")

class Strict(ErrorHandler):
    def warning(self, exception) -> None:
        print("warning:", exception.getMessage())

handler = Outline()
parser = xml.sax.make_parser()
parser.setContentHandler(handler)
parser.setErrorHandler(Strict())
parser.parse(__import__("io").BytesIO(b"<a x='1'><b/><c y='2'/></a>"))
print("\n".join(handler.lines))
```

```text {filename="Output"}
start
<a> attrs={'x': '1'}
  <b> attrs={}
  <c> attrs={'y': '2'}
end
```

- `ContentHandler` methods: `startDocument`, `endDocument`, `startElement`, `endElement`, `characters`.
- With namespaces turned on, use `startElementNS` and `endElementNS`.
- `ErrorHandler` has `warning`, `error` and `fatalError`. The default `fatalError` raises an exception.

{{< part "ops" "Pitfalls and checks" >}}

- Always call `super().__init__()` in your handler's `__init__`.
- Raise an exception in `error()` if you want to stop at recoverable errors. The default ignores them.
- Features such as `feature_namespaces` and `feature_external_ges` are set with `parser.setFeature(...)`.

```python {output=auto}
import io
import xml.sax
from xml.sax.handler import ContentHandler

try:
    xml.sax.parse(io.BytesIO(b"<a><b></a>"), ContentHandler())
except xml.sax.SAXParseException as error:
    print("line", error.getLineNumber(), "-", error.getMessage())
```

```text {filename="Output"}
line 1 - mismatched tag
```

{{< part "impact" "What you can do now" >}}

- Write handlers with start, end and character events.
- Report parse errors with line numbers.
- Set parser features on purpose.

{{< quiz id="sh1x" q="Which class receives document events like startElement?" options="ErrorHandler|ContentHandler|InputSource" answer="2" explain="ContentHandler is the base class for document events." >}}
