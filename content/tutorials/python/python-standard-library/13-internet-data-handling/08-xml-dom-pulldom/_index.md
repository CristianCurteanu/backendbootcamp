---
title: 'Support for building partial DOM trees'
description: 'Process large XML files with xml.dom.pulldom. Read events one by one and expand only the parts you need into small DOM trees.'
linkTitle: 'Support for building partial DOM trees'
weight: 8
---

{{< part "concept" "Why pulldom" >}}

A big XML file (500 MB of orders) does not fit comfortably in a DOM tree. **pulldom** reads it as a stream of **events**. When you find the element you care about, you ask it to **expand** into a small DOM tree, use it, and move on. You get streaming speed plus DOM convenience.

{{< part "code" "Stream and expand" >}}

```python {output=auto}
from xml.dom import pulldom

xml_text = """
<orders>
  <order id="1"><item>pen</item><qty>2</qty></order>
  <order id="2"><item>book</item><qty>1</qty></order>
</orders>
"""

events = pulldom.parseString(xml_text)
for event, node in events:
    if event == pulldom.START_ELEMENT and node.tagName == "order":
        events.expandNode(node)
        item = node.getElementsByTagName("item")[0].firstChild.data
        qty = int(node.getElementsByTagName("qty")[0].firstChild.data)
        print(node.getAttribute("id"), item, qty)
```

```text {filename="Output"}
1 pen 2
2 book 1
```

- You loop over `(event, node)` pairs. Events include `START_ELEMENT`, `END_ELEMENT` and `CHARACTERS`.
- `expandNode(node)` loads that element and its children into the node.
- Memory use stays low: only one `order` is expanded at a time.

{{< part "ops" "Pitfalls and checks" >}}

- Do not call `expandNode` on the root. It loads the whole file.
- After you finish with an expanded node, drop references to it, so memory can be freed.
- Use `pulldom.parse(file_or_path)` for real files.
- The same security rules as other XML modules apply. Limit input size for untrusted data.

| Need | Use |
|---|---|
| Whole small file | `ElementTree` |
| Huge file, easy tree for each record | `pulldom` |
| Huge file, simple counts | `xml.sax` |

{{< part "impact" "What you can do now" >}}

- Process large XML one record at a time.
- Use `expandNode` safely.
- Choose between pulldom, SAX and ElementTree.

{{< quiz id="pd1" q="What does expandNode do?" options="Loads one element into a small tree|Loads the whole file|Deletes the node" answer="1" explain="It builds a DOM tree only for that element." >}}
