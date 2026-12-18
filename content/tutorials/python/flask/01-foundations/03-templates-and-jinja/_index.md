---
title: "Templates and Jinja2"
linkTitle: "Templates and Jinja2"
description: "Render HTML safely with Jinja2: inheritance, autoescaping and XSS, filters and context processors, server-side template injection, and streaming large pages."
weight: 3
---

{{< part "concept" "A template is code that handles untrusted data" >}}

Flask renders HTML with **Jinja2**. A template is text with `{{ expression }}` for output, `{% statement %}` for control flow and `{# comment #}`. `render_template("page.html", **context)` loads the file from the `templates` folder, renders it with the context, and returns a string.

Four ideas matter more than the syntax:

- **Inheritance and composition.** A `base.html` declares `{% block content %}{% endblock %}`, pages `{% extends "base.html" %}` and fill the blocks, and **macros** (`{% macro field(name) %}`) and `{% include %}` remove repetition. This keeps layout in one place.
- **Autoescaping.** For `.html`, `.htm`, `.xml` and `.xhtml` templates, Flask turns on autoescaping, so `<` becomes `&lt;`. This is your main defence against **cross-site scripting (XSS)**. You opt out per value with `|safe` or by wrapping in `markupsafe.Markup`, and every opt-out is a place where a vulnerability can come in. Escaping is also *context dependent*: an HTML-escaped value is not safe inside a `<script>` block or an unquoted attribute. Use `|tojson` to put data in JavaScript, and always quote attributes.
- **Extension points.** Filters (`{{ price|money }}`), globals, tests and **context processors** (functions that add variables to every template) let templates call small, pure helpers. Keep logic in Python and keep templates about presentation.
- **Server-side template injection (SSTI).** The template *source* must never come from users. `render_template_string(f"Hello {name}")` makes `name` part of the template, so input such as `{{ config }}` or `{{ 7*7 }}` is executed, and attackers can usually reach the whole Python runtime from there. Pass user data as **context**, never as source.

Flask also supports **streaming** a template with `stream_template`, which sends the first bytes before the whole page is rendered. That helps large reports and pages where the first part is available early.

```mermaid
flowchart LR
  D["Untrusted data"] --> C["Template context"]
  T["Template source (trusted files)"] --> J["Jinja2 environment: autoescape on"]
  C --> J
  J --> H["HTML with escaped values"]
  D -.->|"never"| T
```

{{< part "code" "A page, an XSS attempt and an injection attempt" >}}

### Inheritance and a macro

The templates are written to a temporary folder, as they would sit in a `templates` directory. The base template defines a block, the page extends it, and a macro renders a list item. `trim_blocks` and `lstrip_blocks` keep the output tidy.

```python {output=auto}
import tempfile
from pathlib import Path
from flask import Flask, render_template, render_template_string, request, stream_template, stream_with_context

folder = Path(tempfile.mkdtemp())
(folder / "base.html").write_text("""<!doctype html>
<title>{% block title %}Shop{% endblock %}</title>
<nav>{{ site_name }}</nav>
{% block content %}{% endblock %}
""")
(folder / "macros.html").write_text("""{% macro item(product) -%}
<li class="{{ 'low' if product.stock < 5 else 'ok' }}">{{ product.name }}: {{ product.price|money }}</li>
{%- endmacro %}""")
(folder / "products.html").write_text("""{% extends "base.html" %}
{% from "macros.html" import item %}
{% block title %}Products ({{ products|length }}){% endblock %}
{% block content %}
<h1>{{ heading }}</h1>
<ul>
{% for product in products %}
{{ item(product) }}
{% else %}
<li>No products</li>
{% endfor %}
</ul>
{% endblock %}
""")

(folder / "report.html").write_text("""<h1>{{ heading }}</h1>
{% for row in rows %}
<p>{{ row.name }}</p>
{% endfor %}
""")

app = Flask(__name__, template_folder=str(folder))
app.jinja_env.trim_blocks = True
app.jinja_env.lstrip_blocks = True
```

### Filters, globals and context processors

A filter formats a value, and a context processor adds `site_name` to every template. They are registered before the first request. Keeping them small and pure makes them easy to test.

```python {cont=true}
@app.template_filter("money")
def money(cents):
    return f"${cents / 100:,.2f}"

@app.context_processor
def inject_site():
    return {"site_name": "Backend Shop"}

@app.get("/products")
def products():
    items = [
        {"name": "Keyboard", "price": 4999, "stock": 12},
        {"name": request.args.get("name", "Mouse"), "price": 1999, "stock": 3},
    ]
    return render_template("products.html", heading="Catalog", products=items)

@app.get("/big")
def big():
    def rows():
        for n in range(1, 4):
            yield {"name": f"Item {n}", "price": n * 100, "stock": n}
    return app.response_class(stream_with_context(stream_template("report.html", heading="Streamed", rows=rows())), mimetype="text/html")

page = app.test_client().get("/products").get_data(as_text=True)
print(page)
```

### Autoescaping stops script injection

The `name` parameter comes from the query string. Because the template does not use `|safe`, the markup is escaped and the browser shows text, not a script.

```python {cont=true}
attack = '<script>alert(1)</script>'
page = app.test_client().get("/products", query_string={"name": attack}).get_data(as_text=True)
print([line for line in page.splitlines() if "script" in line])
```

### Where escaping stops helping

Marking a value safe, or placing it in a JavaScript context, turns the protection off. This step shows both the dangerous version and the safe `tojson` version, rendered from trusted template strings, so you can see the difference.

```python {cont=true}
from markupsafe import Markup, escape

name = '</script><script>alert(1)</script>'
with app.test_request_context():
    unsafe = render_template_string("<p>{{ value|safe }}</p>", value=name)
    escaped = render_template_string("<p>{{ value }}</p>", value=name)
    in_js = render_template_string("<script>const user = {{ value|tojson }};</script>", value=name)
print(unsafe)
print(escaped)
print(in_js)
print(escape("<b>"), Markup("<b>") + "<i>", Markup("<b>%s</b>") % "<i>")
```

### Server-side template injection

Here user input becomes part of the template source. The first call lets the expression run, and the second passes the same text as context. In a real attack the expression would read `config` or walk to Python objects, so treat template strings as code.

```python {cont=true}
user_input = "{{ 7 * 7 }} {{ config['SECRET_KEY'] }}"
app.config["SECRET_KEY"] = "do-not-leak"
with app.test_request_context():
    vulnerable = render_template_string("Hello " + user_input)
    safe = render_template_string("Hello {{ name }}", name=user_input)
print("vulnerable:", vulnerable)
print("safe      :", safe)
```

### Stream a large page

The `/big` route registered earlier uses `stream_template`, which returns a generator, so the first chunk reaches the client before the whole page is finished. It is wrapped in `stream_with_context` so that `request` stays available while the generator runs. A streamed template cannot call `|length` on a generator, so it uses a simpler `report.html` that only loops over the rows.

```python {cont=true}
response = app.test_client().get("/big", buffered=False)
chunks = list(response.response)
print(len(chunks) > 1, b"Item 3" in b"".join(chunks))
```

```text {filename="Output"}
<!doctype html>
<title>Products (2)</title>
<nav>Backend Shop</nav>
<h1>Catalog</h1>
<ul>
<li class="ok">Keyboard: $49.99</li>
<li class="low">Mouse: $19.99</li>
</ul>

['<li class="low">&lt;script&gt;alert(1)&lt;/script&gt;: $19.99</li>']
<p></script><script>alert(1)</script></p>
<p>&lt;/script&gt;&lt;script&gt;alert(1)&lt;/script&gt;</p>
<script>const user = "\u003c/script\u003e\u003cscript\u003ealert(1)\u003c/script\u003e";</script>
&lt;b&gt; <b>&lt;i&gt; <b>&lt;i&gt;</b>
vulnerable: Hello 49 do-not-leak
safe      : Hello {{ 7 * 7 }} {{ config[&#39;SECRET_KEY&#39;] }}
True True
```

### Read the results

- The page extended the base template, set the title block from the number of products, and used the macro. The low-stock product got the `low` class, and the `money` filter formatted cents as dollars.
- `site_name` appeared in the navigation without the view passing it, because the context processor adds it to every template.
- The script tag in the query string came out as `&lt;script&gt;...`, so the browser shows text.
- With `|safe` the markup stayed live, the default escaped it, and in JavaScript `|tojson` produced a valid string literal with `<` and `>` escaped as `<`, which stops the `</script>` break-out.
- The injected expression `{{ 7 * 7 }}` was **evaluated** (`49`) and the secret key was printed when the input was concatenated into the source. When it was passed as context, the same text stayed inert.
- The streamed page arrived as several chunks, and the last row was present.

{{< part "ops" "Template safety and performance" >}}

- **Keep autoescape on** and review every use of `|safe` and `Markup`. Prefer sanitizing HTML with a library (for example `nh3` or `bleach`) when you must render user-supplied HTML.
- **Never build template source from request data.** Search the codebase for `render_template_string` and for string concatenation near it. Treat any hit as a security finding.
- **Use `|tojson` for data in scripts** and put JSON in `<script type="application/json">` or a `data-` attribute. Add a **Content Security Policy** (see the security module) so that injected scripts cannot run.
- **Cache compiled templates.** Jinja caches templates and checks file changes only when `TEMPLATES_AUTO_RELOAD` is on (debug). Leave it off in production. Consider `app.jinja_env.auto_reload = False` explicitly, and render with a few, large templates instead of many tiny includes in hot loops.
- **Keep queries out of templates.** A template that touches `order.customer.name` in a loop triggers lazy loads (N+1 queries) that no one sees in the view. Load what the page needs in the view.
- **Separate templates from content you localize.** Use Flask-Babel (`gettext`) for text, and keep `{% trans %}` blocks short.
- **Test templates.** Render them with the test client and assert on text, not markup details, and add a test that user-controlled strings are escaped.

| Symptom | Likely cause | First action |
|---|---|---|
| `TemplateNotFound` | Wrong folder or a blueprint template name clash | Check `template_folder`, and the lookup order of app and blueprint folders |
| Stray `<` text visible on the page | A value was escaped twice (`escape` in Python plus autoescape) | Pass raw values, and let the template escape once |
| Script runs from a user comment | `|safe` or `Markup` on user data | Remove `|safe`, sanitize with an allow-list library |
| Page is slow with many rows | Lazy loads or large loops in the template | Eager-load in the view, paginate, or stream |

{{< part "impact" "What you can do now" >}}

- Build pages with inheritance, macros, filters and context processors.
- Explain autoescaping, and where it does not protect you (`|safe`, JavaScript, attributes).
- Recognise and prevent server-side template injection.
- Stream large responses and keep database access out of templates.

{{< callout type="exercise" title="Exercise: A safe comments page" >}}
Build an app with a template folder in a temporary directory and a template `comments.html` that renders a list of `{author, text}` dictionaries as `<li><b>author</b>: text</li>`. Add a filter `shout` that upper-cases a string and adds an exclamation mark. Render the comment `{"author": "eve", "text": "<img src=x onerror=alert(1)>"}` and assert that the output contains `&lt;img` and does not contain `<img`, that the filter works in the template (`{{ author|shout }}` gives `EVE!`), and that `render_template_string("{{ x }}", x="{{ 7*7 }}")` returns `{{ 7*7 }}` unchanged.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import tempfile
from pathlib import Path

from flask import Flask, render_template, render_template_string

folder = Path(tempfile.mkdtemp())
(folder / "comments.html").write_text(
    "<ul>{% for c in comments %}<li><b>{{ c.author|shout }}</b>: {{ c.text }}</li>{% endfor %}</ul>"
)
app = Flask(__name__, template_folder=str(folder))

@app.template_filter("shout")
def shout(value):
    return value.upper() + "!"

with app.test_request_context():
    html = render_template("comments.html", comments=[{"author": "eve", "text": "<img src=x onerror=alert(1)>"}])
    assert "&lt;img" in html and "<img" not in html
    assert "EVE!" in html
    assert render_template_string("{{ x }}", x="{{ 7*7 }}") == "{{ 7*7 }}"
```

</details>

{{< quiz id="fl13a" q="A view calls render_template_string('Hello ' + name) with name from the URL. What is the risk?" options="Server-side template injection: the input runs as template code|Only a slower render|Nothing, autoescape protects it" answer="0" explain="Autoescape protects values, not source. Input in the source can run expressions and reach the Python runtime. Pass it as context instead." >}}

{{< quiz id="fl13b" q="How do you put a Python value into a script block safely?" options="Use the tojson filter|Use the safe filter|Wrap it in quotes by hand" answer="0" explain="tojson produces a valid JavaScript literal and escapes characters such as < and >, so the value cannot close the script tag." >}}

**Further reading**

- [Jinja documentation: Template Designer Documentation](https://jinja.palletsprojects.com/en/stable/templates/) and [Sandbox](https://jinja.palletsprojects.com/en/stable/sandbox/)
- [Flask documentation: Templates](https://flask.palletsprojects.com/en/stable/templating/) and [Security considerations](https://flask.palletsprojects.com/en/stable/web-security/)
- [OWASP Cheat Sheet Series: Cross Site Scripting Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html)
- [PortSwigger Web Security Academy: Server-side template injection](https://portswigger.net/web-security/server-side-template-injection)
- Dafydd Stuttard and Marcus Pinto, *The Web Application Hacker's Handbook*, 2nd edition (Wiley, 2011).
- Miguel Grinberg, *Flask Web Development*, 2nd edition (O'Reilly, 2018), the chapter on templates.
