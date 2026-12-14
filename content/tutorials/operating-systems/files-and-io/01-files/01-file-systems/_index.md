---
title: "File Systems"
linkTitle: "File Systems"
description: "Learn how a file system stores names, metadata and data, what inodes and links are, and what happens when you delete a file that is still open."
weight: 1
---

{{< part "concept" "Why a file system" >}}

A disk is just a long row of blocks. A **file system** turns it into **files and folders with names**, and keeps track of which blocks belong to which file. Common Linux file systems are **ext4**, **XFS** and **btrfs**. **tmpfs** keeps files in RAM.

The key parts:
- An **inode** stores everything about a file **except its name**: size, owner, mode, times, and where its data blocks are.
- A **directory** is a special file: a list of **names** and the **inode numbers** they point to.
- A **hard link** is another name for the **same inode**. A file is deleted only when its **link count** is zero and no process has it open.
- A **symbolic link (symlink)** is a small file that contains a **path** to another file.

Many separate file systems are joined into one tree through **mount points**.

A path is resolved from the root through directories to an inode that points to the data.

```mermaid
flowchart LR
  P["/home/ann/notes.txt"] --> R["/"] --> H["home"] --> A["ann"] --> F["directory entry: notes.txt"] --> I["inode: size, owner, mode, block list"] --> D["data blocks"]
```

{{< part "code" "Inodes and links" >}}

```python {output=auto}
import os
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    original = Path(folder, "report.txt")
    original.write_text("quarterly numbers", encoding="utf-8")

    hard = Path(folder, "hard-link.txt")
    os.link(original, hard)                                   # a second name, same inode
    soft = Path(folder, "soft-link.txt")
    os.symlink(original, soft)                                # a file that holds a path

    print("same inode:", original.stat().st_ino == hard.stat().st_ino)
    print("link count:", original.stat().st_nlink)
    print("symlink points to a path:", os.readlink(soft) == str(original))
    print("symlink has its own inode:", soft.lstat().st_ino != original.stat().st_ino)

    original.unlink()                                          # remove one name
    print("data still reachable by the hard link:", hard.read_text(encoding="utf-8"))
    print("the symlink is now broken:", soft.is_symlink() and not soft.exists())
    print("link count is now:", hard.stat().st_nlink)

usage = os.statvfs("/")
print("file system has blocks:", usage.f_blocks > 0, "| and inodes:", usage.f_files > 0)
```

```text {filename="Output"}
same inode: True
link count: 2
symlink points to a path: True
symlink has its own inode: True
data still reachable by the hard link: quarterly numbers
the symlink is now broken: True
link count is now: 1
file system has blocks: True | and inodes: True
```

- `stat().st_ino` is the inode number. `st_nlink` is the link count.
- `os.lstat` (or `Path.lstat`) looks at the **link itself**. `os.stat` follows it.

{{< part "ops" "When disks 'fill up' in strange ways" >}}

- **No space left, but `df` shows free space:** the file system ran out of **inodes** (many tiny files). Check with `df -i`.
- **Disk is full after deleting a big log:** a process still has the file **open**. The space is freed only when it closes. Find it with `lsof +L1`, or restart the process.
- **Rename is atomic only inside one file system.** Moving across mount points copies data, and `os.rename` fails with `EXDEV`. Keep temporary files on the **same** file system as the target.
- **Never follow symlinks from untrusted input** without checks, because a link can point anywhere.

```python {output=auto}
import os
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    log = Path(folder, "big.log")
    log.write_text("x" * 1000, encoding="utf-8")
    handle = open(log, encoding="utf-8")        # a process keeps it open
    log.unlink()                                 # the name is gone
    print("still readable through the open file:", len(handle.read()))
    print("name exists:", log.exists())
    handle.close()                               # only now the space is freed
```

```text {filename="Output"}
still readable through the open file: 1000
name exists: False
```

| Symptom | Likely cause | First action |
|---|---|---|
| `No space left on device`, `df` shows space | Out of inodes | `df -i`, then find folders with huge numbers of files |
| Deleted a large file, space not freed | The file is still open | `lsof +L1`, restart the holder |
| `OSError: Invalid cross-device link` | Rename between file systems | Copy, then remove |

{{< part "impact" "What you can do now" >}}

- Explain inodes, directories, hard links and symlinks.
- Show that deleting a name does not delete the data while it is linked or open.
- Diagnose "disk full" problems: space, inodes and open deleted files.

{{< callout type="exercise" title="Exercise: Detect hard links" >}}
Write `same_file(a, b)` that returns `True` when two paths refer to the **same file on disk** (same device and inode), and `link_count(path)`. Show that a hard link is the same file, a copy is not, and a symlink is the same file only when followed.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
import shutil
import tempfile
from pathlib import Path

def same_file(a: str, b: str) -> bool:
    first, second = os.stat(a), os.stat(b)
    return (first.st_dev, first.st_ino) == (second.st_dev, second.st_ino)

def link_count(path: str) -> int:
    return os.stat(path).st_nlink

with tempfile.TemporaryDirectory() as folder:
    a = Path(folder, "a.txt")
    a.write_text("data", encoding="utf-8")
    hard = Path(folder, "hard.txt")
    copy = Path(folder, "copy.txt")
    soft = Path(folder, "soft.txt")
    os.link(a, hard)
    shutil.copy(a, copy)
    os.symlink(a, soft)

    assert same_file(str(a), str(hard)) is True
    assert same_file(str(a), str(copy)) is False
    assert same_file(str(a), str(soft)) is True          # os.stat follows the symlink
    assert os.lstat(soft).st_ino != os.lstat(a).st_ino   # the link itself is another inode
    assert link_count(str(a)) == 2 and link_count(str(copy)) == 1
```

</details>

{{< quiz id="fs1" q="What does an inode store?" options="Everything about a file except its name|The file name and path|Only the file content" answer="1" explain="The name is in the directory. The inode holds the metadata and the location of the data." >}}

**Further reading**

- [Linux man-pages: inode](https://man7.org/linux/man-pages/man7/inode.7.html)
- [Linux man-pages: link and symlink](https://man7.org/linux/man-pages/man2/link.2.html)
- [Linux kernel documentation: Filesystems](https://docs.kernel.org/filesystems/index.html)
