---
title: 'Determine type of sound file'
description: 'sndhdr was removed in Python 3.13. Detect audio file types from their headers with a signature table, and use libraries for details.'
linkTitle: 'Determine type of sound file'
weight: 8
---

{{< part "concept" "Removed in Python 3.13" >}}

{{< callout type="warning" title="Removed module" >}}
`sndhdr` was **removed in Python 3.13** (deprecated in 3.11). It guessed the **type of a sound file** from its header. On Python 3.13 and newer, `import sndhdr` raises `ModuleNotFoundError`.
{{< /callout >}}

Like images, audio files start with **fixed signatures**. A short function detects the common ones. For details (duration, codec), use a library.

{{< part "code" "Detect audio types" >}}

```python {output=auto}
import io
import wave

def audio_type(data: bytes) -> str | None:
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:4] == b"FORM" and data[8:12] in (b"AIFF", b"AIFC"):
        return "aiff"
    if data[:4] == b".snd":
        return "au"
    if data[:4] == b"OggS":
        return "ogg"
    if data[:4] == b"fLaC":
        return "flac"
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return "mp3"
    return None

buffer = io.BytesIO()
with wave.open(buffer, "wb") as out:
    out.setnchannels(1)
    out.setsampwidth(2)
    out.setframerate(8000)
    out.writeframes(b"\x00\x00" * 8)

tests = {
    "real wav": buffer.getvalue(),
    "au": b".snd" + b"\x00" * 20,
    "flac": b"fLaC" + b"\x00" * 8,
    "mp3 tag": b"ID3\x04\x00",
    "text": b"hello world",
}
for name, content in tests.items():
    print(f"{name:9} -> {audio_type(content)}")
```

```text {filename="Output"}
real wav  -> wav
au        -> au
flac      -> flac
mp3 tag   -> mp3
text      -> None
```

- WAV is `RIFF....WAVE`. AIFF is `FORM....AIFF`. AU is `.snd`. Ogg is `OggS`. FLAC is `fLaC`. MP3 starts with `ID3`, or with a frame header (`FF Ex`).
- For WAV details, `wave` reads the parameters. For other formats, use `soundfile`, `mutagen` or `ffprobe`.

{{< part "ops" "Pitfalls and checks" >}}

- This detects the **container**, not whether the file is valid or safe.
- The MP3 frame check can have false matches on random data. Use it only as a hint.
- Limit upload size before you read data, and check the type again with a real decoder (for example `ffprobe`) before you trust the file.
- Never trust the file name or the `Content-Type` header.
- Community backports of `sndhdr` exist on PyPI. Check the maintainer and supported Python versions before you use one.

| Need | Use |
|---|---|
| Only the type | Signature check |
| Duration, bit rate, codec | `ffprobe` or `mutagen` |
| Decode samples | `soundfile`, `ffmpeg` |

{{< part "impact" "What you can do now" >}}

- Detect common audio containers from header bytes.
- Know the limits of a signature check.
- Choose a tool for deeper inspection.

{{< quiz id="snd1" q="What does an Ogg file start with?" options="OggS|RIFF|fLaC" answer="1" explain="Ogg files start with the four letters `OggS`." >}}
