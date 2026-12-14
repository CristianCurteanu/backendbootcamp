---
title: "File Processing Script"
linkTitle: "File Processing Script"
description: "Process a large CSV file as a stream with readline, validate rows, count rejects, aggregate results and write a JSON report safely."
weight: 3
---

{{< part "concept" "Why process files as streams" >}}

A script that does `readFile` and then `split("\n")` holds the whole file in memory, **twice**. It works on a sample and fails on the real 4 GB export, with `FATAL ERROR: heap out of memory` or a killed process. Most data jobs in a backend (imports, reports, migrations, log analysis) should instead read a file **one line at a time**, keep only a small summary in memory, and write results as they are ready.

The project is a **sales report**. It reads a CSV file with the columns `date,region,product,units,price`, and produces totals per region and per product, with a count of the rows it had to reject and the reason.

The same four steps appear as in any data job:
1. **Read** as a stream (`createReadStream` with `readline`).
2. **Validate and clean**: convert text to numbers, trim spaces, reject bad rows, and **count and explain every rejection**. A job that silently drops rows gives answers that nobody can trust.
3. **Aggregate** into small maps.
4. **Write** the report (JSON for programs, text for people), and write it **safely**: to a temporary file first, then rename.

{{< part "code" "Stream a CSV, count rejects, write the report" >}}

### Parse CSV with quotes

A small parser understands quoted fields that contain commas.

```js {output=auto}
import { createReadStream } from "node:fs";
import { mkdtemp, readFile, rename, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";

// A CSV field parser that understands quotes: "ink, black" is one field.
function parseCsvLine(line) {
  const fields = [];
  let current = "";
  let quoted = false;
  for (let i = 0; i < line.length; i += 1) {
    const char = line[i];
    if (quoted) {
      if (char === '"' && line[i + 1] === '"') { current += '"'; i += 1; }
      else if (char === '"') quoted = false;
      else current += char;
    } else if (char === '"') quoted = true;
    else if (char === ",") { fields.push(current); current = ""; }
    else current += char;
  }
  fields.push(current);
  return fields;
}

```

### Clean rows and build the report

Each row is validated, rejected rows are counted with reasons, and the report is built while streaming.

```js {cont=true}
function cleanRow(fields, lineNumber) {
  if (fields.length !== 5) return { error: `line ${lineNumber}: expected 5 fields, got ${fields.length}` };
  const [date, region, product, unitsText, priceText] = fields.map((field) => field.trim());
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return { error: `line ${lineNumber}: bad date ${JSON.stringify(date)}` };
  if (!/^\d+$/.test(unitsText) || Number(unitsText) < 1) return { error: `line ${lineNumber}: bad units ${JSON.stringify(unitsText)}` };
  const priceCents = Math.round(Number(priceText) * 100);
  if (priceText === "" || !Number.isFinite(priceCents) || priceCents < 0) return { error: `line ${lineNumber}: bad price ${JSON.stringify(priceText)}` };
  return { row: { date, region: region.toLowerCase(), product: product.toLowerCase(), units: Number(unitsText), cents: Number(unitsText) * priceCents } };
}

async function buildReport(path) {
  const lines = createInterface({ input: createReadStream(path, { encoding: "utf8" }), crlfDelay: Infinity });
  const byRegion = new Map();
  const byProduct = new Map();
  const rejects = [];
  let lineNumber = 0;
  let kept = 0;
  for await (const line of lines) {
    lineNumber += 1;
    if (lineNumber === 1 || line.trim() === "") continue;                 // header and blank lines
    const { row, error } = cleanRow(parseCsvLine(line), lineNumber);
    if (error) { rejects.push(error); continue; }
    kept += 1;
    byRegion.set(row.region, (byRegion.get(row.region) ?? 0) + row.cents);
    byProduct.set(row.product, (byProduct.get(row.product) ?? 0) + row.cents);
  }
  const sorted = (map) => Object.fromEntries([...map].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).map(([key, cents]) => [key, cents / 100]));
  return { rowsRead: lineNumber - 1, rowsKept: kept, rowsRejected: rejects.length, rejects, byRegion: sorted(byRegion), byProduct: sorted(byProduct) };
}

```

### Write the report safely

The report is written to a temporary file and renamed, so a crash never leaves a half-written file.

```js {cont=true}
const dir = await mkdtemp(join(tmpdir(), "sales-"));
const input = join(dir, "sales.csv");
await writeFile(input, [
  "date,region,product,units,price",
  "2025-01-05,north,pen,10,1.50",
  "2025-01-06,south,ink,3,4.00",
  "2025-01-07,north,ink,,4.00",
  "2025-01-09,east,pen,abc,1.50",
  "2025-02-01,south,pen,7,1.50",
  "",
  "2025-02-03,north,pen,5,1.50",
  '2025-02-04,west,"ink, black",2,4.50',
  "2025-02-04,  SOUTH ,pen,4,1.50",
  "02/05/2025,north,pen,1,1.50",
  "2025-02-06,north,pen,1",
].join("\n"));

const report = await buildReport(input);

// Safe write: temporary file, then an atomic rename.
const output = join(dir, "report.json");
await writeFile(output + ".tmp", JSON.stringify(report, null, 2));
await rename(output + ".tmp", output);

console.log(`read ${report.rowsRead}, kept ${report.rowsKept}, rejected ${report.rowsRejected}`);
for (const reason of report.rejects) console.log("  rejected", reason);
console.log("by region:", report.byRegion);
console.log("by product:", report.byProduct);
console.log("report file readable:", JSON.parse(await readFile(output, "utf8")).rowsKept === report.rowsKept);
```

```text {filename="Output"}
read 11, kept 6, rejected 4
  rejected line 4: bad units ""
  rejected line 5: bad units "abc"
  rejected line 11: bad date "02/05/2025"
  rejected line 12: expected 5 fields, got 4
by region: { south: 28.5, north: 22.5, west: 9 }
by product: { pen: 39, ink: 12, 'ink, black': 9 }
report file readable: true
```

Read the results:
- The quoted product `"ink, black"` was parsed as **one** field, and the date written as `02/05/2025` was rejected, because only ISO dates are accepted.
- Every rejected row has a line number and a reason, so you can go back to the source and fix it.
- Money was calculated in **integer cents** and divided at the end, so the totals have no floating-point noise.
- The report was written to `report.json.tmp` and **renamed**, so a reader never sees a half-written file.

{{< part "ops" "Running data jobs you can trust" >}}

- **Never load an unbounded file into memory.** Use streams, and test with a file larger than your memory limit at least once. Watch the process memory (`process.memoryUsage().rss`) during the test.
- **Count and explain rejects.** Report how many rows were read, kept and rejected, with reasons and line numbers. A sudden jump in rejects means the source changed. Decide on a threshold at which the job fails instead of reporting.
- **Reconcile with a known number.** Compare your total with an invoice or a dashboard figure, and check that dates are within the expected range and that no row is duplicated.
- **Make the job repeatable and safe to re-run.** The same input should give the same output. Write results atomically (temporary file and rename), and name outputs after the input or the date. A job that appends on every run produces duplicates.
- **Money is not a float.** Use integer cents, or a decimal library, and convert at the edge. Dividing at the end avoids accumulated rounding errors.
- **Use a real CSV parser for real data.** The small parser above handles quotes, but real files have embedded newlines inside quotes, other delimiters, byte-order marks and different encodings. Use a tested library (`csv-parse`) when the data comes from outside your team.
- **Handle backpressure when you write.** When you write millions of lines, use `pipeline` with streams (next tutorial), or respect the return value of `write()`, so that a slow disk does not fill memory.
- **Protect personal data.** Reports and logs must not contain more personal data than needed. Do not paste real data into tickets or chat, and delete temporary files that contain it.
- **Report progress and failures to stderr,** and exit with a non-zero code when the job fails or too many rows were rejected, so that a scheduler can alert someone.
- **Use `pipeline` for stream chains.** It forwards errors and closes all streams, which manual `.pipe()` chains do not.

| Symptom | Likely cause | First action |
|---|---|---|
| `JavaScript heap out of memory` | The whole file was loaded | Stream it line by line |
| Totals differ from the source system | Rejected or duplicated rows | Compare counts at each step, read the rejects |
| `0.1 + 0.2` noise in totals | Floating-point money | Use integer cents |
| A half-written report was picked up | The writer wrote directly to the final name | Write to a temporary file, then rename |

{{< part "impact" "What you can do now" >}}

- Process a large file as a stream, with validation, counted rejects and aggregation.
- Write results atomically and calculate money in integer cents.
- Plan data jobs that are repeatable, observable and safe to re-run.

{{< callout type="exercise" title="Exercise: Monthly totals from a stream" >}}
Write `monthlyTotals(path)` that streams a CSV file with the header `date,amount_cents` (ISO dates, integer cents) and returns an object that maps `"YYYY-MM"` to the sum of cents, with the months in calendar order, ignoring blank lines and **counting** malformed rows in a second return value. Return `{ totals, rejected }`. Create a temporary file for the test, and check that out-of-order dates, a bad amount and a bad date are handled.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { createReadStream } from "node:fs";
import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";

async function monthlyTotals(path) {
  const lines = createInterface({ input: createReadStream(path, { encoding: "utf8" }), crlfDelay: Infinity });
  const sums = new Map();
  let rejected = 0;
  let first = true;
  for await (const line of lines) {
    if (first) { first = false; continue; }
    if (line.trim() === "") continue;
    const [date, amount, ...rest] = line.split(",").map((field) => field.trim());
    if (rest.length > 0 || !/^\d{4}-\d{2}-\d{2}$/.test(date ?? "") || !/^-?\d+$/.test(amount ?? "")) { rejected += 1; continue; }
    const month = date.slice(0, 7);
    sums.set(month, (sums.get(month) ?? 0) + Number(amount));
  }
  const totals = Object.fromEntries([...sums].sort((a, b) => (a[0] < b[0] ? -1 : 1)));
  return { totals, rejected };
}

const dir = await mkdtemp(join(tmpdir(), "monthly-"));
const file = join(dir, "data.csv");
await writeFile(file, ["date,amount_cents", "2025-02-03,500", "2025-01-05,1000", "", "2025-01-20,250", "2025-02-30x,100", "2025-03-01,abc", "2025-03-02,-200", "2025-03-03,1,extra"].join("\n"));
const result = await monthlyTotals(file);
assert.deepEqual(result, { totals: { "2025-01": 1250, "2025-02": 500, "2025-03": -200 }, rejected: 3 });
assert.deepEqual(Object.keys(result.totals), ["2025-01", "2025-02", "2025-03"]);
await writeFile(file, "date,amount_cents\n");
assert.deepEqual(await monthlyTotals(file), { totals: {}, rejected: 0 });
console.log(result);
```

</details>

{{< quiz id="file1" q="Why write a report to a temporary file and then rename it?" options="Readers never see a half-written file|It makes writing faster|It compresses the file" answer="0" explain="A rename within one file system is atomic, so the final name always points to a complete file." >}}

**Further reading**

- [Node.js documentation: readline](https://nodejs.org/api/readline.html)
- [Node.js documentation: fs createReadStream](https://nodejs.org/api/fs.html#fscreatereadstreampath-options)
- [Node.js documentation: stream pipeline](https://nodejs.org/api/stream.html#streampipelinesource-transforms-destination-callback)
