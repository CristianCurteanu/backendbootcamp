---
title: "Buffers and Binary Data"
linkTitle: "Buffers and Binary Data"
description: "Work with raw bytes using Buffer and typed arrays, convert between text encodings, read and write binary fields, and avoid common bugs with memory sharing."
weight: 2
---

{{< part "concept" "Why bytes are not strings" >}}

Everything outside your program is **bytes**: a file, a network packet, a database column, an HTTP body. A JavaScript string is a sequence of **text characters**, and the link between them is an **encoding** such as UTF-8. Mixing the two causes the oldest bugs in programming: text that turns into `ï¿½`, lengths that count characters instead of bytes, and data that is corrupted because it was treated as text.

`Buffer` is Node.js's class for a fixed-size sequence of bytes. It is a subclass of `Uint8Array`, so all typed-array tools work on it. You create buffers from text (`Buffer.from("héllo", "utf8")`), from bytes (`Buffer.from([1, 2, 3])`), or empty (`Buffer.alloc(n)`, zero-filled). You read and write **binary fields** with methods such as `readUInt16BE`, `writeUInt32LE` and `readBigUInt64BE`, where **BE** and **LE** mean **big-endian** and **little-endian**: the order of bytes of a number. Network protocols nearly always use big-endian ("network byte order").

The text encodings you will use: `utf8` (default), `hex`, `base64`, `base64url`, `latin1`, and `utf16le`.

{{< part "code" "Encode, decode and parse a binary frame" >}}

```js {output=auto}
import { StringDecoder } from "node:string_decoder";

const text = "héllo €";
const bytes = Buffer.from(text, "utf8");
console.log("characters vs bytes:", text.length, bytes.length, "| bytes:", bytes);
console.log("Buffer.byteLength agrees:", Buffer.byteLength(text), "| back to text:", bytes.toString("utf8"));
console.log("hex:", bytes.toString("hex"), "| base64:", bytes.toString("base64"), "| base64url:", Buffer.from([251, 255]).toString("base64url"));
console.log("decoding with the wrong encoding corrupts text:", bytes.toString("latin1"));

const cut = bytes.subarray(0, 2);                      // cuts the two-byte 'é' in half
console.log("a cut multi-byte character:", JSON.stringify(cut.toString("utf8")));
const decoder = new StringDecoder("utf8");
console.log("StringDecoder keeps partial characters between chunks:", JSON.stringify(decoder.write(bytes.subarray(0, 2)) + decoder.write(bytes.subarray(2))));

const view = bytes.subarray(0, 3);                     // a view: shares memory
const copy = Buffer.from(bytes.subarray(0, 3));        // a copy: its own memory
bytes[0] = 0x48;                                       // 'h' -> 'H'
console.log("subarray shares memory, copy does not:", view.toString("utf8"), "|", copy.toString("utf8"));

console.log("alloc is zero-filled:", Buffer.alloc(4), "| concat:", Buffer.concat([Buffer.from("ab"), Buffer.from("cd")]).toString());
console.log("comparison:", Buffer.from("a").equals(Buffer.from("a")), Buffer.compare(Buffer.from("a"), Buffer.from("b")), "| indexOf:", Buffer.from("hello world").indexOf("world"));

// A binary message: 1 byte type, 2 bytes length (big-endian), then the payload.
function encodeMessage(type, payload) {
  const body = Buffer.from(payload, "utf8");
  const frame = Buffer.alloc(3 + body.length);
  frame.writeUInt8(type, 0);
  frame.writeUInt16BE(body.length, 1);
  body.copy(frame, 3);
  return frame;
}
function decodeMessage(frame) {
  if (frame.length < 3) throw new RangeError("frame too short");
  const length = frame.readUInt16BE(1);
  if (frame.length < 3 + length) throw new RangeError("frame is incomplete");
  return { type: frame.readUInt8(0), payload: frame.toString("utf8", 3, 3 + length) };
}
const frame = encodeMessage(7, "héllo");
console.log("frame:", frame.toString("hex"), "->", decodeMessage(frame));
try { decodeMessage(frame.subarray(0, 5)); } catch (error) { console.log("a truncated frame is detected:", error.message); }

const numbers = Buffer.alloc(8);
numbers.writeUInt32BE(1, 0);
numbers.writeUInt32LE(1, 4);
console.log("big-endian vs little-endian 1:", numbers.toString("hex"));
console.log("bigint fields:", Buffer.from("ffffffffffffffff", "hex").readBigUInt64BE(), "| out-of-range write throws:", (() => { try { Buffer.alloc(1).writeUInt8(300); } catch (e) { return e.code; } })());

const raw = Buffer.alloc(4);
raw.set([1, 0, 2, 0]);
const typed = new Uint16Array(raw.buffer, raw.byteOffset, 2);       // a typed array over the same memory
console.log("typed array over the same bytes (little-endian machine):", [...typed], "| TextEncoder:", new TextEncoder().encode("é"));
console.log("small Buffer.from() buffers live in a shared pool, so their byteOffset is not always 0:", Buffer.from("x").byteOffset >= 0, "| always pass byteOffset and length to a typed array view");
```

```text {filename="Output"}
characters vs bytes: 7 10 | bytes: <Buffer 68 c3 a9 6c 6c 6f 20 e2 82 ac>
Buffer.byteLength agrees: 10 | back to text: héllo €
hex: 68c3a96c6c6f20e282ac | base64: aMOpbGxvIOKCrA== | base64url: -_8
decoding with the wrong encoding corrupts text: hÃ©llo â¬
a cut multi-byte character: "h�"
StringDecoder keeps partial characters between chunks: "héllo €"
subarray shares memory, copy does not: Hé | hé
alloc is zero-filled: <Buffer 00 00 00 00> | concat: abcd
comparison: true -1 | indexOf: 6
frame: 07000668c3a96c6c6f -> { type: 7, payload: 'héllo' }
a truncated frame is detected: frame is incomplete
big-endian vs little-endian 1: 0000000101000000
bigint fields: 18446744073709551615n | out-of-range write throws: ERR_OUT_OF_RANGE
typed array over the same bytes (little-endian machine): [ 1, 2 ] | TextEncoder: Uint8Array(2) [ 195, 169 ]
small Buffer.from() buffers live in a shared pool, so their byteOffset is not always 0: true | always pass byteOffset and length to a typed array view
```

Read the results:
- `"héllo €"` is 7 characters but 10 bytes, because `é` takes 2 bytes and `€` takes 3 in UTF-8. Always size and cut data by bytes, not by `string.length`.
- A chunk boundary in the middle of a character corrupts it. `StringDecoder` holds the partial bytes until the rest arrives. Streams of text need it (or `setEncoding`).
- `subarray` is a view and shares memory. A change in the original showed through the view but not through the copy. The same holds for typed arrays: build them with `byteOffset`, because small buffers from `Buffer.from` can sit inside a shared pool.
- The binary frame stores the length as two bytes in big-endian order, and the decoder checks the length before it reads the payload.

{{< part "ops" "Handling bytes safely" >}}

- **Always know the encoding.** Decode with the encoding the data **actually** uses (`Content-Type` charset, a protocol rule). Never assume `utf8` for data from unknown sources, and decide how to treat invalid bytes (`TextDecoder` with `fatal: true` throws on them).
- **Count bytes, not characters,** for limits: HTTP body limits, database column sizes and protocol length fields. Use `Buffer.byteLength(string)`.
- **Validate lengths before you read.** A length field from the network is untrusted. Check it against the bytes available and against a **maximum**, or an attacker can make you allocate gigabytes (`Buffer.alloc(attackerLength)`).
- **`Buffer.allocUnsafe` can expose old memory.** It does not zero the memory. Use it only when you overwrite every byte immediately. Default to `Buffer.alloc`.
- **`subarray` and `slice` share memory.** A small view keeps a big buffer alive (a memory leak), and a write through one view changes the other. Copy with `Buffer.from(view)` when you keep data for long or modify it.
- **Do not concatenate buffers in a loop.** `Buffer.concat` copies every time (quadratic). Collect chunks in an array and concatenate once, or process them as a stream.
- **Compare secrets in constant time.** `buf.equals` can stop at the first difference and leak timing. Use `crypto.timingSafeEqual` for tokens and signatures (the security module explains this).
- **Mind the endianness.** Use the order that the protocol or file format defines, and name it in the function (`readUInt32BE`). Do not rely on the platform's byte order.
- **Be careful with `Buffer` in JSON.** `JSON.stringify(buffer)` gives `{"type":"Buffer","data":[...]}`. Encode to `base64` or `hex` explicitly for transport.
- **Memory is outside the V8 heap.** Large buffers count in `external` and `arrayBuffers`, not `heapUsed`. Watch `rss` and those fields for leaks.
- **Prefer web-standard `Uint8Array`, `TextEncoder` and `TextDecoder`** in code that must run in both Node.js and browsers, and use `Buffer` where you need Node.js conveniences.

| Symptom | Likely cause | First action |
|---|---|---|
| `�` or `Ã©` in output | Wrong encoding on read or write | Decode with the right charset, and set it on output |
| Text broken only on large inputs | A multi-byte character split across chunks | Use `StringDecoder` or `setEncoding("utf8")` |
| Process memory spikes on one request | Untrusted length used to allocate | Cap lengths before allocating |
| `ERR_OUT_OF_RANGE` | Value does not fit the field width | Validate, or use a wider field |
| Data changes "by itself" | Two views share one buffer | Copy where you need independence |

{{< part "impact" "What you can do now" >}}

- Convert between text and bytes with the right encoding, and count bytes correctly.
- Read and write binary fields with a stated byte order, and validate lengths.
- Avoid shared-memory, partial-character and allocation mistakes.

{{< callout type="exercise" title="Exercise: A length-prefixed frame parser" >}}
Write `class FrameParser` that accepts arbitrary chunks of bytes through `push(chunk)` and returns an array of **complete messages** (as strings) found so far. A message is a 2-byte big-endian length followed by that many bytes of UTF-8. A message may arrive split across chunks (even one byte at a time), and one chunk may contain several messages. Reject (throw `RangeError`) a length larger than `maxLength` (a constructor option, default 1024) **before** waiting for the body. Test with a byte-at-a-time feed, a combined chunk, a split multi-byte character, and an oversize length.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

class FrameParser {
  #pending = Buffer.alloc(0);
  #max;

  constructor({ maxLength = 1024 } = {}) { this.#max = maxLength; }

  push(chunk) {
    this.#pending = this.#pending.length === 0 ? Buffer.from(chunk) : Buffer.concat([this.#pending, chunk]);
    const messages = [];
    while (this.#pending.length >= 2) {
      const length = this.#pending.readUInt16BE(0);
      if (length > this.#max) throw new RangeError(`frame of ${length} bytes exceeds the limit of ${this.#max}`);
      if (this.#pending.length < 2 + length) break;                         // wait for the rest
      messages.push(this.#pending.toString("utf8", 2, 2 + length));
      this.#pending = this.#pending.subarray(2 + length);
    }
    return messages;
  }
}

const frame = (text) => { const body = Buffer.from(text); const head = Buffer.alloc(2); head.writeUInt16BE(body.length); return Buffer.concat([head, body]); };

const oneByOne = new FrameParser();
const collected = [];
for (const byte of frame("héllo")) collected.push(...oneByOne.push(Buffer.from([byte])));
assert.deepEqual(collected, ["héllo"]);

const combined = new FrameParser();
assert.deepEqual(combined.push(Buffer.concat([frame("a"), frame("bc"), frame("")])), ["a", "bc", ""]);

const split = new FrameParser();
const euro = frame("€uro");
assert.deepEqual(split.push(euro.subarray(0, 4)), []);                     // cuts the 3-byte euro sign
assert.deepEqual(split.push(euro.subarray(4)), ["€uro"]);

const limited = new FrameParser({ maxLength: 10 });
assert.throws(() => limited.push(Buffer.from([0xff, 0xff])), RangeError);
console.log("frames are reassembled across chunks");
```

</details>

{{< quiz id="buf1" q="Why use Buffer.byteLength(text) instead of text.length for size limits?" options="Characters can take more than one byte|length is slower|byteLength is required by JSON" answer="0" explain="String length counts UTF-16 code units, while limits on wire formats and columns count bytes, and characters such as e with an accent or the euro sign need several bytes." >}}

**Further reading**

- [Node.js documentation: Buffer](https://nodejs.org/api/buffer.html)
- [MDN: TypedArray](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/TypedArray)
- [Node.js documentation: string_decoder](https://nodejs.org/api/string_decoder.html)
