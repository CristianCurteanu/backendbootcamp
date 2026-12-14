---
title: 'Multilingual internationalization services'
description: 'Translate your program''s messages with gettext. Mark text with _(), load a catalog, handle plurals and know the workflow for .po and .mo files.'
linkTitle: 'Multilingual internationalization services'
weight: 1
---

{{< part "concept" "Why gettext" >}}

If your users speak many languages, messages must not be written into the code as fixed text. With **gettext** you mark each message with `_()`. Translators work in `.po` files, and at run time the program loads the right translation for the user's language.

Marking messages early is cheap. Adding it later to a big code base is expensive.

{{< part "code" "Mark, translate and pluralize" >}}

```python {output=auto}
import gettext

class Catalog(gettext.NullTranslations):
    """A small in-memory translation, to show the idea without .mo files."""

    def __init__(self, messages: dict[str, str], plurals: dict[str, tuple[str, str]]) -> None:
        super().__init__()
        self.messages = messages
        self.plurals = plurals

    def gettext(self, message: str) -> str:
        return self.messages.get(message, message)

    def ngettext(self, singular: str, plural: str, n: int) -> str:
        one, many = self.plurals.get(singular, (singular, plural))
        return one if n == 1 else many

ro = Catalog(
    {"Welcome": "Bun venit", "Save": "Salvează"},
    {"%d file": ("%d fișier", "%d fișiere")},
)

_ = ro.gettext
print(_("Welcome"), "|", _("Save"), "|", _("Not translated"))
print(ro.ngettext("%d file", "%d files", 1) % 1)
print(ro.ngettext("%d file", "%d files", 5) % 5)

english = gettext.NullTranslations()
print(english.gettext("Welcome"))
```

```text {filename="Output"}
Bun venit | Salvează | Not translated
1 fișier
5 fișiere
Welcome
```

- `_("text")` returns the translation, or the **original text** if none exists.
- `ngettext(singular, plural, n)` picks the right form for a number. Never build plurals with `+ "s"`.
- Real programs load catalogs from files:

```python {norun=true}
import gettext

translation = gettext.translation("app", localedir="locale", languages=["ro"], fallback=True)
_ = translation.gettext
print(_("Welcome"))
```

The usual workflow (commands are not run here):

```bash
xgettext -o locale/app.pot app.py                          # 1. extract messages to a template
msginit -i locale/app.pot -l ro -o locale/ro/LC_MESSAGES/app.po   # 2. create a translation file
msgfmt locale/ro/LC_MESSAGES/app.po -o locale/ro/LC_MESSAGES/app.mo  # 3. compile to .mo
```

{{< part "ops" "Pitfalls and checks" >}}

- Use `fallback=True` so a missing catalog shows English, not an error.
- Do not **join** translated pieces (`_("Hello") + name`). Word order differs between languages. Use placeholders: `_("Hello, %(name)s") % {"name": name}`.
- Do not put variables inside `_()`: `_(f"Hello {name}")` cannot be extracted. Mark the fixed text.
- Plural rules differ: some languages have more than two forms. `ngettext` handles this from the catalog.
- For web apps, Babel (extraction, `.po` tools) and framework support (Django, Flask-Babel) build on gettext.

{{< part "impact" "What you can do now" >}}

- Mark text for translation and handle plurals.
- Explain the `.pot`, `.po` and `.mo` workflow.
- Avoid the common translation mistakes.

{{< quiz id="gt1" q="Which function chooses singular or plural?" options="ngettext|gettext|plural" answer="1" explain="`ngettext(singular, plural, n)` selects the right form for n." >}}
