---
title: "Data Analysis Script"
linkTitle: "Data Analysis Script"
description: "Build a script that loads sales data, cleans messy rows, counts what it rejected, and computes totals and statistics using only the Python standard library."
weight: 2
---

{{< part "concept" "Why data analysis is mostly cleaning" >}}

Backend engineers often have to answer questions from data: how much did each region sell, which product is the best, what is the typical order? The real data is rarely clean. It has missing values, text where numbers should be, inconsistent spelling and stray spaces. In practice, **most of the work is loading and cleaning**, and the calculation at the end is the easy part.

A reliable analysis script has four steps:
1. **Load**: read the data into Python structures (here: with `csv.DictReader`).
2. **Clean**: fix what can be fixed (spaces, upper case), convert text to numbers, and **reject** rows that cannot be used. **Count and explain the rejects.** A script that silently drops rows gives answers that nobody can trust.
3. **Analyse**: calculate totals, groups and statistics.
4. **Report**: print the results in a clear, stable form, and also write them to a file for other programs.

The standard library is enough for this size of data: `csv` for reading, `statistics` for mean and median, `collections` for grouping. For large tables and complex operations, the `pandas` package is the usual next step. The ideas in this lesson carry over to it.

The pipeline loads, cleans, analyses and reports, and it counts the rejected rows.

```mermaid
flowchart LR
  L["Load CSV"] --> C["Clean and validate"] --> A["Analyse"] --> R["Report"]
  C --> J["Rejected rows (counted, with reasons)"]
```

{{< part "code" "Load, clean, analyse and report" >}}

### Sample data and loading

The data is a CSV string, and load turns it into dictionaries.

```python {output=auto}
import csv
import io
import json
import statistics
from collections import defaultdict

RAW = """date,region,product,units,price
2025-01-05,north,pen,10,1.50
2025-01-06,south,ink,3,4.00
2025-01-07,north,ink,,4.00
2025-01-09,east,pen,abc,1.50
2025-02-01,south,pen,7,1.50
2025-02-03,north,pen,5,1.50
2025-02-04,west,"ink, black",2,4.50
2025-02-04,  SOUTH ,pen,4,1.50
"""

def load(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text, newline="")))

```

### Clean and analyse

clean rejects bad rows with reasons, and analyse computes totals and statistics.

```python {cont=true}
def clean(rows: list[dict]):
    good, rejected = [], []
    for number, row in enumerate(rows, start=1):
        try:
            units = int(row["units"])
            price = float(row["price"])
            if units < 1 or price < 0:
                raise ValueError("units and price must be positive")
        except ValueError as error:
            rejected.append((number, f"{error}"))
            continue
        good.append({
            "date": row["date"],
            "region": row["region"].strip().lower(),
            "product": row["product"].strip().lower(),
            "units": units,
            "revenue": round(units * price, 2),
        })
    return good, rejected

def analyse(rows: list[dict]) -> dict:
    by_region = defaultdict(float)
    by_product = defaultdict(float)
    for row in rows:
        by_region[row["region"]] += row["revenue"]
        by_product[row["product"]] += row["revenue"]
    revenues = [row["revenue"] for row in rows]
    return {
        "orders": len(rows),
        "total": round(sum(revenues), 2),
        "mean": round(statistics.mean(revenues), 2),
        "median": statistics.median(revenues),
        "by_region": {name: round(value, 2) for name, value in sorted(by_region.items(), key=lambda item: -item[1])},
        "best_product": max(by_product.items(), key=lambda item: item[1])[0],
    }

```

### Run the pipeline

The stages run in order, and the rejected rows are reported.

```python {cont=true}
rows = load(RAW)
good, rejected = clean(rows)
report = analyse(good)

print(f"loaded {len(rows)} rows, kept {len(good)}, rejected {len(rejected)}")
for number, reason in rejected:
    print(f"  row {number}: {reason}")
print(json.dumps(report, indent=2))
assert report["total"] == round(sum(row["revenue"] for row in good), 2)
```

```text {filename="Output"}
loaded 8 rows, kept 6, rejected 2
  row 3: invalid literal for int() with base 10: ''
  row 4: invalid literal for int() with base 10: 'abc'
{
  "orders": 6,
  "total": 60.0,
  "mean": 10.0,
  "median": 9.75,
  "by_region": {
    "south": 28.5,
    "north": 22.5,
    "west": 9.0
  },
  "best_product": "pen"
}
```

Study the choices:
- **Rejects are counted and explained.** Two rows had no usable `units`, and the report says which.
- **Cleaning normalised `"  SOUTH "`** to `south`, so that it is grouped with the other southern rows. Without this the region would be split in two groups.
- The product `"ink, black"` contains a comma, and the `csv` module handled the quotes correctly.
- Totals are rounded **when reported**, not during calculation.

{{< part "ops" "Trustworthy analysis in practice" >}}

- **Never drop data silently.** Report how many rows you loaded, kept and rejected, with the reasons. A sudden jump in rejects tells you that the source changed.
- **Check the data against reality.** Compare your total with a number that you know (an invoice total, a dashboard). Check that dates are in the expected range, that there are no duplicates, and that no value is extreme.
- **Money and floats.** Floats are fine for a quick report, but for accounting use `decimal.Decimal` or integer cents, because binary floats cannot store `0.10` exactly.
- **Missing is not zero.** Treating a missing value as `0` changes averages. Decide on purpose: reject, skip or fill in, and write the rule down.
- **Make it repeatable.** The same input must give the same output. Do not depend on the current date or on random sampling (or fix the seed). Keep the script in version control, and keep a copy of the input that produced a report.
- **Protect personal data.** Names, emails and addresses in the data are regulated. Remove or hash what you do not need, and do not paste real data into tickets or chats.
- **Scale up deliberately.** The standard library handles files up to some hundreds of megabytes with row-by-row processing. For larger or more complex work, use `pandas`, `polars` or a database, and let it do the grouping.
- **Time zones and formats.** Dates such as `03/04/2025` are ambiguous. Use ISO 8601 (`2025-03-04`) and store times in UTC.
- **Separate steps.** `load`, `clean`, `analyse` and `report` are separate functions. You can test each one with a few lines of data, and replace one without touching the others.

```bash {norun=true}
python3 -m pip install pandas     # in a virtual environment, for larger data
```

| Symptom | Likely cause | First action |
|---|---|---|
| Totals differ from the source system | Rejected or duplicated rows | Compare counts at each step |
| The same region appears twice | Inconsistent spelling or spaces | Normalise: `strip()` and `lower()` |
| `ValueError: could not convert string to float` | Text or a blank in a number column | Reject or fill the value on purpose |
| The average looks too low | Missing values were treated as zero | Exclude them, and report how many |

{{< part "impact" "What you can do now" >}}

- Build a load, clean, analyse and report pipeline, and count what you reject.
- Use `csv`, `statistics` and dictionaries to group and summarise data.
- Judge when the standard library is enough, and when to move to `pandas` or a database.

{{< callout type="exercise" title="Exercise: Monthly totals and growth" >}}
Write `monthly_totals(rows)` for rows that are dictionaries with `"date"` (ISO text, `YYYY-MM-DD`) and `"revenue"`. Return a dictionary that maps `"YYYY-MM"` to the total revenue, with the months in calendar order. Then write `growth(totals)` that returns a dictionary that maps each month after the first to its **percentage change** from the month before, rounded to one decimal (`None` if the previous month is zero).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from collections import defaultdict

def monthly_totals(rows: list[dict]) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for row in rows:
        totals[row["date"][:7]] += row["revenue"]
    return {month: round(totals[month], 2) for month in sorted(totals)}

def growth(totals: dict[str, float]) -> dict[str, float | None]:
    months = list(totals)
    result = {}
    for previous, current in zip(months, months[1:]):
        if totals[previous] == 0:
            result[current] = None
        else:
            result[current] = round((totals[current] - totals[previous]) / totals[previous] * 100, 1)
    return result

rows = [
    {"date": "2025-02-03", "revenue": 7.5},
    {"date": "2025-01-05", "revenue": 15.0},
    {"date": "2025-01-06", "revenue": 12.0},
    {"date": "2025-02-04", "revenue": 9.0},
    {"date": "2025-03-01", "revenue": 33.0},
]
totals = monthly_totals(rows)
assert totals == {"2025-01": 27.0, "2025-02": 16.5, "2025-03": 33.0}
assert list(totals) == ["2025-01", "2025-02", "2025-03"]
assert growth(totals) == {"2025-02": -38.9, "2025-03": 100.0}
assert growth({"2025-01": 0, "2025-02": 5}) == {"2025-02": None}
assert monthly_totals([]) == {} and growth({}) == {}
print(totals, growth(totals))
```

</details>

{{< quiz id="data1" q="Why should an analysis script report the number of rejected rows?" options="Silent drops make results untrustworthy|It makes the script faster|CSV requires it" answer="0" explain="If rows disappear without a trace, nobody can judge whether the results are complete." >}}

**Further reading**

- [Python Library: csv](https://docs.python.org/3/library/csv.html)
- [Python Library: statistics](https://docs.python.org/3/library/statistics.html)
- [pandas documentation: Getting started](https://pandas.pydata.org/docs/getting_started/index.html)
