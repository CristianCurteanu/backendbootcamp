---
title: 'Simple HTML and XHTML parser'
description: 'Extract links, text and attributes from HTML with html.parser. Subclass HTMLParser, handle tags and data, and know when to use another library.'
linkTitle: 'Simple HTML and XHTML parser'
weight: 2
---

{{< part "concept" "Why html.parser" >}}

Sometimes you must read HTML: find all links, collect headings, check a page's title. Regular expressions fail on HTML. **html.parser** reads HTML as a stream of events: start tag, text, end tag. You react to the events you care about.

It is small, safe and has no dependencies. For messy real-world pages or CSS selectors, `BeautifulSoup` or `lxml` is easier.

{{< part "code" "Collect links and headings" >}}

```python {output=auto}
from html.parser import HTMLParser

class PageReader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.headings: list[str] = []
        self._in_h1 = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)
        elif tag == "h1":
            self._in_h1 = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "h1":
            self._in_h1 = False

    def handle_data(self, data: str) -> None:
        if self._in_h1 and data.strip():
            self.headings.append(data.strip())

page = """
<html><body>
  <h1>Backend &amp; Bootcamp</h1>
  <p>Read <a href="/python/">Python</a> or <a href="/tools/">tools</a>.</p>
  <a name="anchor-without-href">x</a>
</body></html>
"""

reader = PageReader()
reader.feed(page)
reader.close()
print(reader.links)
print(reader.headings)
```

```text {filename="Output"}
['/python/', '/tools/']
['Backend & Bootcamp']
```

- `feed(text)` sends HTML to the parser. You can call it many times with pieces.
- `handle_starttag`, `handle_endtag` and `handle_data` are the methods you override.
- `attrs` is a list of `(name, value)` pairs. A value can be `None` (an attribute with no value).
- By default `convert_charrefs=True`, so `&amp;` arrives as `&`.

{{< part "ops" "Pitfalls and checks" >}}

- The parser does **not** build a tree. You must track state yourself, like `_in_h1` above.
- `handle_data` can be called several times for one piece of text. Join the parts if you need whole text.
- Never trust links from a page you did not write. Check the scheme (`https`) before you open them.
- Call `close()` at the end to flush the last data.

| Need | Use |
|---|---|
| A few tags, no dependencies | `html.parser` |
| CSS selectors, broken HTML | BeautifulSoup |
| Speed on large documents | `lxml` |

{{< part "impact" "What you can do now" >}}

- Extract links and text from HTML.
- Track state while parsing events.
- Choose between `html.parser` and a library.

{{< quiz id="hp1" q="Which method receives the text between tags?" options="handle_data|handle_text|handle_body" answer="1" explain="`handle_data` is called with the text content." >}}
