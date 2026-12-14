---
title: 'Support for SAX2 parsers'
description: 'Parse XML as a stream of events with xml.sax. Write a handler, use little memory, and turn off dangerous features for untrusted input.'
linkTitle: 'Support for SAX2 parsers'
weight: 9
---

{{< part "concept" "Why SAX" >}}

**SAX** is the event-based way to read XML. The parser reads from start to end and calls your methods: "an element started", "here is text", "an element ended". It **never builds a tree**, so memory use stays very small, even for huge files.

The price: you keep track of state yourself.

{{< part "code" "Count and collect with a handler" >}}

```python {output=auto}
import xml.sax

class PriceHandler(xml.sax.ContentHandler):
    def __init__(self) -> None:
        super().__init__()
        self.total = 0.0
        self._in_price = False
        self._buffer: list[str] = []

    def startElement(self, name: str, attrs: xml.sax.xmlreader.AttributesImpl) -> None:
        self._in_price = name == "price"
        self._buffer.clear()

    def characters(self, content: str) -> None:
        if self._in_price:
            self._buffer.append(content)

    def endElement(self, name: str) -> None:
        if name == "price":
            self.total += float("".join(self._buffer))
            self._in_price = False

data = "<shop><item><price>2.5</price></item><item><price>4.0</price></item></shop>"
handler = PriceHandler()
xml.sax.parseString(data.encode(), handler)
print(handler.total)
```

```text {filename="Output"}
6.5
```

- `xml.sax.parse(file, handler)` and `parseString(bytes, handler)` start parsing.
- You override `startElement`, `endElement` and `characters`.
- `characters()` can be called several times for one text. Collect the parts and join them at `endElement`.

{{< part "ops" "Pitfalls and checks" >}}

- Turn off external entities for untrusted input:

```python {output=auto}
import xml.sax
from xml.sax.handler import feature_external_ges, feature_external_pes

parser = xml.sax.make_parser()
parser.setFeature(feature_external_ges, False)
parser.setFeature(feature_external_pes, False)
print(parser.getFeature(feature_external_ges))
```

```text {filename="Output"}
False
```

- For hostile input, use `defusedxml.sax`.
- A parse error raises `xml.sax.SAXParseException` with line and column. Catch it.
- Remember that `parseString` needs **bytes** (or use `io.StringIO` with `parse`).

{{< part "impact" "What you can do now" >}}

- Read huge XML files with low memory.
- Collect text safely across several `characters` calls.
- Disable external entities.

{{< quiz id="sax1" q="Why can characters() be called more than once for one text?" options="The parser may split text into pieces|It is a bug|It reads attributes" answer="1" explain="The parser gives text in chunks. Collect and join them." >}}
