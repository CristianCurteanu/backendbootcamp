---
title: 'Access to OSS-compatible audio devices'
description: 'ossaudiodev was removed in Python 3.13. Generate audio data yourself and play it with sounddevice or the system player instead.'
linkTitle: 'Access to OSS-compatible audio devices'
weight: 9
---

{{< part "concept" "Removed in Python 3.13" >}}

{{< callout type="warning" title="Removed module" >}}
`ossaudiodev` was **removed in Python 3.13** (deprecated in 3.11). It gave access to **OSS** (Open Sound System), an old Linux and BSD audio interface that modern systems no longer use. Linux desktops use ALSA, PulseAudio or PipeWire. On Python 3.13 and newer, `import ossaudiodev` raises `ModuleNotFoundError`.
{{< /callout >}}

Playing sound is a **desktop** task. A backend server normally does not play audio. It creates audio files or streams. This lesson shows how to **create** the audio, which does not depend on any device.

{{< part "code" "Create audio data" >}}

```python {output=auto}
import array
import math

RATE = 16000

def tone(freq: float, seconds: float, volume: float = 0.5) -> array.array:
    count = int(RATE * seconds)
    amplitude = int(32767 * volume)
    return array.array("h", (int(amplitude * math.sin(2 * math.pi * freq * i / RATE)) for i in range(count)))

beep = tone(880, 0.25)
print(len(beep), "samples,", len(beep.tobytes()), "bytes")
print(max(beep) <= 32767, min(beep) >= -32768)
```

```text {filename="Output"}
4000 samples, 8000 bytes
True True
```

Playing it on a computer with the third-party package `sounddevice` (`pip install sounddevice numpy`). This needs a sound card, so it is not run here:

```python {norun=true}
import numpy as np
import sounddevice as sd

samples = np.sin(2 * np.pi * 880 * np.arange(16000 * 0.25) / 16000).astype("float32")
sd.play(samples * 0.5, samplerate=16000)
sd.wait()                                     # wait until playback ends
```

To save the sound as a file instead, write it with the `wave` module (previous lessons) and let the user play it.

{{< part "ops" "Pitfalls and checks" >}}

- Old code that uses `ossaudiodev.open("w")` and `/dev/dsp` fails on modern systems. Port it to `sounddevice`, `pyaudio` or a system command (`aplay`, `afplay`).
- On servers, containers and CI, there is **no sound device**. Create files, not playback.
- Keep volume below 1.0. Loud sounds can hurt ears and clip.
- Tell users what sample rate and format your data has. Mismatches sound too fast, too slow or like noise.

| Need | Use |
|---|---|
| Create sound files | `wave`, `soundfile` |
| Play sound on a desktop | `sounddevice`, `pyaudio` |
| Convert formats | `ffmpeg` |

{{< part "impact" "What you can do now" >}}

- Explain why `ossaudiodev` is gone.
- Generate a tone as raw samples.
- Pick a modern playback or file approach.

{{< quiz id="oss1" q="What should a backend server usually do with audio?" options="Create or stream files|Play it on its own speakers|Use ossaudiodev" answer="1" explain="Servers have no sound device. They produce files or streams for clients." >}}
