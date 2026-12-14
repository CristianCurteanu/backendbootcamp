---
title: 'Read IFF chunked data'
description: 'chunk was removed in Python 3.13. Read IFF and RIFF chunked data (WAV, AIFF) with a short struct-based function and know where it applies.'
linkTitle: 'Read IFF chunked data'
weight: 5
---

{{< part "concept" "Removed in Python 3.13" >}}

{{< callout type="warning" title="Removed module" >}}
`chunk` was **removed in Python 3.13** (deprecated in 3.11). It read **IFF-style chunked data**: files made of blocks with a 4-letter ID, a size and data. WAV, AIFF and some game and image formats use this layout. On Python 3.13 and newer, `import chunk` raises `ModuleNotFoundError`.
{{< /callout >}}

A chunk reader is only a few lines with `struct`. The difference between formats is the **byte order**: AIFF and IFF use big-endian (`>`), WAV (RIFF) uses little-endian (`<`).

{{< part "code" "Walk the chunks of a WAV file" >}}

```python {output=auto}
import io
import struct
import wave
from collections.abc import Iterator

def iter_chunks(data: bytes, start: int = 12, byte_order: str = "<") -> Iterator[tuple[bytes, bytes]]:
    pos = start
    while pos + 8 <= len(data):
        chunk_id, size = struct.unpack(f"{byte_order}4sI", data[pos : pos + 8])
        if pos + 8 + size > len(data):
            raise ValueError(f"chunk {chunk_id!r} is larger than the file")
        yield chunk_id, data[pos + 8 : pos + 8 + size]
        pos += 8 + size + (size % 2)          # chunks are padded to an even length

buffer = io.BytesIO()
with wave.open(buffer, "wb") as out:
    out.setnchannels(1)
    out.setsampwidth(2)
    out.setframerate(8000)
    out.writeframes(struct.pack("<4h", 0, 100, -100, 0))
data = buffer.getvalue()

print(data[:4], data[8:12])
for chunk_id, payload in iter_chunks(data):
    print(chunk_id, len(payload))
```

```text {filename="Output"}
b'RIFF' b'WAVE'
b'fmt ' 16
b'data' 8
```

- A chunk is: 4-byte ID, 4-byte size, then `size` bytes of data, and a padding byte if the size is odd.
- The `RIFF` or `FORM` header (12 bytes) comes first, so the loop starts at position 12.
- Use `>` for AIFF and `<` for WAV.

{{< part "ops" "Pitfalls and checks" >}}

- **Check the size** against the remaining data before you use it. A fake size in a user's file can make you read memory you should not, or run a long loop.
- Chunk order is not fixed. Do not assume `fmt ` comes first and `data` second.
- Unknown chunks must be **skipped**, not treated as errors.
- A size of zero can be valid.
- Community backports of `chunk` exist on PyPI. Check the maintainer and supported Python versions before you use one.

{{< part "impact" "What you can do now" >}}

- Explain the chunk layout of WAV and AIFF files.
- Iterate over chunks safely in either byte order.
- Validate sizes before reading.

{{< quiz id="chk1" q="Which byte order does a WAV file use for chunk sizes?" options="Little-endian|Big-endian|Text" answer="1" explain="RIFF and WAV use little-endian numbers. AIFF and IFF use big-endian." >}}
