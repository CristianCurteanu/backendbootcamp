---
title: "Readable and Writable Streams"
linkTitle: "Readable and Writable Streams"
description: "Process data piece by piece with Readable and Writable streams, read them with async iteration, create your own, and understand modes, events and errors."
weight: 3
---

{{< part "concept" "Why streams" >}}

A **stream** is a sequence of data that you process **in pieces**, as it arrives, instead of all at once. A 4 GB log, an upload from a slow phone, a video, a database export, an HTTP response body: you cannot, and should not, hold them whole in memory. With a stream you hold **one chunk at a time**, so memory stays flat, and you can start working on the first chunk before the last one exists.

Node.js has four kinds of streams, and all are `EventEmitter`s:
- **Readable**: a source of data (`fs.createReadStream`, an HTTP request on a server, `process.stdin`).
- **Writable**: a destination (`fs.createWriteStream`, an HTTP response, `process.stdout`).
- **Duplex**: both, independent (a TCP socket).
- **Transform**: a duplex whose output is computed from its input (compression, encryption, parsing). The next lesson covers it.

A stream carries **Buffers** or strings by default, or any JavaScript values in **object mode**. The modern way to read a Readable is **`for await (const chunk of stream)`**, which handles pausing, errors and cleanup for you. The old interface (`on("data")`, `pipe`) still works, but is easier to get wrong.

{{< part "code" "Read with async iteration, create your own, handle errors" >}}

### Read a file in chunks, and from iterables

A Readable delivers data piece by piece, and Readable.from turns iterables into streams.

```js {output=auto}
import { Readable, Writable } from "node:stream";
import { createReadStream, createWriteStream } from "node:fs";
import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { once } from "node:events";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = await mkdtemp(join(tmpdir(), "streams-"));
const file = join(dir, "numbers.txt");
await writeFile(file, Array.from({ length: 2000 }, (_, i) => i).join("\n"));

// 1. Read a file in chunks, one at a time. highWaterMark sets the chunk size.
let chunks = 0;
let bytes = 0;
let allBuffers = true;
for await (const chunk of createReadStream(file, { highWaterMark: 4096 })) { chunks += 1; bytes += chunk.length; allBuffers &&= Buffer.isBuffer(chunk); }
console.log("a file read in chunks:", { chunks, bytes, allBuffers });

// 2. A Readable from an iterable, in object mode (values, not bytes).
const objects = Readable.from([{ id: 1 }, { id: 2 }, { id: 3 }]);
const ids = [];
for await (const item of objects) ids.push(item.id);
console.log("object mode:", ids);

```

### Custom readers and writers

A generator-style Readable produces values on demand, and a Writable receives chunks.

```js {cont=true}
// 3. A custom Readable: generate values on demand.
function counter(limit) {
  let n = 0;
  return new Readable({
    read() { n += 1; this.push(n <= limit ? `line ${n}\n` : null); },     // null ends the stream
  });
}
let text = "";
for await (const chunk of counter(3)) text += chunk;
console.log("custom readable:", JSON.stringify(text));

// 4. A custom Writable: receive chunks.
const received = [];
const sink = new Writable({
  write(chunk, encoding, callback) { received.push(chunk.toString()); callback(); },
});
sink.write("alpha");
sink.write("beta");
sink.end("gamma");
await once(sink, "finish");
console.log("custom writable received:", received);

```

### Write files, decode text and handle errors

A write stream flushes on finish, setEncoding avoids split characters, and errors reject the loop.

```js {cont=true}
// 5. Write to a file with a stream and wait until it is finished and flushed.
const out = createWriteStream(join(dir, "out.txt"));
for (let i = 0; i < 3; i += 1) out.write(`row ${i}\n`);
out.end();
await once(out, "close");
console.log("file written:", JSON.stringify(await readFile(join(dir, "out.txt"), "utf8")));

// 6. Text from a Readable: setEncoding avoids split characters.
const encoded = Readable.from([Buffer.from([0xe2, 0x82]), Buffer.from([0xac])]);
encoded.setEncoding("utf8");
let euro = "";
for await (const piece of encoded) euro += piece;
console.log("setEncoding rejoined a split character:", euro);

// 7. Errors: a failing source rejects the loop, and the stream is destroyed.
const failing = new Readable({ read() { this.destroy(new Error("source failed")); } });
try { for await (const _ of failing) { /* never gets data */ } } catch (error) { console.log("error from the stream:", error.message, "| destroyed:", failing.destroyed); }

// 8. A missing file reports ENOENT through the stream.
try { for await (const _ of createReadStream(join(dir, "missing.txt"))) { /* nothing */ } } catch (error) { console.log("missing file:", error.code); }
```

```text {filename="Output"}
a file read in chunks: { chunks: 3, bytes: 8889, allBuffers: true }
object mode: [ 1, 2, 3 ]
custom readable: "line 1\nline 2\nline 3\n"
custom writable received: [ 'alpha', 'beta', 'gamma' ]
file written: "row 0\nrow 1\nrow 2\n"
setEncoding rejoined a split character: €
error from the stream: source failed | destroyed: true
missing file: ENOENT
```

Read the results:
- The file was read as a sequence of `Buffer` chunks of up to 4096 bytes. The loop kept **only one chunk** at a time.
- `Readable.from` turned an array into an object-mode stream, and a custom `read()` method produced data on demand. Pushing `null` signals the end.
- A `Writable` must call its `callback` when it has handled a chunk. It emits `finish` after `end()`, and file streams emit `close` when the file descriptor is released.
- Errors travel through the stream. A `for await` loop throws the error, and the stream is **destroyed**, which frees its resources.

{{< part "ops" "Using streams in services" >}}

- **Prefer `for await` and `pipeline` over `on("data")` and `.pipe()`.** `pipe()` does not forward errors and may leave sources open. The next lesson shows `pipeline`.
- **Always handle `error` events on streams** you create or hold (`file.on("error", ...)`), or use `pipeline` and `await`. An unhandled stream `error` crashes the process.
- **Wait for the right event.** `finish` means all data was handed to the system, `close` means the resource is closed. For files, wait for `close` before you read or rename the file.
- **Choose chunk sizes.** `highWaterMark` defaults to 64 KiB for files and 16 KiB for most others. Bigger chunks mean fewer calls and more memory per stream. Measure before you change it.
- **Know the mode.** A stream is in **flowing** mode when it emits `data` automatically, and in **paused** mode when you pull with `read()`. Async iteration manages it for you. Mixing styles on one stream causes lost data.
- **Do not collect everything.** `for await ... text += chunk` over a huge stream defeats the purpose and rebuilds the memory problem. Process chunk by chunk, or write to the next stream.
- **Destroy streams you abandon.** If you stop reading early (`break` in the loop does this for you), the stream is destroyed. With the event interface, call `stream.destroy()`, or the file descriptor leaks.
- **Streams over HTTP are streams too.** An incoming request (`IncomingMessage`) is a Readable, and a response (`ServerResponse`) is a Writable. The same rules apply, including limits on how much you accept.
- **Web streams exist.** `ReadableStream` (the standard from browsers, used by `fetch`) and the Node.js streams interoperate through `Readable.fromWeb` and `Readable.toWeb`. New libraries often use web streams, and `fetch` response bodies are web streams.
- **Test streams with in-memory sources and sinks** (`Readable.from`, a `Writable` that collects), as above, not with real files and sockets.

| Symptom | Likely cause | First action |
|---|---|---|
| Process crashes with `Unhandled 'error' event` | A stream without an `error` handler | Use `pipeline`, or attach `error` handlers |
| The data is incomplete after the program continues | Did not wait for `finish`/`close` | Await the event, or use `pipeline` |
| Memory grows while "streaming" | Chunks are collected, or backpressure is ignored | Process and release each chunk; see the backpressure lesson |
| File descriptors leak | A stream is abandoned without `destroy` | Use `pipeline` or `for await`, which clean up |

{{< part "impact" "What you can do now" >}}

- Read streams with `for await`, and create Readable and Writable streams of your own.
- Choose between bytes and object mode, and handle `finish`, `close` and errors correctly.
- Explain why streams keep memory flat, and where they go wrong.

{{< callout type="exercise" title="Exercise: A line-counting stream" >}}
Write `async function countLines(readable)` that consumes **any** Readable of strings or Buffers and returns `{ lines, bytes }`: the number of newline-terminated lines (plus one for a final line without a newline, if it has content) and the number of bytes. It must work when a line is **split across chunks**, and must **not** keep all chunks in memory. Test with `Readable.from` of small pieces, and with a real file of 10,000 lines read in 1 KiB chunks.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { createReadStream } from "node:fs";
import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Readable } from "node:stream";

async function countLines(readable) {
  let lines = 0;
  let bytes = 0;
  let lastByte = null;
  for await (const chunk of readable) {
    const buffer = typeof chunk === "string" ? Buffer.from(chunk) : chunk;
    bytes += buffer.length;
    for (const byte of buffer) if (byte === 0x0a) lines += 1;
    if (buffer.length > 0) lastByte = buffer[buffer.length - 1];
  }
  if (lastByte !== null && lastByte !== 0x0a) lines += 1;           // a final line without a newline
  return { lines, bytes };
}

assert.deepEqual(await countLines(Readable.from(["a\nb", "c\n", "d"])), { lines: 3, bytes: 6 });
assert.deepEqual(await countLines(Readable.from([Buffer.from("one\ntwo\n")])), { lines: 2, bytes: 8 });
assert.deepEqual(await countLines(Readable.from([])), { lines: 0, bytes: 0 });

const dir = await mkdtemp(join(tmpdir(), "lines-"));
const file = join(dir, "big.txt");
const content = Array.from({ length: 10_000 }, (_, i) => `line ${i}`).join("\n") + "\n";
await writeFile(file, content);
assert.deepEqual(await countLines(createReadStream(file, { highWaterMark: 1024 })), { lines: 10_000, bytes: Buffer.byteLength(content) });
console.log("lines counted across chunk boundaries");
```

</details>

{{< quiz id="stream1" q="Why prefer for await over on data for reading a stream?" options="It handles pausing, errors and cleanup for you|It is the only way to read files|It makes streams faster" answer="0" explain="Async iteration pulls one chunk at a time, throws stream errors in your code, and destroys the stream when the loop ends." >}}

**Further reading**

- [Node.js documentation: Stream](https://nodejs.org/api/stream.html)
- [Node.js documentation: Streams, backpressuring](https://nodejs.org/en/learn/modules/backpressuring-in-streams)
- [Node.js documentation: Node.js Streams in the learn section](https://nodejs.org/en/learn/modules/how-to-use-streams)
