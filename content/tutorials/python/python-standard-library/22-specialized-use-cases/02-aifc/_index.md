---
title: 'Read and write AIFF and AIFC files'
description: 'aifc was removed in Python 3.13. Understand the AIFF file layout, read its header with struct, and use soundfile or ffmpeg for real audio work.'
linkTitle: 'Read and write AIFF and AIFC files'
weight: 2
---

{{< part "concept" "Removed in Python 3.13" >}}

{{< callout type="warning" title="Removed module" >}}
`aifc` was **removed in Python 3.13** (deprecated in 3.11). It read and wrote **AIFF** audio files, an Apple format used by older audio software. On Python 3.13 and newer, `import aifc` raises `ModuleNotFoundError`.
{{< /callout >}}

An AIFF file is a set of **chunks**: a 4-letter name, a 4-byte size, then data. You can read the header yourself with `struct`. For real conversion, use `soundfile` (libsndfile) or `ffmpeg`.

{{< part "code" "Build and read an AIFF header" >}}

The sample rate is stored as an 80-bit extended float. These two helpers convert it.

```python {output=auto}
import struct

def encode_rate(rate: int) -> bytes:
    exponent = rate.bit_length() - 1
    return struct.pack(">HQ", 16383 + exponent, rate << (63 - exponent))

def decode_rate(raw: bytes) -> int:
    exponent, mantissa = struct.unpack(">HQ", raw)
    return round(mantissa * 2 ** ((exponent & 0x7FFF) - 16383 - 63))

def make_aiff(samples: bytes, rate: int = 8000, channels: int = 1) -> bytes:
    frames = len(samples) // 2 // channels
    comm = struct.pack(">hIh", channels, frames, 16) + encode_rate(rate)
    ssnd = struct.pack(">II", 0, 0) + samples
    body = b"AIFF" + b"COMM" + struct.pack(">I", len(comm)) + comm + b"SSND" + struct.pack(">I", len(ssnd)) + ssnd
    return b"FORM" + struct.pack(">I", len(body)) + body

def read_aiff_info(data: bytes) -> dict[str, int]:
    assert data[:4] == b"FORM" and data[8:12] == b"AIFF", "not an AIFF file"
    pos = 12
    while pos < len(data):
        chunk_id, size = struct.unpack(">4sI", data[pos : pos + 8])
        if chunk_id == b"COMM":
            channels, frames, bits = struct.unpack(">hIh", data[pos + 8 : pos + 16])
            return {"channels": channels, "frames": frames, "bits": bits, "rate": decode_rate(data[pos + 16 : pos + 26])}
        pos += 8 + size + (size % 2)
    raise ValueError("no COMM chunk")

audio = make_aiff(struct.pack(">4h", 0, 1000, -1000, 0), rate=44100)
print(audio[:4], audio[8:12])
print(read_aiff_info(audio))
```

```text {filename="Output"}
b'FORM' b'AIFF'
{'channels': 1, 'frames': 4, 'bits': 16, 'rate': 44100}
```

- AIFF uses **big-endian** numbers (`>` in `struct`).
- The `COMM` chunk holds channels, frames, bits per sample and the sample rate. The `SSND` chunk holds the sound data.
- Chunks are padded to an **even** size.

{{< part "ops" "Pitfalls and checks" >}}

- Check the `FORM` and `AIFF` (or `AIFC` for compressed) markers first. Reject other files.
- Check chunk sizes against the data length before you read. A bad size in an uploaded file can make you read past the end.
- This example reads uncompressed AIFF only. **AIFC** may use compression. Use a library for those.
- For production, convert with `ffmpeg -i input.aiff output.wav`, or read with `soundfile.read("input.aiff")` (third-party, `pip install soundfile`).
- Community backports of `aifc` exist on PyPI. Check the maintainer and supported Python versions before you use one.

{{< part "impact" "What you can do now" >}}

- Explain the AIFF chunk layout.
- Read an AIFF header with `struct`.
- Pick a library or `ffmpeg` for real audio files.

{{< quiz id="aif1" q="Which byte order does AIFF use?" options="Big-endian|Little-endian|Native" answer="1" explain="AIFF stores numbers in big-endian order." >}}
