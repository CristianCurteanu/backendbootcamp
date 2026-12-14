---
title: 'XML processing modules'
description: 'Choose the right xml module for your job: ElementTree, minidom, pulldom, SAX or expat. Learn the trade-offs and the security rules for XML.'
linkTitle: 'XML processing modules'
weight: 4
---

{{< part "concept" "Why there are so many XML modules" >}}

**XML** is a text format with tags, used in feeds (RSS), office files, SOAP and many enterprise systems. Python's `xml` package has several tools for it. They differ in **style** and **memory use**.

Start with **ElementTree**. Use the others only for special needs.

{{< part "code" "Pick a tool" >}}

```python {output=auto}
import xml.etree.ElementTree as ET

xml_text = "<orders><order id='1'><total>19.9</total></order><order id='2'><total>5</total></order></orders>"
root = ET.fromstring(xml_text)
print(root.tag, len(root))
print(sum(float(t.text) for t in root.iter("total")))
```

```text {filename="Output"}
orders 2
24.9
```

| Module | Style | Memory | Use when |
|---|---|---|---|
| `xml.etree.ElementTree` | Tree of elements | Whole file | Default choice |
| `xml.dom.minidom` | DOM tree (W3C API) | Whole file | You need the DOM API or pretty printing |
| `xml.dom.pulldom` | Events plus small trees | Low | Large files, need some tree access |
| `xml.sax` | Events (callbacks) | Very low | Very large files |
| `xml.parsers.expat` | Low-level events | Very low | Speed, own tools |

- All of them are based on the **expat** parser.
- Each of the next lessons teaches one module.

{{< part "ops" "Security: untrusted XML" >}}

{{< callout type="danger" title="Security" >}}
XML from strangers can attack your program: documents with huge or nested entities use all your memory, and external entities can read files or call URLs. For **untrusted** XML, use the third-party package `defusedxml` as a drop-in replacement, for example `defusedxml.ElementTree.fromstring`.
{{< /callout >}}

- Never parse XML from users with the plain standard modules in a public service.
- Limit the input size **before** you parse.
- Do not enable external entity or DTD loading.

```python {output=auto}
import xml.etree.ElementTree as ET

try:
    ET.fromstring("<a><b></a>")
except ET.ParseError as error:
    print("ParseError:", error)
```

```text {filename="Output"}
ParseError: mismatched tag: line 1, column 8
```

{{< part "impact" "What you can do now" >}}

- Choose the right XML module for a job.
- Parse a small document with ElementTree.
- Explain the risk of untrusted XML and the `defusedxml` fix.

{{< quiz id="xml1" q="Which XML module should you try first?" options="xml.sax|ElementTree|expat" answer="2" explain="ElementTree is the simplest and fits most jobs." >}}
