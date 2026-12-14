---
title: "Transform Streams and pipeline"
linkTitle: "Transform Streams and pipeline"
description: "Build processing chains with Transform streams and stream.pipeline, compress and parse data on the fly, and make errors and cleanup work for the whole chain."
weight: 4
---

{{< part "concept" "Why chains of small streams" >}}

Real data work has steps: read, decode, split into lines, parse, filter, compress, write. A **Transform** stream is one step: it takes chunks in and pushes chunks out. Built-in transforms do compression (`zlib.createGzip()`), encryption and hashing. You write your own for parsing and filtering. Because each step is a stream, a chain processes data **while it flows**, with flat memory, and each step is small and testable.

You connect streams with **`stream.pipeline`** (from `node:stream/promises` for promises). It does what `a.pipe(b).pipe(c)` does, plus the parts that `pipe` forgets:
- **errors from any stage** reject the promise,
- **all** streams in the chain are **destroyed** on failure or completion, so no file descriptors leak,
- it resolves when the **last** stream has finished.

`pipeline` also accepts **async generator functions** as steps. A generator that takes a source and yields values is the shortest way to write a transform.

pipeline connects streams, passes errors along, and destroys every stream when one fails.

```mermaid
flowchart LR
  R["Readable: file"] --> T1["Transform: parse lines"] --> T2["Transform: gzip"] --> W["Writable: output file"]
  T1 -.->|"error"| X["pipeline destroys all streams and rejects"]
```

{{< part "code" "Parse, filter and compress in one chain" >}}

### A line-splitting Transform

A Transform remembers a partial line between chunks.

```js {output=auto}
import { Transform, Readable, Writable } from "node:stream";
import { pipeline } from "node:stream/promises";
import { createGzip, createGunzip } from "node:zlib";
import { createReadStream, createWriteStream } from "node:fs";
import { mkdtemp, readFile, stat, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = await mkdtemp(join(tmpdir(), "pipe-"));
const input = join(dir, "events.log");
await writeFile(input, Array.from({ length: 5000 }, (_, i) => `${i % 7 === 0 ? "ERROR" : "INFO"} event number ${i}`).join("\n") + "\n");

// A Transform that splits chunks into lines (it remembers a partial line between chunks).
class Lines extends Transform {
  #rest = "";
  constructor() { super({ readableObjectMode: true }); }
  _transform(chunk, encoding, callback) {
    const parts = (this.#rest + chunk.toString("utf8")).split("\n");
    this.#rest = parts.pop();
    for (const line of parts) this.push(line);
    callback();
  }
  _flush(callback) {                                  // called once at the end
    if (this.#rest) this.push(this.#rest);
    callback();
  }
}

```

### Build a pipeline with gzip

pipeline joins the stages, compresses the result, and reads it back through the reverse chain.

```js {cont=true}
// Async generator steps: filter and format.
async function* onlyErrors(lines) { for await (const line of lines) if (line.startsWith("ERROR")) yield line; }
async function* toText(lines) { for await (const line of lines) yield line + "\n"; }

const output = join(dir, "errors.log.gz");
await pipeline(createReadStream(input, { highWaterMark: 1024 }), new Lines(), onlyErrors, toText, createGzip(), createWriteStream(output));
console.log("compressed file smaller than the input:", (await stat(output)).size < (await stat(input)).size);

// Read it back through the reverse chain.
let count = 0;
let first = "";
await pipeline(
  createReadStream(output), createGunzip(), new Lines(),
  async function* (lines) { for await (const line of lines) { count += 1; if (!first) first = line; } },
);
console.log("errors recovered:", count, "| first:", first, "| expected:", Math.ceil(5000 / 7));

```

### Simple transforms and failures

The constructor form of Transform, error propagation, and corrupt input.

```js {cont=true}
// A Transform written with the simple constructor form.
const upper = new Transform({ transform(chunk, _encoding, callback) { callback(null, chunk.toString().toUpperCase()); } });
const collected = [];
await pipeline(Readable.from(["ab", "cd"]), upper, new Writable({ write(chunk, _e, done) { collected.push(chunk.toString()); done(); } }));
console.log("transform output:", collected);

// Errors propagate and everything is cleaned up.
const boom = new Transform({ transform(chunk, _e, callback) { callback(new Error("bad chunk")); } });
const source = Readable.from(["x", "y", "z"]);
try {
  await pipeline(source, boom, new Writable({ write(_c, _e, done) { done(); } }));
} catch (error) {
  console.log("pipeline rejected:", error.message, "| source destroyed:", source.destroyed);
}

// Corrupt gzip data is an error, not a crash.
try {
  await pipeline(Readable.from([Buffer.from("this is not gzip data")]), createGunzip(), new Writable({ write(_c, _e, done) { done(); } }));
} catch (error) {
  console.log("corrupt input:", error.code);
}
```

```text {filename="Output"}
compressed file smaller than the input: true
errors recovered: 715 | first: ERROR event number 0 | expected: 715
transform output: [ 'AB', 'CD' ]
pipeline rejected: bad chunk | source destroyed: true
corrupt input: Z_DATA_ERROR
```

Read the results:
- `Lines` handles a **line split across chunks** by keeping the unfinished part in `#rest`, and `_flush` emits the last line at the end. This is the standard trick for any framed protocol.
- The async generator steps (`onlyErrors`, `toText`) are transforms in 2 lines each.
- The whole chain, from a file through gzip to another file, held **only a few chunks** in memory, however large the file was.
- On a failure, `pipeline` rejected and **destroyed the source** as well. With `pipe`, the source would stay open.

{{< part "ops" "Building reliable pipelines" >}}

- **Use `pipeline` everywhere.** `.pipe()` leaves streams open on error and gives no completion signal. In scripts and services, `await pipeline(...)` is the default.
- **Keep transforms small and pure.** A transform that only parses, or only filters, is easy to test with `Readable.from([...])` and a collecting `Writable`.
- **Handle partial data at boundaries.** Chunks do not align with lines, records or characters. Buffer the remainder (as `Lines` does) or use `StringDecoder`.
- **Limit what a single record can grow to.** A line splitter that waits for `\n` can be fed one endless line. Enforce a maximum record size, and fail with a clear error, to prevent memory exhaustion by crafted input.
- **Decompression bombs.** A small gzip file can expand to gigabytes. When you decompress untrusted data, limit the output size (`maxOutputLength` in `zlib` options, or count bytes in a transform and abort).
- **Compression costs CPU, in the thread pool.** Gzip and Brotli at high levels are slow. For HTTP responses, choose a moderate level, and compress static assets ahead of time.
- **Use `AbortSignal` to cancel.** `pipeline(..., { signal })` stops and cleans up the chain when the signal aborts, for example when a client disconnects.
- **Object mode counts objects, not bytes.** `highWaterMark` in object mode is a number of objects (16 by default). Set it to match the size of your objects.
- **Make the last stage the real sink.** `pipeline` resolves when the last stream finishes, so make sure that the last stream really represents "done" (for files, wait for `close` through `pipeline`, not for `finish`).
- **Prefer `stream/promises`** over the callback `pipeline` from `node:stream`.
- **Log progress with a pass-through transform** that counts bytes or records. It is the least intrusive way to report progress in long jobs.

| Symptom | Likely cause | First action |
|---|---|---|
| Source file stays open after a failure | `.pipe()` without error handling | Use `pipeline` |
| `Z_DATA_ERROR: incorrect header check` | Input is not gzip data (or is truncated) | Check the source and the content type |
| Memory explodes on a "streaming" job | A stage buffers everything, or no maximum record size | Limit the record size, process per chunk |
| The last line is missing | No `_flush` for the remainder | Emit the remaining text in `_flush` |

{{< part "impact" "What you can do now" >}}

- Write Transform streams and generator stages, and join them with `pipeline`.
- Compress, decompress and parse on the fly, with errors and cleanup handled for the whole chain.
- Bound record sizes and decompressed output to protect the service.

{{< callout type="exercise" title="Exercise: A CSV-to-JSON-lines pipeline" >}}
Write `async function csvToJsonLines(readable, writable)` that uses `pipeline` with generator steps: split the input into lines (handling lines split across chunks), parse the header row, convert each following row to an object (`{ header: value }`, simple comma split with no quotes), and write **one JSON line per row**. Skip empty lines, and fail with an `Error` (the pipeline must reject) when a row has a different number of fields than the header, saying `row <n>: expected <k> fields, got <m>`. Test with chunks that split rows, and with a bad row.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { Readable, Writable } from "node:stream";
import { pipeline } from "node:stream/promises";

async function* splitLines(source) {
  let rest = "";
  for await (const chunk of source) {
    const parts = (rest + chunk).split("\n");
    rest = parts.pop();
    yield* parts;
  }
  if (rest) yield rest;
}

async function* toObjects(lines) {
  let header = null;
  let row = 0;
  for await (const line of lines) {
    if (line.trim() === "") continue;
    const fields = line.split(",").map((field) => field.trim());
    if (!header) { header = fields; continue; }
    row += 1;
    if (fields.length !== header.length) throw new Error(`row ${row}: expected ${header.length} fields, got ${fields.length}`);
    yield JSON.stringify(Object.fromEntries(header.map((name, i) => [name, fields[i]]))) + "\n";
  }
}

async function csvToJsonLines(readable, writable) {
  await pipeline(readable, splitLines, toObjects, writable);
}

const collect = () => { const parts = []; return { parts, stream: new Writable({ write(chunk, _e, done) { parts.push(chunk.toString()); done(); } }) }; };

const ok = collect();
await csvToJsonLines(Readable.from(["name,age\nAd", "a,36\n\nBo,", "41\n"]), ok.stream);
assert.deepEqual(ok.parts.join("").trim().split("\n").map((line) => JSON.parse(line)), [{ name: "Ada", age: "36" }, { name: "Bo", age: "41" }]);

const bad = collect();
await assert.rejects(csvToJsonLines(Readable.from(["a,b\n1,2\n3\n"]), bad.stream), { message: "row 2: expected 2 fields, got 1" });
console.log("rows were converted, and a bad row rejected the pipeline");
```

</details>

{{< quiz id="pipe1" q="What does stream.pipeline do that pipe does not?" options="It forwards errors and destroys all streams in the chain|It makes the chain run in parallel|It converts text to Buffers" answer="0" explain="pipeline rejects on an error from any stage and cleans up every stream, while pipe leaves the other streams open." >}}

**Further reading**

- [Node.js documentation: stream.pipeline](https://nodejs.org/api/stream.html#streampipelinesource-transforms-destination-callback)
- [Node.js documentation: stream.Transform](https://nodejs.org/api/stream.html#class-streamtransform)
- [Node.js documentation: zlib](https://nodejs.org/api/zlib.html)
