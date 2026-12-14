---
title: 'Conversions between color systems'
description: 'Convert colors between RGB, HSV, HLS and YIQ with colorsys. Build lighter and darker shades and convert hex color codes.'
linkTitle: 'Conversions between color systems'
weight: 6
---

{{< part "concept" "Why colorsys" >}}

Computers store colors as **RGB** (red, green, blue). People think in **hue, saturation and lightness**: "the same blue, but lighter". **colorsys** converts between these systems. Backend uses: generate chart colors, avatars, theme palettes, or check contrast.

All values in `colorsys` are **floats from 0.0 to 1.0**, not 0 to 255.

{{< part "code" "Convert and shade colors" >}}

```python {output=auto}
import colorsys

def hex_to_rgb(code: str) -> tuple[float, float, float]:
    code = code.lstrip("#")
    return tuple(int(code[i : i + 2], 16) / 255 for i in (0, 2, 4))

def rgb_to_hex(r: float, g: float, b: float) -> str:
    return "#{:02x}{:02x}{:02x}".format(round(r * 255), round(g * 255), round(b * 255))

orange = hex_to_rgb("#f26a2e")
h, s, v = colorsys.rgb_to_hsv(*orange)
print(round(h * 360), round(s, 2), round(v, 2))

h2, l, s2 = colorsys.rgb_to_hls(*orange)
lighter = colorsys.hls_to_rgb(h2, min(1.0, l + 0.2), s2)
print(rgb_to_hex(*orange), "->", rgb_to_hex(*lighter))

palette = [rgb_to_hex(*colorsys.hsv_to_rgb(i / 5, 0.6, 0.9)) for i in range(5)]
print(palette)
```

```text {filename="Output"}
18 0.81 0.95
#f26a2e -> #f8ae8e
['#e65c5c', '#cae65c', '#5ce693', '#5c93e6', '#ca5ce6']
```

- `rgb_to_hsv` returns hue (0-1, multiply by 360 for degrees), saturation and value.
- `rgb_to_hls` returns hue, **lightness** and saturation. Note the order: **H, L, S**.
- To change brightness, convert, change `l` or `v`, and convert back.
- Evenly spaced hues (`i / 5`) make a palette of different colors.

{{< part "ops" "Pitfalls and checks" >}}

- The function names have **different argument order**: `hls_to_rgb(h, l, s)`, but `hsv_to_rgb(h, s, v)`.
- Values must be inside 0.0 to 1.0. Clamp them before converting (`min`, `max`).
- Rounding: converting back and forth can change a value by one step.
- This is not for color **accuracy** (print, wide-gamut displays). For that, use a color library.
- For web accessibility, check **contrast ratio** between text and background. Aim for at least 4.5:1 for normal text.

{{< part "impact" "What you can do now" >}}

- Convert between RGB, HSV and HLS.
- Create lighter, darker and evenly spaced colors.
- Avoid the argument order and range mistakes.

{{< quiz id="col2" q="What range do colorsys values use?" options="0.0 to 1.0|0 to 255|0 to 360" answer="1" explain="All components are floats between 0 and 1." >}}
