---
title: 'The ElementTree XML API'
description: 'Read, search, change and create XML with ElementTree. Use find, findall, attributes and text, and write XML back to a string or file.'
linkTitle: 'The ElementTree XML API'
weight: 5
---

{{< part "concept" "Why ElementTree" >}}

**ElementTree** represents an XML document as a tree of **Element** objects. Each element has a tag, attributes, text and children. It is fast, simple and the best default for XML in Python.

{{< part "code" "Read, search and edit" >}}

```python {output=auto}
import xml.etree.ElementTree as ET

xml_text = """
<library>
  <book id="b1" lang="en"><title>Python Basics</title><price>29.5</price></book>
  <book id="b2" lang="ro"><title>Baze de date</title><price>35</price></book>
</library>
"""
root = ET.fromstring(xml_text)

for book in root.findall("book"):
    print(book.get("id"), book.find("title").text, float(book.findtext("price")))

print([b.get("id") for b in root.findall("./book[@lang='ro']")])

root.find("book/price").text = "31.0"
new = ET.SubElement(root, "book", id="b3")
ET.SubElement(new, "title").text = "Async Python"
ET.indent(root)
print(ET.tostring(root, encoding="unicode"))
```

```text {filename="Output"}
b1 Python Basics 29.5
b2 Baze de date 35.0
['b2']
<library>
  <book id="b1" lang="en">
    <title>Python Basics</title>
    <price>31.0</price>
  </book>
  <book id="b2" lang="ro">
    <title>Baze de date</title>
    <price>35</price>
  </book>
  <book id="b3">
    <title>Async Python</title>
  </book>
</library>
```

- `find` returns the first match or `None`. `findall` returns a list. `findtext` returns the text directly.
- `.get("id")` reads an attribute. `.text` is the text inside the tag.
- `ET.SubElement(parent, tag, **attrs)` adds a child.
- `ET.indent(root)` (Python 3.9+) makes the output readable.

{{< part "ops" "Pitfalls and checks" >}}

- `find()` returns `None` if nothing matches. `book.find("x").text` then raises `AttributeError`. Use `findtext` or check for `None`.
- All values are **strings**. Convert numbers yourself.
- Namespaces: tags look like `{http://example.com/ns}tag`. Pass a map: `root.findall("a:item", {"a": "http://example.com/ns"})`.
- For files bigger than memory, use `ET.iterparse` and clear elements as you go.
- Writing: `tree.write("out.xml", encoding="utf-8", xml_declaration=True)`.
- For untrusted XML, use `defusedxml.ElementTree`.

```python {output=auto}
import xml.etree.ElementTree as ET

root = ET.fromstring("<a><b/></a>")
print(root.find("missing"), root.findtext("missing", default="n/a"))
```

```text {filename="Output"}
None n/a
```

{{< part "impact" "What you can do now" >}}

- Read data from XML with `find`, `findall` and attributes.
- Edit and create documents.
- Avoid the `None` and namespace traps.

{{< quiz id="et1" q="What does find() return when nothing matches?" options="An empty list|None|An error" answer="2" explain="`find` returns `None`. Check it before you use `.text`." >}}
