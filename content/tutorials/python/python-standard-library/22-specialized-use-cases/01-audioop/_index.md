---
title: 'Manipulate raw audio data'
description: 'audioop was removed in Python 3.13. Measure loudness, change volume and mix raw audio samples with array and math as a replacement.'
linkTitle: 'Manipulate raw audio data'
weight: 1
---

{{< part "concept" "Removed in Python 3.13" >}}

{{< callout type="warning" title="Removed module" >}}
`audioop` was **removed in Python 3.13** (it was deprecated in 3.11). It worked on raw **PCM audio** bytes: loudness (`rms`), volume (`mul`), mixing (`add`). On Python 3.13 and newer, `import audioop` raises `ModuleNotFoundError`.
{{< /callout >}}

Raw audio is a list of numbers: each **sample** is the air pressure at one moment. With 16-bit audio, each sample is a whole number from -32768 to 32767. Python can do the same work with the `array` and `math` modules, or with NumPy for large data.

Community backports of removed modules exist on PyPI (for example `audioop-lts`). Check who maintains the package and which Python versions it supports before you depend on it.

{{< part "code" "Loudness, volume and clipping" >}}

```python {output=auto}
import array
import math

RATE = 8000

def sine(freq: float, ms: int, amplitude: int = 10_000) -> array.array:
    count = RATE * ms // 1000
    return array.array("h", (int(amplitude * math.sin(2 * math.pi * freq * i / RATE)) for i in range(count)))

def rms(samples: array.array) -> float:
    return math.sqrt(sum(s * s for s in samples) / len(samples))

def volume(samples: array.array, factor: float) -> array.array:
    clipped = (max(-32768, min(32767, int(s * factor))) for s in samples)
    return array.array("h", clipped)

tone = sine(440, 100)
print(len(tone), "samples")
print("rms:", round(rms(tone)))
print("half volume rms:", round(rms(volume(tone, 0.5))))
print("peak after x4:", max(volume(tone, 4.0)))
```

```text {filename="Output"}
800 samples
rms: 7071
half volume rms: 3535
peak after x4: 32767
```

- `array("h", ...)` stores 16-bit signed numbers. `tobytes()` gives the raw bytes.
- **RMS** (root mean square) measures loudness. A sine wave with amplitude 10,000 has an RMS of about 7,071.
- **Clipping** limits values to the 16-bit range. Without it, loud sounds wrap around and make noise.

{{< part "ops" "Pitfalls and checks" >}}

- Know the **format** of the bytes: sample width (1, 2 or 4 bytes), number of channels and byte order. Wrong settings sound like noise.
- Python loops are **slow** for long audio. Use NumPy (`numpy.frombuffer`) for minutes of audio.
- Mixing two sounds: add the samples, then clip. Never add without clipping.
- For real audio work (resample, convert, encode), use `soundfile`, `pydub` or `ffmpeg`.

| Old `audioop` function | Replacement |
|---|---|
| `audioop.rms(data, 2)` | `math.sqrt(sum(s*s) / n)` or `numpy.sqrt(numpy.mean(x**2))` |
| `audioop.mul(data, 2, f)` | Multiply each sample, then clip |
| `audioop.add(a, b, 2)` | Add sample by sample, then clip |

{{< part "impact" "What you can do now" >}}

- Explain what raw audio samples are.
- Compute loudness and change volume without `audioop`.
- Avoid clipping and format mistakes.

{{< quiz id="ao1" q="What must you do after multiplying samples by a large factor?" options="Clip to the 16-bit range|Nothing|Convert to text" answer="1" explain="Without clipping, values wrap around and cause loud noise." >}}
