---
title: "Backpressure"
linkTitle: "Backpressure"
description: "Understand why fast producers overload slow consumers, how write returns false and drain works, and how pipeline and async iteration apply backpressure for you."
weight: 5
---

{{< part "concept" "Why a fast producer is dangerous" >}}

Imagine a reader that produces 1 GB per second and a writer that can accept 100 MB per second. If the producer ignores the difference, the extra data piles up **in memory**, between them, until the process runs out. This is the **backpressure problem**, and it exists wherever two things run at different speeds: disk and network, a database and an API, a fast client and a slow server.

Streams solve it with a simple signal:
- Every stream has an internal buffer with a **high-water mark** (a size target). It is not a hard limit.
- `writable.write(chunk)` returns **`false`** when the buffer is above the mark. It means "stop sending now".
- When the buffer has emptied, the writable emits **`drain`**, which means "you can send again".

A producer that respects this keeps memory bounded: it **pauses** on `false` and **resumes** on `drain`. `pipeline` and `for await` do this automatically. The classic bug is a loop that calls `write` a million times and ignores the return value: all million chunks sit in memory, and the process dies later, far from the cause.

When the writable buffer is full, write returns false, and the reader pauses until drain.

```mermaid
sequenceDiagram
  participant R as Readable (fast)
  participant W as Writable (slow)
  R->>W: write(chunk)
  W-->>R: false (buffer full)
  R->>R: pause reading
  W-->>R: drain event
  R->>W: resume writing
```

{{< part "code" "See the signal, then obey it" >}}

The destination below is deliberately slow: it takes a few milliseconds per chunk. The program counts how many chunks wait in memory (`buffered`) at the peak, with and without respecting backpressure.

```js {output=auto}
import { Writable, Readable } from "node:stream";
import { pipeline } from "node:stream/promises";
import { once } from "node:events";
import { setTimeout as sleep } from "node:timers/promises";

function slowSink({ highWaterMark = 4 } = {}) {
  let accepted = 0;
  const sink = new Writable({
    objectMode: true,
    highWaterMark,
    async write(chunk, _encoding, callback) { await sleep(1); accepted += 1; callback(); },
  });
  return { sink, accepted: () => accepted };
}

// 1. Ignoring backpressure: write everything at once.
{
  const { sink, accepted } = slowSink();
  let falseCount = 0;
  let peak = 0;
  for (let i = 0; i < 200; i += 1) {
    if (!sink.write(i)) falseCount += 1;
    peak = Math.max(peak, sink.writableLength);
  }
  console.log("ignoring the signal: write() said false", falseCount, "times, and the buffer held", peak, "chunks at once");
  sink.end();
  await once(sink, "finish");
  console.log("everything arrived in the end:", accepted());
}

// 2. Obeying it by hand: stop on false, continue on drain.
{
  const { sink, accepted } = slowSink();
  let peak = 0;
  for (let i = 0; i < 200; i += 1) {
    if (!sink.write(i)) await once(sink, "drain");                 // wait until there is room
    peak = Math.max(peak, sink.writableLength);
  }
  sink.end();
  await once(sink, "finish");
  console.log("obeying drain: the buffer never held more than", peak, "chunks | delivered:", accepted());
}

// 3. Letting pipeline do it.
{
  const { sink, accepted } = slowSink();
  let produced = 0;
  const source = Readable.from((function* () { for (let i = 0; i < 200; i += 1) { produced += 1; yield i; } })(), { highWaterMark: 4 });
  let peakAhead = 0;
  const watcher = setInterval(() => { peakAhead = Math.max(peakAhead, produced - accepted()); }, 1);
  await pipeline(source, sink);
  clearInterval(watcher);
  console.log("pipeline: the producer was never more than", peakAhead <= 20 ? "a few dozen" : peakAhead, "items ahead of the consumer | delivered:", accepted());
}

// 4. The high-water mark is a target, not a limit.
const target = new Writable({ highWaterMark: 5, write(_c, _e, cb) { setImmediate(cb); } });
console.log("write returns:", target.write("123"), target.write("456"), "(false once the buffered bytes reach 5)", "| writableLength:", target.writableLength, "| needDrain:", target.writableNeedDrain);
```

```text {filename="Output"}
ignoring the signal: write() said false 197 times, and the buffer held 200 chunks at once
everything arrived in the end: 200
obeying drain: the buffer never held more than 3 chunks | delivered: 200
pipeline: the producer was never more than a few dozen items ahead of the consumer | delivered: 200
write returns: true false (false once the buffered bytes reach 5) | writableLength: 6 | needDrain: true
```

Read the results:
- Ignoring the signal put (almost) all 200 chunks into the buffer at once. With 200 small numbers that is harmless. With 200 megabyte-sized chunks, it is an outage.
- Waiting for `drain` kept the buffer near its mark. Same data, same result, flat memory.
- `pipeline` applied backpressure along the whole chain without extra code.
- `write()` returned `false` as soon as the buffered amount **reached** the mark. The data was still accepted (it is a signal, not a refusal), which is why ignoring it silently works in a test and fails in production.

{{< part "ops" "Backpressure beyond streams" >}}

- **Always use `pipeline` or `for await` between a source and a destination.** Writing your own `on("data")` + `write()` loop without `drain` is the most common source of memory blow-ups in file and HTTP code.
- **HTTP responses need it too.** `res.write(chunk)` returns `false` when the client is slow. A server that streams a large file to a slow client and ignores this keeps the whole file in memory **per client**. `pipeline(fileStream, res)` handles it.
- **A slow client can hurt you.** Without backpressure and time-outs, many slow clients hold large buffers each. Set request and idle time-outs, limit concurrent responses, and prefer streaming responses.
- **Backpressure is a system design idea.** The same problem appears between services: a queue that grows without bound between a fast producer and a slow worker. Bound queues, apply limits, and shed or delay load deliberately (return `429` or `503`), instead of buffering until failure.
- **Measure the buffers.** `writableLength`, `readableLength` and the `needDrain` flags show how full a stream is. Export them as metrics for key streams.
- **Tune `highWaterMark` carefully.** A larger mark lets the producer run ahead (more throughput on bursty data, more memory). A smaller one reduces memory (more pauses). The defaults suit most cases.
- **Object mode needs thought.** The mark counts objects, so 16 big objects can still be a lot of memory. Set it based on the object size.
- **One slow consumer slows the chain.** That is correct: the chain moves at the speed of its slowest stage. Look for the slow stage with a profile instead of adding buffers.
- **Do not "fix" memory growth by raising limits.** If memory grows with input size, something ignores backpressure or collects data. Find that stage.
- **Test with a slow sink.** Add a deliberately slow writable to a test, and check that memory or `writableLength` stays bounded. It catches missing backpressure early.

| Symptom | Likely cause | First action |
|---|---|---|
| Memory grows while copying or streaming a big file | `write()` result ignored, or chunks collected | Use `pipeline`, or honour `drain` |
| One slow client uses lots of memory | Streaming without backpressure or time-outs | Use `pipeline` to the response, set time-outs |
| Process fast at first, then killed (OOM) | Producer much faster than consumer | Add backpressure, bound queues |
| `drain` never fires | Waiting for it when `write()` returned `true` | Wait only after a `false` result |

{{< part "impact" "What you can do now" >}}

- Explain the `write()` / `drain` protocol, and why ignoring it fills memory.
- Apply backpressure by hand, and let `pipeline` and `for await` do it for you.
- Recognise the same pattern between services, and bound queues deliberately.

{{< callout type="exercise" title="Exercise: Copy with backpressure and a progress count" >}}
Write `async function copyWithProgress(source, destination, onProgress)` that reads chunks from `source` (any async iterable of Buffers), writes them to `destination` (a Writable), and **waits for `drain` when `write` returns `false`** (do not use `pipeline` here, write the loop yourself). Call `onProgress(totalBytes)` after each chunk, and end the destination at the end. Prove with a slow destination that the destination's `writableLength` never exceeds its `highWaterMark` plus **one chunk**, and that all bytes arrived.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { once } from "node:events";
import { Readable, Writable } from "node:stream";
import { setTimeout as sleep } from "node:timers/promises";

async function copyWithProgress(source, destination, onProgress) {
  let total = 0;
  for await (const chunk of source) {
    if (!destination.write(chunk)) await once(destination, "drain");
    total += chunk.length;
    onProgress(total);
  }
  destination.end();
  await once(destination, "finish");
  return total;
}

const CHUNK = 1000;
const chunks = Array.from({ length: 100 }, () => Buffer.alloc(CHUNK, 1));
let received = 0;
let peak = 0;
const destination = new Writable({
  highWaterMark: 4096,
  async write(chunk, _encoding, callback) { await sleep(1); received += chunk.length; callback(); },
});
const sampler = setInterval(() => { peak = Math.max(peak, destination.writableLength); }, 1);

const progress = [];
const total = await copyWithProgress(Readable.from(chunks), destination, (bytes) => progress.push(bytes));
clearInterval(sampler);

assert.equal(total, 100_000);
assert.equal(received, 100_000);
assert.equal(progress.at(-1), 100_000);
assert.equal(progress.length, 100);
assert.ok(peak <= 4096 + CHUNK, `buffer grew to ${peak}`);
console.log("all bytes copied, and the buffer stayed within the mark plus one chunk");
```

</details>

{{< quiz id="bp1" q="What does write returning false mean?" options="The buffer is above the high-water mark, so wait for drain|The write failed and data was lost|The stream has ended" answer="0" explain="false means: stop writing for now. The data was accepted, and drain is emitted when the buffer has emptied." >}}

**Further reading**

- [Node.js documentation: Backpressuring in Streams](https://nodejs.org/en/learn/modules/backpressuring-in-streams)
- [Node.js documentation: writable.write](https://nodejs.org/api/stream.html#writablewritechunk-encoding-callback)
- [Node.js documentation: stream.Readable highWaterMark](https://nodejs.org/api/stream.html#new-streamreadableoptions)
