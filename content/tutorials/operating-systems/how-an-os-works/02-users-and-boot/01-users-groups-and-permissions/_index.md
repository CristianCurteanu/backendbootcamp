---
title: "Users, Groups and Permissions"
linkTitle: "Users, Groups and Permissions"
description: "Learn how Linux decides who may read, write or run a file, how to read and set permission modes, and how to give services only the rights they need."
weight: 1
---

{{< part "concept" "Why permissions exist" >}}

Many users and programs share one machine. The kernel must decide **who may do what**. Every process runs as a **user** (a user ID, `uid`) with **groups** (group IDs, `gid`). Every file has an **owner**, a **group** and a **mode**.

The mode has three sets of three bits: **read** (`r`, 4), **write** (`w`, 2) and **execute** (`x`, 1), for the **owner**, the **group** and **everyone else**. So `rwxr-x---` is `750` in octal.

The user `root` (uid 0) can bypass these checks. This is why you give services a **normal user** with only the rights they need (**least privilege**).

For **directories**: `r` lists the names, `w` creates and removes entries, and `x` is needed to **enter** the directory.

The kernel compares the process identity with the owner, group and mode of the file.

```mermaid
flowchart TD
  A["process: uid, gid"] --> B{"is owner?"}
  B -->|"yes"| O["use owner bits"]
  B -->|"no"| C{"in file group?"}
  C -->|"yes"| G["use group bits"]
  C -->|"no"| X["use other bits"]
```

{{< part "code" "Read and set permissions" >}}

```python {output=auto}
import os
import stat
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    secret = Path(folder, "secret.key")
    secret.write_text("token", encoding="utf-8")
    secret.chmod(0o640)                                     # rw-r-----
    mode = secret.stat().st_mode
    print(stat.filemode(mode), oct(stat.S_IMODE(mode)))
    print("owner can write:", os.access(secret, os.W_OK))
    print("owner matches me:", secret.stat().st_uid == os.getuid())

    old = os.umask(0o022)                                   # default mask for new files
    created = Path(folder, "new.txt")
    created.write_text("x", encoding="utf-8")
    print("new file mode:", oct(stat.S_IMODE(created.stat().st_mode)))
    os.umask(old)
```

```text {filename="Output"}
-rw-r----- 0o640
owner can write: True
owner matches me: True
new file mode: 0o644
```

- The 9 characters after the first one are the owner, group and other permissions.
- `umask` **removes** bits from the mode of new files. A file is created with `666` and a directory with `777`, minus the mask. With `022`, a file gets `644`.

Missing `x` on a directory:

```python {output=auto}
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    box = Path(folder, "box")
    box.mkdir()
    (box / "inside.txt").write_text("hi", encoding="utf-8")
    box.chmod(0o600)                                        # no x: cannot enter
    try:
        (box / "inside.txt").read_text(encoding="utf-8")
    except PermissionError as error:
        print("PermissionError:", error.errno)
    box.chmod(0o700)
    print((box / "inside.txt").read_text(encoding="utf-8"))
```

```text {filename="Output"}
PermissionError: 13
hi
```

{{< part "ops" "Permissions in real systems" >}}

- **Secrets must be private:** `chmod 600` for private keys and `.env` files. SSH refuses keys that others can read.
- **Never use `chmod 777`.** It lets every user change the file. Find the real owner and group problem instead.
- **Run services as their own user,** not as `root`. If the service is attacked, the damage is limited.
- **Check who you are:** `id` shows your uid and groups.

```bash {output=auto}
id -un >/dev/null && echo "id works"
umask
touch demo.txt && chmod 640 demo.txt && ls -l demo.txt | cut -c1-10
```

```text {filename="Output"}
id works
0002
-rw-r-----
```

| Symptom | Likely cause | First action |
|---|---|---|
| `PermissionError: [Errno 13]` | Mode, owner or a directory without `x` | Run `ls -ld` on the file **and every parent directory** |
| New files have unexpected modes | `umask` of the process | Print `umask`, set modes explicitly for secrets |
| A service cannot write its log | Runs as another user | Change the folder owner to the service user |

{{< part "impact" "What you can do now" >}}

- Read a mode like `rw-r-----` and its octal form `640`.
- Set safe modes for secrets, and explain `umask` and directory `x`.
- Explain why services should not run as root.

{{< callout type="exercise" title="Exercise: Convert a mode to text" >}}
Write `mode_to_text(mode)` that turns an integer mode such as `0o640` into the nine-character text `rw-r-----`, using bit operations only. Check it against `stat.filemode`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import stat

def mode_to_text(mode: int) -> str:
    text = ""
    for shift in (6, 3, 0):                      # owner, group, other
        bits = (mode >> shift) & 0b111
        text += "r" if bits & 4 else "-"
        text += "w" if bits & 2 else "-"
        text += "x" if bits & 1 else "-"
    return text

assert mode_to_text(0o640) == "rw-r-----"
assert mode_to_text(0o755) == "rwxr-xr-x"
assert mode_to_text(0o000) == "---------"
for mode in (0o600, 0o644, 0o700, 0o750, 0o777):
    assert mode_to_text(mode) == stat.filemode(stat.S_IFREG | mode)[1:]
```

</details>

{{< quiz id="perm1" q="What is the octal mode for rwxr-x---?" options="750|640|755" answer="1" explain="Owner rwx is 7, group r-x is 5, others --- is 0." >}}

**Further reading**

- [Linux man-pages: chmod](https://man7.org/linux/man-pages/man1/chmod.1.html)
- [Linux man-pages: credentials, process identifiers and user IDs](https://man7.org/linux/man-pages/man7/credentials.7.html)
- [Python Library: stat](https://docs.python.org/3/library/stat.html)
