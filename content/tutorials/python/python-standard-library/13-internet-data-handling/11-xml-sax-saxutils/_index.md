---
title: 'SAX Utilities'
description: 'Escape text and write XML with xml.sax.saxutils: escape, unescape, quoteattr and XMLGenerator for safe, streaming XML output.'
linkTitle: 'SAX Utilities'
weight: 11
---

{{< part "concept" "Why saxutils" >}}

When you write XML by hand with f-strings, characters like `<` and `&` break the document, or worse, allow injection. **xml.sax.saxutils** gives you `escape`, `quoteattr` and **XMLGenerator**, which writes well-formed XML as a stream.

{{< part "code" "Escape and generate XML" >}}

```python {output=auto}
import io
from xml.sax.saxutils import XMLGenerator, escape, quoteattr, unescape

print(escape("a < b & c > d"))
print(unescape("a &lt; b &amp; c"))
print(quoteattr('say "hi"'))

out = io.StringIO()
gen = XMLGenerator(out, encoding="utf-8")
gen.startDocument()
gen.startElement("orders", {})
for order_id, note in [(1, "plain"), (2, "A & B <rush>")]:
    gen.startElement("order", {"id": str(order_id)})
    gen.characters(note)
    gen.endElement("order")
gen.endElement("orders")
gen.endDocument()
print(out.getvalue())
```

```text {filename="Output"}
a &lt; b &amp; c &gt; d
a < b & c
'say "hi"'
<?xml version="1.0" encoding="utf-8"?>
<orders><order id="1">plain</order><order id="2">A &amp; B &lt;rush&gt;</order></orders>
```

- `escape` handles `&`, `<` and `>`. Use it for **text** between tags.
- `quoteattr(value)` returns the value **with quotes**, safe for an attribute.
- `XMLGenerator` writes start tags, text and end tags, and escapes for you. It keeps memory low.

{{< part "ops" "Pitfalls and checks" >}}

- `escape` does not escape quotes. Use `quoteattr` for attributes, or pass extra entities: `escape(s, {'"': "&quot;"})`.
- Never build XML with string joins and user text. Use `XMLGenerator` or ElementTree.
- Characters that XML forbids (most control codes) are not removed. Clean the text first.
- Match the `encoding` argument to the stream you write to.

```python {output=auto}
from xml.sax.saxutils import escape

print(escape('say "hi"'))
print(escape('say "hi"', {'"': "&quot;"}))
```

```text {filename="Output"}
say "hi"
say &quot;hi&quot;
```

{{< part "impact" "What you can do now" >}}

- Escape text and attributes for XML.
- Stream well-formed XML with `XMLGenerator`.
- Avoid injection when writing XML.

{{< quiz id="su1" q="Which function makes a safe XML attribute value, with quotes?" options="escape|quoteattr|unescape" answer="2" explain="`quoteattr` escapes the value and adds quotes." >}}
