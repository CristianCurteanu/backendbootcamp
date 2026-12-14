---
title: 'Interface for XML parsers'
description: 'Understand the SAX XMLReader interface. Use InputSource, feed data in chunks with an incremental parser, and read network streams safely.'
linkTitle: 'Interface for XML parsers'
weight: 12
---

{{< part "concept" "Why xmlreader" >}}

**xml.sax.xmlreader** defines the **interface** of a SAX parser (`XMLReader`) and the helper types around it: **InputSource** (where the XML comes from) and **IncrementalParser** (a parser that accepts data piece by piece). You meet it when you need to parse data that arrives in chunks, for example from a network socket.

{{< part "code" "Feed XML in chunks" >}}

```python {output=auto}
import xml.sax
from xml.sax.handler import ContentHandler

class Names(ContentHandler):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[str] = []

    def startElement(self, name: str, attrs) -> None:
        self.tags.append(name)

handler = Names()
parser = xml.sax.make_parser()
parser.setContentHandler(handler)

for chunk in (b"<feed><entr", b"y/><entry/>", b"</feed>"):
    parser.feed(chunk)
parser.close()
print(handler.tags)
```

```text {filename="Output"}
['feed', 'entry', 'entry']
```

- `make_parser()` returns an object that implements `XMLReader`.
- `feed(bytes)` accepts data in any piece size, even in the middle of a tag.
- `close()` tells the parser that the input ended and checks that the document is complete.

{{< part "ops" "Pitfalls and checks" >}}

- Always call `close()`. Without it, errors in the last part of the document are not reported.
- Use `InputSource` when you need to set the encoding or system id: `source = xml.sax.xmlreader.InputSource(); source.setByteStream(stream)`.
- Set a **size limit** while you feed. A malicious sender can stream data forever.
- After an error the parser cannot be used again. Create a new one.

```python {output=auto}
import xml.sax

parser = xml.sax.make_parser()
parser.setContentHandler(xml.sax.ContentHandler())
parser.feed(b"<a><b>")
try:
    parser.close()
except xml.sax.SAXParseException as error:
    print("incomplete document:", error.getMessage())
```

```text {filename="Output"}
incomplete document: no element found
```

{{< part "impact" "What you can do now" >}}

- Parse XML that arrives in pieces.
- Use `InputSource` for streams.
- Detect incomplete documents with `close()`.

{{< quiz id="xr2" q="What must you call after the last feed()?" options="close|reset|flush_all" answer="1" explain="`close()` ends parsing and reports an incomplete document." >}}
