---
title: "Working with CSV and JSON Files"
linkTitle: "Working with CSV and JSON Files"
description: "Learn to read and write CSV and JSON with the csv and json modules, convert between the two, and handle types, quoting and bad data safely."
weight: 3
---

{{< part "concept" "Why CSV and JSON" >}}

Two text formats carry most of the data that a backend exchanges with spreadsheets, other systems and APIs:

- **CSV** (comma-separated values) is a **table**: one record per line, fields separated by commas. It is simple, small, and opens in every spreadsheet. But it has **no types** (everything is text), and fields that contain commas, quotes or line breaks need **quoting**.
- **JSON** stores **nested data**: objects (`{}`), arrays (`[]`), strings, numbers, `true`, `false` and `null`. It is the language of web APIs. It maps directly to Python: `dict`, `list`, `str`, `int`/`float`, `bool`, `None`.

Never split CSV lines with `line.split(",")`. A value like `"Smith, John"` contains a comma, and the standard **`csv` module** handles this correctly. For JSON, use the **`json` module**: `json.loads(text)` and `json.dumps(obj)` for strings, `json.load(file)` and `json.dump(obj, file)` for files.

`csv.DictReader` and `csv.DictWriter` use the **header row** as field names, so each row is a dictionary. Remember that CSV values are **all strings**, so convert numbers yourself.

{{< part "code" "Read, write and convert" >}}

```python {output=auto}
import csv
import json
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    csv_path = Path(folder, "products.csv")
    rows = [
        {"name": "Pen", "price": "1.50", "note": "blue, fine"},      # a comma inside a field
        {"name": "Ink", "price": "4.00", "note": 'says "refill"'},   # quotes inside a field
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as file:   # newline="" is required for csv
        writer = csv.DictWriter(file, fieldnames=["name", "price", "note"])
        writer.writeheader()
        writer.writerows(rows)
    print(csv_path.read_text(encoding="utf-8"), end="")

    with open(csv_path, newline="", encoding="utf-8") as file:
        products = list(csv.DictReader(file))
    print(products[0])
    print(type(products[0]["price"]).__name__, float(products[0]["price"]) * 2)

    json_path = Path(folder, "products.json")
    typed = [{**row, "price": float(row["price"])} for row in products]        # convert the text to numbers
    with open(json_path, "w", encoding="utf-8") as file:
        json.dump(typed, file, indent=2, sort_keys=True)
    print(json_path.read_text(encoding="utf-8").splitlines()[:5])

    with open(json_path, encoding="utf-8") as file:
        loaded = json.load(file)
    print(loaded == typed, loaded[1]["price"])
```

```text {filename="Output"}
name,price,note
Pen,1.50,"blue, fine"
Ink,4.00,"says ""refill"""
{'name': 'Pen', 'price': '1.50', 'note': 'blue, fine'}
str 3.0
['[', '  {', '    "name": "Pen",', '    "note": "blue, fine",', '    "price": 1.5']
True 4.0
```

JSON has a few limits. Python objects that JSON does not know must be converted, and bad input must be handled:

```python {output=auto}
import json
from datetime import date

record = {"id": 7, "tags": ["a", "b"], "active": True, "note": None, "ratio": 0.5}
text = json.dumps(record)
print(text)
print(json.loads(text) == record)
print(json.dumps({"price": 1.5, "name": "café"}, ensure_ascii=False))

try:
    json.dumps({"when": date(2025, 3, 14)})
except TypeError as error:
    print("TypeError:", error)

print(json.dumps({"when": date(2025, 3, 14)}, default=lambda value: value.isoformat()))

for bad in ('{"a": 1,}', "not json", ""):
    try:
        json.loads(bad)
    except json.JSONDecodeError as error:
        print("JSONDecodeError:", error.msg, "at line", error.lineno)

print(json.loads('{"a": 1, "a": 2}'))             # a duplicate key: the last one wins
print(json.loads("[1, 2.5, true, null]"))
```

```text {filename="Output"}
{"id": 7, "tags": ["a", "b"], "active": true, "note": null, "ratio": 0.5}
True
{"price": 1.5, "name": "café"}
TypeError: Object of type date is not JSON serializable
{"when": "2025-03-14"}
JSONDecodeError: Expecting property name enclosed in double quotes at line 1
JSONDecodeError: Expecting value at line 1
JSONDecodeError: Expecting value at line 1
{'a': 2}
[1, 2.5, True, None]
```

{{< part "ops" "CSV and JSON in real systems" >}}

- **Open CSV files with `newline=""`** and set the encoding. Without `newline=""`, line breaks inside quoted fields and `\r\n` endings are handled wrongly on some systems.
- **Everything in CSV is text.** Convert and validate each field (numbers, dates, empty values), and decide what to do with rows that are invalid: reject, skip with a count, or stop. Never trust a spreadsheet export to be clean.
- **CSV injection.** A cell that starts with `=`, `+`, `-` or `@` can run as a formula when someone opens your export in a spreadsheet. When you export data that users typed, prefix such cells with a single quote or a space.
- **Spreadsheets add surprises:** a byte-order mark at the start (read with `encoding="utf-8-sig"`), semicolons as separators in some countries, and dates and long numbers changed to other formats.
- **Large files:** `csv.reader` and `csv.DictReader` read **one row at a time**, so they handle huge files. `json.load` loads **everything** into memory. For huge JSON data use a line-based format (**JSON Lines**: one JSON object per line) and read it line by line.
- **JSON from outside is untrusted.** Check the structure and the types after `json.loads`, and limit the size. Python's `json` is safe (it does not run code, unlike `pickle`), but a deeply nested document can still use a lot of memory or reach the recursion limit.
- **Numbers and money.** JSON numbers are floats in many languages. Send money as strings or as integer cents. Use `parse_float=Decimal` when reading if you need exact decimals.
- **Dates are not a JSON type.** Agree on a format with the other side, normally ISO 8601 (`2025-03-14T12:00:00Z`).
- **Keep the output stable.** `sort_keys=True` and `indent` give the same text every time, which is good for tests, diffs and hashing.

| Symptom | Likely cause | First action |
|---|---|---|
| Fields are split in the wrong place | `split(",")` on quoted CSV | Use the `csv` module |
| Strange characters at the start of the first column name | A byte-order mark | Open with `encoding="utf-8-sig"` |
| `TypeError: Object of type date is not JSON serializable` | A type that JSON cannot represent | Convert it, or use `default=` |
| A prices column adds up wrongly | Values are strings, or floats | Convert with `Decimal` or use cents |

{{< part "impact" "What you can do now" >}}

- Read and write CSV with `DictReader` and `DictWriter`, and JSON with `load`, `dump`, `loads` and `dumps`.
- Convert between the formats, and handle types, quoting, encodings and invalid input.
- Know the limits: memory use, CSV injection, and untrusted data.

{{< callout type="exercise" title="Exercise: Convert CSV text to JSON" >}}
Write `csv_to_json(csv_text, int_fields=(), float_fields=())` that reads CSV text with a header row and returns a JSON string (a list of objects, with `sort_keys=True`). Fields named in `int_fields` become integers, and those in `float_fields` become floats. Use `io.StringIO` and `csv.DictReader`. Raise `ValueError` with the row number (starting at 1 after the header) when a number cannot be converted.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import csv
import io
import json

def csv_to_json(csv_text: str, int_fields=(), float_fields=()) -> str:
    rows = []
    reader = csv.DictReader(io.StringIO(csv_text, newline=""))
    for number, row in enumerate(reader, start=1):
        try:
            for field in int_fields:
                row[field] = int(row[field])
            for field in float_fields:
                row[field] = float(row[field])
        except ValueError as error:
            raise ValueError(f"row {number}: {error}") from None
        rows.append(row)
    return json.dumps(rows, sort_keys=True)

text = 'name,qty,price\n"Pen, blue",3,1.5\nInk,10,4\n'
result = json.loads(csv_to_json(text, int_fields=["qty"], float_fields=["price"]))
assert result == [{"name": "Pen, blue", "qty": 3, "price": 1.5}, {"name": "Ink", "qty": 10, "price": 4.0}]
assert csv_to_json("a,b\n") == "[]"
try:
    csv_to_json("name,qty\nPen,3\nInk,many\n", int_fields=["qty"])
except ValueError as error:
    assert str(error).startswith("row 2:"), error
    print(error)
else:
    raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="csv1" q="Why should you not parse CSV with line.split comma?" options="Fields can contain quoted commas and line breaks|It is too slow|CSV has no commas" answer="0" explain="Quoted fields can contain commas, quotes and newlines. The csv module handles them." >}}

**Further reading**

- [Python Library: csv](https://docs.python.org/3/library/csv.html)
- [Python Library: json](https://docs.python.org/3/library/json.html)
- [RFC 8259: The JSON Data Interchange Format](https://www.rfc-editor.org/rfc/rfc8259)
