---
title: 'Definitions of HTML general entities'
description: 'Convert HTML entity names like &eacute; and &copy; to characters and back with html.entities, and check the full HTML5 entity table.'
linkTitle: 'Definitions of HTML general entities'
weight: 3
---

{{< part "concept" "Why html.entities" >}}

An **entity** is a code for a character in HTML: `&copy;` is `©`, `&eacute;` is `é`, `&#169;` is also `©`. The **html.entities** module contains the tables that map names to characters. Most of the time `html.unescape()` is enough. Use the tables when you need to inspect or build entities yourself.

{{< part "code" "Look up entities" >}}

```python {output=auto}
from html.entities import codepoint2name, html5, name2codepoint

print(name2codepoint["copy"], chr(name2codepoint["copy"]))
print(codepoint2name[233])
print(html5["eacute;"], html5["rarr;"])

def to_entities(text: str) -> str:
    return "".join(f"&{codepoint2name[ord(c)]};" if ord(c) in codepoint2name else c for c in text)

print(to_entities("café © 2026"))
```

```text {filename="Output"}
169 ©
eacute
é →
caf&eacute; &copy; 2026
```

- `name2codepoint` maps a name (`"copy"`) to a number. `codepoint2name` does the reverse. They cover the older HTML 4 set.
- `html5` is the full HTML5 table. Its keys **end with `;`** for most names.
- Numeric codes like `&#169;` do not need a table: `chr(169)`.

{{< part "ops" "Pitfalls and checks" >}}

- The tables are for **named** entities only. Numbers (`&#x1F600;`) are handled by `html.unescape`.
- Some HTML5 names exist without a `;` for old compatibility (`&amp`). `html5` lists both forms.
- If you only write UTF-8 pages, you do not need entities. Save `é` as `é` and set `<meta charset="utf-8">`.
- For safety, use `html.escape` to write text. Do not build escaping from the tables.

```python {output=auto}
import html
from html.entities import html5

print(len(html5) > 2000)
print(html.unescape("&amp"), html.unescape("&amp;"))
```

```text {filename="Output"}
True
& &
```

{{< part "impact" "What you can do now" >}}

- Look up an entity by name or number.
- Write text as entities when needed.
- Prefer UTF-8 and `html.escape` in real pages.

{{< quiz id="ent1" q="Which table contains the full HTML5 entity set?" options="name2codepoint|html5|codepoint2name" answer="2" explain="`html.entities.html5` has all HTML5 named entities." >}}
