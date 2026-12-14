---
title: "Web Scraping Basics"
linkTitle: "Web Scraping Basics"
description: "Build a polite web scraper with the standard library that checks robots.txt, fetches pages with time-outs and retries, and extracts data from HTML."
weight: 3
---

{{< part "concept" "Why scraping is a good project" >}}

Web scraping means **fetching a web page with a program and extracting data from its HTML**. It is the best practice project for everything you learned: network calls that fail, text parsing, loops, functions and error handling. It also teaches a professional attitude: **be polite, and expect failure**.

Before you scrape anything, ask three questions:
1. **Is there an API?** If the site offers an official API or a data download, use it. It is more stable, and it is allowed.
2. **Am I allowed?** Read the site's terms of use, and its **`robots.txt`** file, which lists the paths that automated programs should not visit. Respect it. Do not collect personal data.
3. **Am I gentle?** Send a **User-Agent** that identifies you, **wait** between requests, and do not hit a server with many requests at once.

How the project works:
- **Fetch** with `urllib.request`: always set a **time-out**, and retry only **temporary** failures (server errors, network problems), but never a `404`.
- **Parse** the HTML with `html.parser.HTMLParser`, a class from the standard library that calls your methods for each start tag, each end tag and each piece of text.
- **Extract** the fields you need, and **validate** them.

To keep the project safe and repeatable, the code below scrapes a small web server that it starts itself on your own computer. The same code works on a real site, with a real address.

A polite scraper checks robots.txt, fetches with a time-out and backoff, then parses.

```mermaid
flowchart TD
  R["Read robots.txt"] --> Q{"Allowed?"}
  Q -->|no| S["Stop"]
  Q -->|yes| F["Fetch with time-out"] --> OK{"Status?"}
  OK -->|"5xx or network error"| W["Wait (backoff), retry"] --> F
  OK -->|"4xx"| X["Give up"]
  OK -->|"200"| P["Parse HTML and validate fields"]
```

{{< part "code" "Fetch politely, parse, extract" >}}

### A local test server

A server serves a catalog page, a flaky page and robots.txt, so nothing leaves your machine.

```python {output=auto}
import http.server
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

PAGE = """<html><body><h1>Catalog</h1><ul>
<li class="product"><span class="name">Pen</span> <span class="price">$1.50</span></li>
<li class="product"><span class="name">Ink &amp; Co</span> <span class="price">$4.25</span></li>
<li class="product"><span class="name">Broken</span> <span class="price">n/a</span></li>
</ul></body></html>"""

hits = {"flaky": 0}

class Handler(http.server.BaseHTTPRequestHandler):
    def reply(self, status, body, content_type="text/html"):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/robots.txt":
            self.reply(200, "User-agent: *\nDisallow: /private\n", "text/plain")
        elif self.path == "/catalog":
            self.reply(200, PAGE)
        elif self.path == "/flaky":
            hits["flaky"] += 1
            self.reply(503 if hits["flaky"] < 3 else 200, PAGE)      # fails twice, then works
        elif self.path == "/private":
            self.reply(200, "secret")
        else:
            self.reply(404, "not found")

    def log_message(self, *args):
        pass

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_port}"
USER_AGENT = "learning-scraper/1.0 (course exercise)"
pauses = []

```

### Fetch with retries

fetch retries temporary errors with a growing delay.

```python {cont=true}
def fetch(url, attempts=4, delay=0.5, sleep=pauses.append):
    for attempt in range(1, attempts + 1):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == attempts:          # 4xx never improves; give up after the last try
                raise
        except urllib.error.URLError:
            if attempt == attempts:
                raise
        sleep(delay * 2 ** (attempt - 1))                        # exponential backoff (recorded, not slept, in this demo)

```

### Parse the HTML

An HTMLParser subclass collects product names and prices.

```python {cont=true}
class ProductParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)                  # turns &amp; into &
        self.products, self._field, self._current = [], None, {}

    def handle_starttag(self, tag, attrs):
        classes = dict(attrs).get("class", "")
        if tag == "li" and "product" in classes.split():
            self._current = {}
        elif tag == "span" and classes in ("name", "price"):
            self._field = classes

    def handle_data(self, data):
        if self._field:
            self._current[self._field] = data.strip()

    def handle_endtag(self, tag):
        if tag == "span":
            self._field = None
        elif tag == "li" and self._current:
            self.products.append(self._current)
            self._current = {}

def parse_products(html):
    parser = ProductParser()
    parser.feed(html)
    products, skipped = [], 0
    for item in parser.products:
        try:
            products.append({"name": item["name"], "price": float(item["price"].lstrip("$"))})
        except (KeyError, ValueError):
            skipped += 1                                         # count what we cannot read
    return products, skipped

```

### Respect robots.txt and run the scraper

The robots file is checked first, then the pages are fetched and parsed.

```python {cont=true}
robots = urllib.robotparser.RobotFileParser(BASE + "/robots.txt")
robots.read()
print("may fetch /catalog:", robots.can_fetch(USER_AGENT, BASE + "/catalog"))
print("may fetch /private:", robots.can_fetch(USER_AGENT, BASE + "/private"))

products, skipped = parse_products(fetch(BASE + "/catalog"))
print(products, "| unreadable items:", skipped)

print("flaky page works after retries:", len(parse_products(fetch(BASE + "/flaky"))[0]) == 2, "| pauses:", pauses)

try:
    fetch(BASE + "/missing")
except urllib.error.HTTPError as error:
    print("HTTPError", error.code, "(not retried)")

server.shutdown()
server.server_close()
try:
    fetch(BASE + "/catalog", attempts=2)
except urllib.error.URLError as error:
    print("server is gone:", type(error).__name__)
```

```text {filename="Output"}
may fetch /catalog: True
may fetch /private: False
[{'name': 'Pen', 'price': 1.5}, {'name': 'Ink & Co', 'price': 4.25}] | unreadable items: 1
flaky page works after retries: True | pauses: [0.5, 1.0]
HTTPError 404 (not retried)
server is gone: URLError
```

What the output shows:
- The scraper **checks `robots.txt` first**, and it knows that `/private` is off limits.
- The flaky page failed twice with `503`, and the scraper waited with a growing pause (0.5 s, then 1 s), and then succeeded. The `404` was **not** retried.
- The item with the price `n/a` was **counted as unreadable**, not guessed.
- `&amp;` in the HTML became `&` in the data.

{{< part "ops" "Scraping responsibly and robustly" >}}

- **Rate limit yourself.** Wait between requests (at least a second for small sites), and use one request at a time. If the site answers `429 Too Many Requests`, slow down, and obey a `Retry-After` header.
- **Identify yourself.** A clear `User-Agent` with a contact address lets site owners reach you instead of blocking you.
- **Respect `robots.txt` and the terms of use.** Some data is protected by law (personal data, copyright, database rights). When in doubt, ask for permission or use an official API.
- **Cache what you fetched.** Save the pages (or ETags) so that you do not download them again while you develop the parser. It is gentler to the site, and faster for you.
- **HTML changes.** A scraper depends on the page structure. Write the extraction in one place, test it against saved pages, and **alert when extraction suddenly finds zero items**. That is the sign that the site changed.
- **Validate everything you extract.** Prices, dates and names from a page are untrusted input. Check formats and ranges, and escape them when you show or store them.
- **Time-outs on everything.** Without `timeout=`, one stuck connection can freeze your program forever.
- **JavaScript pages.** If the data is created by JavaScript in the browser, `urllib` sees only the empty shell. Look for the JSON API that the page calls (in the browser's network tab), which is better than a browser robot.
- **Do not execute or trust fetched content.** Treat HTML and text from the web as data. Never `eval` it, and be careful when you pass it to other programs (such as language models), because it can contain instructions meant to trick them.
- **Tools for bigger jobs:** `requests` or `httpx` for easier HTTP, `BeautifulSoup` or `lxml` for parsing, and `Scrapy` for crawling at scale. They solve the same problems as the code here.

| Symptom | Likely cause | First action |
|---|---|---|
| `HTTP Error 403` | The site blocks unknown clients, or you are not allowed | Check the terms and `robots.txt`, do not try to evade the block |
| `HTTP Error 429` | Too many requests | Wait longer, respect `Retry-After` |
| The scraper finds nothing | The page structure changed, or the data comes from JavaScript | Save the page and inspect it, look for an API |
| The program hangs | No time-out | Always pass `timeout=` |

{{< part "impact" "What you can do now" >}}

- Fetch pages with time-outs, a clear User-Agent, backoff and retries for temporary failures only.
- Parse HTML with `HTMLParser`, extract and validate fields, and count what you cannot read.
- Decide whether scraping is allowed, necessary and gentle enough, and know when to use an API.

{{< callout type="exercise" title="Exercise: Extract links from a page" >}}
Write `extract_links(html, base_url)` that returns a **sorted list of unique absolute URLs** from the `href` attributes of `<a>` tags, using `urllib.parse.urljoin`. Remove `#fragment` parts (`urldefrag`), ignore links that are not `http` or `https` (such as `mailto:` and `javascript:`), and keep only links on the **same host** as `base_url`. Use `HTMLParser`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlparse

class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)

def extract_links(html: str, base_url: str) -> list[str]:
    parser = LinkParser()
    parser.feed(html)
    host = urlparse(base_url).netloc
    links = set()
    for href in parser.hrefs:
        url, _ = urldefrag(urljoin(base_url, href))
        parts = urlparse(url)
        if parts.scheme in ("http", "https") and parts.netloc == host:
            links.add(url)
    return sorted(links)

html = """
<a href="/about">About</a> <a href="/about#team">Team</a> <a href="docs/intro.html">Docs</a>
<a href="https://other.example/x">Other site</a> <a href="mailto:a@example.org">Mail</a>
<a href="javascript:alert(1)">Bad</a> <a name="no-href">anchor</a> <a href="https://example.org/contact">Contact</a>
"""
assert extract_links(html, "https://example.org/guide/") == [
    "https://example.org/about",
    "https://example.org/contact",
    "https://example.org/guide/docs/intro.html",
]
assert extract_links("", "https://example.org/") == []
print(extract_links(html, "https://example.org/guide/"))
```

</details>

{{< quiz id="scrape1" q="What should you check before you scrape a website?" options="Whether an API exists, the terms of use and robots.txt|Only the page title|Nothing, public pages are always allowed" answer="0" explain="Check for an official API, read the terms and robots.txt, and scrape gently with delays." >}}

**Further reading**

- [Python Library: urllib.request](https://docs.python.org/3/library/urllib.request.html)
- [Python Library: html.parser](https://docs.python.org/3/library/html.parser.html)
- [RFC 9309: Robots Exclusion Protocol](https://www.rfc-editor.org/rfc/rfc9309)
