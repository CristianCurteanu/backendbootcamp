---
title: 'The Document Object Model API'
description: 'Understand the XML Document Object Model API in Python. Learn node types, parent and child links, and how DOM compares to ElementTree.'
linkTitle: 'The Document Object Model API'
weight: 6
---

{{< part "concept" "Why the DOM API" >}}

The **DOM** (Document Object Model) is a standard way to see a document as a **tree of nodes**. The same API exists in browsers (JavaScript) and in many languages. In Python, `xml.dom` defines it, and `xml.dom.minidom` is the simple implementation (next lesson).

Use the DOM when you already know the W3C API or must share logic with other languages. For new Python code, ElementTree is shorter.

{{< part "code" "Walk a DOM tree" >}}

```python {output=auto}
from xml.dom import Node
from xml.dom.minidom import parseString

doc = parseString("<menu><item price='3'>Tea</item><item price='5'>Cake</item></menu>")
root = doc.documentElement
print(root.tagName, root.nodeType == Node.ELEMENT_NODE)

for item in root.childNodes:
    print(item.tagName, item.getAttribute("price"), item.firstChild.data, item.parentNode.tagName)

print(doc.getElementsByTagName("item").length)
```

```text {filename="Output"}
menu True
item 3 Tea menu
item 5 Cake menu
2
```

- Everything is a **node**: elements, text, attributes, comments. `nodeType` tells you which.
- `childNodes`, `firstChild`, `parentNode` and `nextSibling` move around the tree.
- Text is its **own node** (`firstChild.data`), not a property of the element as in ElementTree.

{{< part "ops" "Pitfalls and checks" >}}

- White space between tags becomes **text nodes**. In pretty-printed XML, `childNodes` contains blank text nodes, and `.tagName` fails on them. Check `node.nodeType == Node.ELEMENT_NODE`.
- DOM keeps the **whole document in memory**. Use SAX or `pulldom` for very large files.
- DOM `NodeList` is not a Python list. Use `list(nodes)` if you need list methods.

```python {output=auto}
from xml.dom import Node
from xml.dom.minidom import parseString

doc = parseString("<a>\n  <b/>\n</a>")
kinds = [n.nodeType == Node.TEXT_NODE for n in doc.documentElement.childNodes]
print(kinds)
```

```text {filename="Output"}
[True, False, True]
```

{{< part "impact" "What you can do now" >}}

- Explain nodes, node types and tree links.
- Walk a DOM tree safely, skipping text nodes.
- Choose DOM or ElementTree.

{{< quiz id="dom1" q="What is the text inside a DOM element?" options="An attribute|A child text node|The tag name" answer="2" explain="In the DOM, text is stored in its own text node." >}}
