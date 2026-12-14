---
title: 'HyperText Markup Language support'
description: 'Escape and unescape HTML text with the html module to prevent cross-site scripting, and know when a template engine does it for you.'
linkTitle: 'HyperText Markup Language support'
weight: 1
---

{{< part "concept" "Why escape HTML" >}}

If you put user text into a web page as it is, a user can write `<script>` and run code in other people's browsers. This is **cross-site scripting (XSS)**, a very common security bug. **Escaping** replaces the special characters (`<`, `>`, `&`, quotes) with safe codes, so the browser shows them as text.

The **html** module has two functions for this: `escape` and `unescape`.

{{< part "code" "Escape and unescape" >}}

```python {output=auto}
import html

user_text = '<script>alert("hi")</script> & more'
safe = html.escape(user_text)
print(safe)
print(html.unescape(safe) == user_text)
print(html.unescape("caf&eacute; &#169; &amp;lt;"))

comment = 'He said "hello"'
print(f'<input value="{html.escape(comment, quote=True)}">')
```

```text {filename="Output"}
&lt;script&gt;alert(&quot;hi&quot;)&lt;/script&gt; &amp; more
True
café © &lt;
<input value="He said &quot;hello&quot;">
```

- `html.escape(text)` changes `&`, `<`, `>`, and by default `"` and `'`.
- `html.unescape(text)` converts codes back to characters. It understands all HTML5 names, like `&eacute;`.
- Keep `quote=True` (the default) when you put text inside an **attribute**.

{{< part "ops" "Pitfalls and checks" >}}

- **Escape at output time**, once, in the place where you write HTML. Do not store escaped text in the database.
- Escaping twice shows `&amp;lt;` to users. Template engines (Jinja2, Django) escape automatically, so do not escape again.
- Escaping is for HTML text and attributes. It does **not** make text safe inside `<script>`, CSS or URLs. Each place needs its own encoding.
- Never use `unescape` on user text and then insert the result into a page.

```python {output=auto}
import html

once = html.escape("<b>")
print(once, html.escape(once))
```

```text {filename="Output"}
&lt;b&gt; &amp;lt;b&amp;gt;
```

{{< part "impact" "What you can do now" >}}

- Escape user text before it goes into HTML.
- Avoid double escaping.
- Know which contexts need other encoding.

{{< quiz id="html1" q="When should you escape user text for HTML?" options="When you save it|When you write it into the page|Never" answer="2" explain="Escape at output time, in the HTML context where the text appears." >}}
