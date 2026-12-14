---
title: 'Internationalization services'
description: 'Format numbers, currency and dates by local rules with locale, and learn its limits in web servers. Use Babel for multi-language web apps.'
linkTitle: 'Internationalization services'
weight: 2
---

{{< part "concept" "Why locale" >}}

Numbers and dates look different around the world: `1,234.50` in the USA, `1.234,50` in Germany, `1 234,50` in France. The **locale** module formats text by the rules of a language and country, using the **operating system's** locale data.

It has a big limit: the locale is a **global setting of the process**, not per user. That makes it unsuitable for a web server that serves many languages at once.

{{< part "code" "Format by locale rules" >}}

```python {output=auto}
import locale

locale.setlocale(locale.LC_ALL, "C")          # the neutral locale, always available
conv = locale.localeconv()
print(repr(conv["decimal_point"]), repr(conv["thousands_sep"]))
print(locale.format_string("%.2f", 1234567.891, grouping=True))
print(locale.atof("12.5") + 1)
```

```text {filename="Output"}
'.' ''
1234567.89
13.5
```

On a system that has the `de_DE.UTF-8` locale installed, the same call shows German rules (not run here, because locales differ from machine to machine):

```python {norun=true}
import locale

locale.setlocale(locale.LC_ALL, "de_DE.UTF-8")
print(locale.format_string("%.2f", 1234567.891, grouping=True))   # 1.234.567,89
print(locale.currency(19.9, grouping=True))                        # 19,90 €
```

- `setlocale(category, name)` switches the rules. `"C"` is the neutral one. `""` uses the user's environment.
- `format_string` formats numbers with the **decimal point** and **grouping** of that locale.
- `atof` reads a number written in the locale's format.

{{< part "ops" "Pitfalls and checks" >}}

- `setlocale` raises `locale.Error` if the locale is not installed. In Docker images, install it (for example the `locales` package) or catch the error.
- It is **process-wide and not thread-safe**. Do not call it per request in a server.
- For **multi-language web apps and APIs**, use **Babel**: `babel.numbers.format_decimal(1234.5, locale="de_DE")` and `babel.dates.format_date(...)`. It does not depend on system locales and is safe for many users.
- Store and send numbers in a neutral format (JSON numbers, ISO 8601 dates). Format them **only** at the edge, for display.
- Sorting text correctly for a language needs `locale.strxfrm`, and it also depends on the installed locale.

| Need | Use |
|---|---|
| One-user command-line tool | `locale` |
| Web app with many languages | Babel |
| Data exchange | Neutral formats (JSON, ISO 8601) |

{{< part "impact" "What you can do now" >}}

- Format and read numbers by locale rules.
- Explain why `locale` is wrong for per-request formatting.
- Choose Babel for web applications.

{{< quiz id="loc1" q="Why is locale a poor fit for a multi-user web server?" options="It is a global, process-wide setting|It is too fast|It needs a database" answer="1" explain="One request could change the locale for all other requests." >}}
