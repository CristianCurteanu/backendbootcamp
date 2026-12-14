---
title: "String Manipulations"
linkTitle: "String Manipulations"
description: "Learn how strings work in Python: indexing, slicing, the most useful methods, f-string formatting, Unicode and bytes, and how to build text without bugs."
weight: 5
---

{{< part "concept" "Why strings need care" >}}

Text is everywhere in a backend: names, URLs, log lines, JSON, SQL, headers. A Python **string** (`str`) is an **immutable sequence of Unicode characters**. Because it is a sequence, indexing (`s[0]`) and slicing (`s[1:4]`) work as with lists. Because it is immutable, every "change" creates a **new** string.

You will use these tools every day:
- **Split and join:** `"a,b".split(",")` makes a list, and `", ".join(items)` builds a string from a list.
- **Clean:** `strip()`, `lower()`, `casefold()`, `replace()`.
- **Test and search:** `startswith`, `endswith`, `in`, `find`, `isdigit`.
- **Format:** f-strings, `f"{price:.2f}"`.

A very important distinction: a `str` is **text**, and `bytes` is **raw data** (what is stored in files and sent over the network). You convert with `encode()` and `decode()` and an **encoding**, almost always **UTF-8**. Most "strange character" bugs come from mixing the two or using the wrong encoding.

{{< part "code" "Slice, clean, split and format" >}}

```python {output=auto}
s = "  Backend Bootcamp  "
clean = s.strip()
print(repr(clean), clean.lower(), clean.upper(), len(clean))
print(clean[0], clean[-1], clean[:7], clean[8:], clean[::-1])
print(clean.replace("Bootcamp", "Academy"), clean.startswith("Back"), "boot" in clean.lower())
print(clean.find("Boot"), clean.find("xyz"), clean.count("o"))

csv_line = "ann,36,london"
name, age, city = csv_line.split(",")
print(name, int(age), city.title())
print(" | ".join(["a", "b", "c"]))
print("a b  c".split(), "a,b,c".split(",", 1), "line1\nline2".splitlines())

price = 4.5
print(f"{name:>6}|{price:08.2f}|{age!r}|{len(name)=}")
print("%s is %d" % (name, 36), "{} is {}".format(name, 36))      # older styles you will see in old code

try:
    clean[0] = "b"
except TypeError as error:
    print("TypeError:", error)
```

```text {filename="Output"}
'Backend Bootcamp' backend bootcamp BACKEND BOOTCAMP 16
B p Backend Bootcamp pmactooB dnekcaB
Backend Academy True True
8 -1 2
ann 36 London
a | b | c
['a', 'b', 'c'] ['a', 'b,c'] ['line1', 'line2']
   ann|00004.50|'36'|len(name)=3
ann is 36 ann is 36
TypeError: 'str' object does not support item assignment
```

Strings versus bytes, and Unicode:

```python {output=auto}
text = "café ☕"
data = text.encode("utf-8")
print(len(text), len(data), data)
print(data.decode("utf-8") == text)

try:
    data.decode("ascii")
except UnicodeDecodeError as error:
    print("UnicodeDecodeError:", error.reason)
print(data.decode("ascii", errors="replace"))

import unicodedata
composed = "é"                               # é as one character
decomposed = "é"                            # e followed by a combining accent
print(composed == decomposed, unicodedata.normalize("NFC", decomposed) == composed)
print("STRASSE".casefold() == "straße".casefold())

parts = []
for number in range(5):
    parts.append(str(number))                      # collect pieces in a list...
print("-".join(parts))                             # ...and join once at the end
```

```text {filename="Output"}
6 9 b'caf\xc3\xa9 \xe2\x98\x95'
True
UnicodeDecodeError: ordinal not in range(128)
caf�� ���
False True
True
0-1-2-3-4
```

- `len(text)` counts **characters**, `len(data)` counts **bytes**. They differ for non-ASCII text.
- Two strings can look the same and be different. **Normalise** text (`unicodedata.normalize`) before you compare names or use them as keys.

{{< part "ops" "Strings in real programs" >}}

- **Always state the encoding.** Open files with `open(path, encoding="utf-8")`, and decode network data explicitly. The default encoding depends on the system, which causes "works on my machine" bugs.
- **Do not build SQL, HTML or shell commands with f-strings from user input.** This is how **injection attacks** work. Use parameterised queries, a template engine that escapes, and `subprocess.run([...])` with a list.
- **Build large strings with `join`, not `+=` in a loop.** Each `+=` can copy the whole string. Collect the pieces in a list and call `"".join(parts)` once.
- **Case-insensitive comparison:** use `casefold()` and not `lower()`, and normalise Unicode first for names and identifiers.
- **Do not log secrets.** A string with a password that you format into a log line is stored for a long time. Mask it (`"****" + token[-4:]`).
- **Limit the size** of text from outside before you process it. A 2 GB "name" is a way to exhaust memory.
- **Regular expressions** (`re`) are for patterns that methods cannot express. For simple jobs, `split`, `startswith` and `in` are faster and easier to read.

| Symptom | Likely cause | First action |
|---|---|---|
| `UnicodeDecodeError` | The bytes are not in the encoding you assumed | Check the source encoding, use UTF-8 |
| Two equal-looking strings are not equal | Different Unicode forms, or invisible spaces | Normalise, then `strip()` |
| A slow loop that builds a string | `+=` in a loop | Use `join` |
| `TypeError: 'str' object does not support item assignment` | Strings are immutable | Build a new string |

{{< part "impact" "What you can do now" >}}

- Slice, clean, split, join and format strings, and read the common methods.
- Separate text from bytes, and encode and decode on purpose.
- Avoid injection, encoding and performance problems when you build text.

{{< callout type="exercise" title="Exercise: Make a URL slug" >}}
Write `slugify(title)` that turns a title into a URL slug: lower case, letters and digits only, with other runs of characters replaced by one `-`, and no `-` at the start or the end. `"  Hello, World! 2025 "` becomes `"hello-world-2025"`. Use string methods and a loop (or `re.sub`), and make sure that a title with no letters gives an empty string.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import re

def slugify(title: str) -> str:
    lowered = title.casefold()
    slug = re.sub(r"[^a-z0-9]+", "-", lowered)
    return slug.strip("-")

assert slugify("  Hello, World! 2025 ") == "hello-world-2025"
assert slugify("Python -- 101") == "python-101"
assert slugify("---") == ""
assert slugify("") == ""
assert slugify("Already-a-slug") == "already-a-slug"
print(slugify("Backend Bootcamp: Strings & Bytes"))
```

</details>

{{< quiz id="str1" q="What is the best way to build one large string from thousands of pieces?" options="Collect the pieces in a list and call join once|Use += in a loop|Use a for loop over characters" answer="0" explain="join builds the result once. Repeated += can copy the growing string many times." >}}

**Further reading**

- [Python Tutorial: Strings](https://docs.python.org/3/tutorial/introduction.html#strings)
- [Python Library: String methods](https://docs.python.org/3/library/stdtypes.html#string-methods)
- [Python Howto: Unicode](https://docs.python.org/3/howto/unicode.html)
