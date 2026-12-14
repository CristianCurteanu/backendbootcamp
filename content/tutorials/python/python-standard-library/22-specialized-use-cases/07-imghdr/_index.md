---
title: 'Determine the type of an image'
description: 'imghdr was removed in Python 3.13. Detect image types from their first bytes, validate uploads safely and use Pillow when you need more.'
linkTitle: 'Determine the type of an image'
weight: 7
---

{{< part "concept" "Removed in Python 3.13" >}}

{{< callout type="warning" title="Removed module" >}}
`imghdr` was **removed in Python 3.13** (deprecated in 3.11). It guessed the type of an image from its **first bytes**. On Python 3.13 and newer, `import imghdr` raises `ModuleNotFoundError`.
{{< /callout >}}

Detecting a file type from its **content** (not its name) is important for upload handling. You can do it with a table of **signatures** (also called magic numbers).

{{< part "code" "Detect image types" >}}

```python {output=auto}
def image_type(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"BM"):
        return "bmp"
    return None

samples = {
    "logo.png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 8,
    "photo.jpg": b"\xff\xd8\xff\xe0" + b"\x00" * 8,
    "anim.gif": b"GIF89a" + b"\x00" * 8,
    "pic.webp": b"RIFF\x24\x00\x00\x00WEBPVP8 ",
    "fake.png": b"<?php echo 'hello'; ?>",
}
for name, content in samples.items():
    print(f"{name:10} -> {image_type(content)}")
```

```text {filename="Output"}
logo.png   -> png
photo.jpg  -> jpeg
anim.gif   -> gif
pic.webp   -> webp
fake.png   -> None
```

- Each format starts with fixed bytes. PNG: `\x89PNG`. JPEG: `FF D8 FF`. GIF: `GIF87a` or `GIF89a`.
- The file `fake.png` has a PNG **name** but is not an image. The content check finds it.

{{< part "ops" "Pitfalls and checks" >}}

{{< callout type="danger" title="Security" >}}
A signature check only proves the **first bytes** look right. An attacker can write a valid header followed by harmful data. For uploads: check the type from content, limit the size, **re-encode** the image with Pillow (`Image.open(f).convert("RGB").save(...)`), store it outside the web root, and generate your own file name.
{{< /callout >}}

- Never trust the file **extension** or the `Content-Type` header from the client.
- To read the format and size reliably, use Pillow: `Image.open(data).format` and `.size` (third-party, `pip install pillow`). It checks the file structure, not only the first bytes.
- For many formats (HEIC, AVIF, TIFF), use a library or `python-magic`.
- Community backports of `imghdr` exist on PyPI. Check the maintainer and supported Python versions before you use one.

{{< part "impact" "What you can do now" >}}

- Detect common image types from their signatures.
- Explain why extensions and headers are not enough.
- Follow a safe upload checklist.

{{< quiz id="img1" q="What should you trust to find an image's type?" options="The file content|The file extension|The Content-Type header" answer="1" explain="Check the bytes. Names and client headers can be faked." >}}
