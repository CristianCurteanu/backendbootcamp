---
title: 'Simple HTML and XHTML parser'
description: 'This page repeats the html.parser lesson. Read the main lesson to extract links, text and attributes from HTML.'
linkTitle: 'Simple HTML and XHTML parser'
weight: 1
canonical: '/python/python-standard-library/13-internet-data-handling/02-html-parser/'
---

{{< part "concept" "This topic has one main lesson" >}}

The HTML parser is part of **Internet Data Handling**. The full lesson is there:

- [Simple HTML and XHTML parser](/python/python-standard-library/13-internet-data-handling/02-html-parser/): subclass `HTMLParser`, collect links and text, and choose a library for messy pages.

{{< part "code" "The idea in ten lines" >}}

```python {output=auto}
from html.parser import HTMLParser

class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a" and (href := dict(attrs).get("href")):
            self.found.append(href)

parser = Links()
parser.feed('<p><a href="/one">1</a> <a href="/two">2</a></p>')
print(parser.found)
```

```text {filename="Output"}
['/one', '/two']
```

- Override `handle_starttag`, `handle_endtag` and `handle_data`.
- Call `feed()` with the HTML text.

{{< part "ops" "Pitfalls" >}}

- The parser builds no tree. Track state yourself.
- Check link schemes before you open them.

| Symptom | Likely cause | First action |
|---|---|---|
| Missing text | `handle_data` called in pieces | Join the pieces |

{{< part "impact" "What you can do now" >}}

- Extract links from HTML.
- Find the main lesson when you need more.

{{< quiz id="pt1" q="Which method sees the tag name and attributes?" options="handle_starttag|handle_data|handle_comment" answer="1" explain="`handle_starttag(tag, attrs)` receives them." >}}
