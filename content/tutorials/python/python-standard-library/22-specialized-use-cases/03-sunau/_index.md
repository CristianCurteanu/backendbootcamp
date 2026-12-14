---
title: 'Read and write Sun AU files'
description: 'sunau was removed in Python 3.13. Read and write the simple Sun AU audio header with struct and know which libraries handle AU files today.'
linkTitle: 'Read and write Sun AU files'
weight: 3
---

{{< part "concept" "Removed in Python 3.13" >}}

{{< callout type="warning" title="Removed module" >}}
`sunau` was **removed in Python 3.13** (deprecated in 3.11). It handled **Sun AU** audio files (`.au`), a simple format from old Unix systems. On Python 3.13 and newer, `import sunau` raises `ModuleNotFoundError`.
{{< /callout >}}

The AU format is very simple: a 24-byte header, then raw samples. You can handle it with `struct`. For other work, use `soundfile` or `ffmpeg`.

{{< part "code" "Write and read an AU header" >}}

```python {output=auto}
import struct

MAGIC = b".snd"
ENCODING_PCM16 = 3

def write_au(samples: list[int], rate: int = 8000, channels: int = 1) -> bytes:
    data = struct.pack(f">{len(samples)}h", *samples)
    header = struct.pack(">4sIIIII", MAGIC, 24, len(data), ENCODING_PCM16, rate, channels)
    return header + data

def read_au(blob: bytes) -> dict[str, object]:
    magic, offset, size, encoding, rate, channels = struct.unpack(">4sIIIII", blob[:24])
    if magic != MAGIC:
        raise ValueError("not an AU file")
    raw = blob[offset : offset + size]
    return {"rate": rate, "channels": channels, "encoding": encoding, "samples": list(struct.unpack(f">{len(raw) // 2}h", raw))}

blob = write_au([0, 500, -500, 0], rate=8000)
print(len(blob), blob[:4])
print(read_au(blob))
```

```text {filename="Output"}
32 b'.snd'
{'rate': 8000, 'channels': 1, 'encoding': 3, 'samples': [0, 500, -500, 0]}
```

- The header has 6 fields: magic number `.snd`, data offset, data size, encoding, sample rate and channels. All are **big-endian**.
- Encoding `3` means 16-bit linear PCM. Other values exist (for example `1` is 8-bit mu-law).
- The data starts at the **offset** from the header, not always at byte 24.

{{< part "ops" "Pitfalls and checks" >}}

- Always check the magic number before you parse.
- A data size of `0xFFFFFFFF` means "unknown, until the end of the file". Handle it when reading streams.
- This code reads **PCM16** only. Other encodings (mu-law, float) need decoding.
- For conversion, run `ffmpeg -i sound.au sound.wav`, or use `soundfile` (third-party).
- Community backports of `sunau` exist on PyPI. Check the maintainer and supported Python versions before you use one.

{{< part "impact" "What you can do now" >}}

- Explain the AU header.
- Write and read a simple AU file with `struct`.
- Choose a conversion tool for other encodings.

{{< quiz id="au1" q="What are the first 4 bytes of an AU file?" options=".snd|RIFF|FORM" answer="1" explain="The magic number of Sun AU is the text `.snd`." >}}
