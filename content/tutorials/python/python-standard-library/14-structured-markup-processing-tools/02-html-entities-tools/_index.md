---
title: 'Definitions of HTML general entities'
description: 'This page repeats the html.entities lesson. Read the main lesson for entity tables, lookups and the safe way to escape HTML.'
linkTitle: 'Definitions of HTML general entities'
weight: 2
canonical: '/python/python-standard-library/13-internet-data-handling/03-html-entities/'
---

{{< part "concept" "This topic has one main lesson" >}}

The HTML entity tables are covered in **Internet Data Handling**:

- [Definitions of HTML general entities](/python/python-standard-library/13-internet-data-handling/03-html-entities/): `name2codepoint`, `codepoint2name` and the full `html5` table.

{{< part "code" "The minimum you need" >}}

```python {output=auto}
import html
from html.entities import name2codepoint

print(chr(name2codepoint["copy"]))
print(html.unescape("caf&eacute; &amp; tea"))
print(html.escape("<b>5 > 3</b>"))
```

```text {filename="Output"}
©
café & tea
&lt;b&gt;5 &gt; 3&lt;/b&gt;
```

- `html.unescape` converts entities to characters.
- `html.escape` makes text safe to place into HTML.

{{< part "ops" "Pitfalls" >}}

- Escape at output time, once.
- Never unescape user text and insert it into a page.

| Symptom | Likely cause | First action |
|---|---|---|
| Users see `&amp;lt;` | Text escaped twice | Escape once, at output |

{{< part "impact" "What you can do now" >}}

- Convert entities in both directions.
- Find the full lesson when you need the tables.

{{< quiz id="pe1" q="Which function makes text safe for HTML?" options="html.unescape|html.escape|chr" answer="2" explain="`html.escape` replaces special characters with entities." >}}
