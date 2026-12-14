---
title: 'Read and write WAV files'
description: 'Read and write WAV audio files with wave. Create a tone, inspect parameters, read frames and avoid format mistakes.'
linkTitle: 'Read and write WAV files'
weight: 4
---

{{< part "concept" "Why wave" >}}

**WAV** is the most common uncompressed audio format. The **wave** module reads and writes PCM WAV files in pure Python. Use it for tests, tones, simple analysis, or reading the header of uploaded audio.

It supports **uncompressed PCM only**. For MP3, FLAC or other formats, use `ffmpeg` or `soundfile`.

{{< part "code" "Write a tone and read it back" >}}

```python {output=auto}
import array
import math
import tempfile
import wave
from pathlib import Path

RATE = 8000
tone = array.array("h", (int(8000 * math.sin(2 * math.pi * 440 * i / RATE)) for i in range(RATE // 10)))

with tempfile.TemporaryDirectory() as folder:
    path = Path(folder, "tone.wav")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)          # mono
        out.setsampwidth(2)          # 2 bytes = 16 bit
        out.setframerate(RATE)
        out.writeframes(tone.tobytes())

    with wave.open(str(path), "rb") as src:
        print(src.getnchannels(), src.getsampwidth(), src.getframerate(), src.getnframes())
        print("seconds:", src.getnframes() / src.getframerate())
        frames = array.array("h")
        frames.frombytes(src.readframes(src.getnframes()))
        print("peak:", max(frames), "first samples:", list(frames[:3]))
```

```text {filename="Output"}
1 2 8000 800
seconds: 0.1
peak: 8000 first samples: [0, 2709, 5099]
```

- `setnchannels`, `setsampwidth` and `setframerate` must be set **before** `writeframes`.
- A **frame** has one sample per channel. `getnframes()` counts frames, not bytes.
- `readframes(n)` returns `n` frames as `bytes`. Convert them with `array` or `struct`.

{{< part "ops" "Pitfalls and checks" >}}

- `wave.Error: unknown format` or `not a WAV file` means the file is not PCM WAV, for example a compressed or float WAV. Convert it first.
- Sample width 1 is **unsigned** (0-255). Widths 2 and 4 are **signed**.
- Do not read a huge file with one `readframes(getnframes())`. Read in chunks (for example 4096 frames).
- Validate uploaded files: check channels, rate and size before you process them.
- WAV files over 4 GB are not supported by this format.

```python {output=auto}
import io
import wave

try:
    wave.open(io.BytesIO(b"this is not a wav file"), "rb")
except (wave.Error, EOFError) as error:
    print(f"{type(error).__module__}.{type(error).__name__}")
```

```text {filename="Output"}
wave.Error
```

{{< part "impact" "What you can do now" >}}

- Create and read WAV files.
- Convert frames to numbers and back.
- Validate audio input.

{{< quiz id="wav1" q="What is a frame in a stereo WAV file?" options="One sample per channel|One byte|One second" answer="1" explain="A frame has one sample for each channel, so two samples in stereo." >}}
