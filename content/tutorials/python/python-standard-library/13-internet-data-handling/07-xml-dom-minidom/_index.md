---
title: 'Minimal DOM implementation'
description: 'Create, read, edit and pretty-print XML with xml.dom.minidom, the simple DOM implementation in the standard library.'
linkTitle: 'Minimal DOM implementation'
weight: 7
---

{{< part "concept" "Why minidom" >}}

**minidom** is the small DOM implementation. It is slower than ElementTree and has a longer API, but it has one strong feature: **`toprettyxml()`** gives nicely indented output. It is also useful when you must follow the W3C DOM API.

{{< part "code" "Build, change and print" >}}

```python {output=auto}
from xml.dom.minidom import Document, parseString

doc = Document()
root = doc.createElement("config")
doc.appendChild(root)

server = doc.createElement("server")
server.setAttribute("port", "8080")
server.appendChild(doc.createTextNode("main"))
root.appendChild(server)

print(doc.toprettyxml(indent="  "))

parsed = parseString("<a><b>1</b><b>2</b></a>")
for b in parsed.getElementsByTagName("b"):
    b.firstChild.data = str(int(b.firstChild.data) * 10)
print(parsed.documentElement.toxml())
```

```text {filename="Output"}
<?xml version="1.0" ?>
<config>
  <server port="8080">main</server>
</config>

<a><b>10</b><b>20</b></a>
```

- `createElement`, `createTextNode` and `appendChild` build the tree.
- `setAttribute` and `getAttribute` handle attributes.
- `toxml()` gives compact XML. `toprettyxml()` adds indentation.
- `parse(path)` reads a file. `parseString(text)` reads text.

{{< part "ops" "Pitfalls and checks" >}}

- `toprettyxml()` adds extra blank text lines when the XML already has white space. Remove white space first, or use `ElementTree.indent`.
- Text is stored in a separate node: change `firstChild.data`, not a `.text` property.
- It loads the entire document into memory.
- minidom has the same XML security limits as the other parsers. For untrusted input use `defusedxml.minidom`.

```python {output=auto}
from xml.dom.minidom import Document

doc = Document()
el = doc.createElement("note")
el.appendChild(doc.createTextNode("a < b & c"))
doc.appendChild(el)
print(doc.documentElement.toxml())
```

```text {filename="Output"}
<note>a &lt; b &amp; c</note>
```

{{< part "impact" "What you can do now" >}}

- Create XML documents with the DOM API.
- Print readable XML with `toprettyxml`.
- Edit text and attributes in an existing document.

{{< quiz id="mini1" q="Which method gives indented XML?" options="toxml|toprettyxml|toindent" answer="2" explain="`toprettyxml(indent=...)` formats the document for reading." >}}
