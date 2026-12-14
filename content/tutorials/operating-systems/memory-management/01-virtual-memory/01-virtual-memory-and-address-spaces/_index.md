---
title: "Virtual Memory and Address Spaces"
linkTitle: "Virtual Memory and Address Spaces"
description: "Learn why every process sees its own private memory, how the kernel hands out memory only when it is used, and the difference between virtual and resident size."
weight: 1
---

{{< part "concept" "Why virtual memory" >}}

If programs used real memory addresses, one program could read or overwrite another, and each would need to know where free memory is. Modern systems use **virtual memory** instead.

Every process gets its **own address space**: a range of **virtual addresses** that looks like plain, private memory. The CPU's memory management unit (MMU) and the kernel **translate** each virtual address to a **physical** address in RAM. The mapping is different for every process.

This gives three benefits:
- **Isolation:** a process cannot even *name* the memory of another process.
- **Simplicity:** each program can use the same layout, whatever else is running.
- **Efficiency:** the kernel can give memory **only when it is first used** (*demand paging*), and can share identical pages.

A process address space has regions: program **code**, **data**, the **heap**, memory-mapped files and libraries, and the **stack**.

Each process has its own virtual addresses, mapped to physical memory by page tables.

```mermaid
flowchart LR
  A["Process A: virtual page 5"] --> T1["page table A"] --> F1["physical frame 12"]
  B["Process B: virtual page 5"] --> T2["page table B"] --> F2["physical frame 40"]
```

{{< part "code" "Look at the layout, and watch memory arrive lazily" >}}

```python {output=auto}
maps = open("/proc/self/maps", encoding="utf-8").read()
print("regions listed:", len(maps.splitlines()) > 10)
print("has a heap:", "[heap]" in maps, "| has a stack:", "[stack]" in maps)
```

```text {filename="Output"}
regions listed: True
has a heap: True | has a stack: True
```

`/proc/self/maps` lists every region of this process. Now request 64 MB with `mmap` and see what the kernel really does.

```python {output=auto}
import mmap

def sizes_kb() -> tuple[int, int]:
    fields = {}
    for line in open("/proc/self/status", encoding="utf-8"):
        key, _, value = line.partition(":")
        fields[key] = value.strip()
    return int(fields["VmSize"].split()[0]), int(fields["VmRSS"].split()[0])

virtual_before, resident_before = sizes_kb()
block = mmap.mmap(-1, 64 * 1024 * 1024)                    # ask for 64 MB
virtual_after, resident_after = sizes_kb()
print("virtual size grew by", (virtual_after - virtual_before) // 1024, "MB")
print("resident size grew by less than 1 MB:", resident_after - resident_before < 1024)

for offset in range(0, len(block), 4096):                  # touch every page
    block[offset] = 1
_, resident_touched = sizes_kb()
print("after touching: resident grew by at least 60 MB:", resident_touched - resident_before >= 60 * 1024)
block.close()
```

```text {filename="Output"}
virtual size grew by 64 MB
resident size grew by less than 1 MB: True
after touching: resident grew by at least 60 MB: True
```

- **Virtual size (VSZ)** is the address space the process has *reserved*. **Resident size (RSS)** is the part that is in RAM *now*.
- The kernel gave the address range at once, but real memory only when each page was **touched**.

{{< part "ops" "What this means for monitoring and for forks" >}}

- **Virtual size is not memory use.** A process can show gigabytes of VSZ and use little RAM. Watch **RSS**, or better the **proportional** or **cgroup** memory figures.
- **`fork` is cheap** because of **copy-on-write**: parent and child share pages until one writes to them. After a write, the kernel makes a private copy of that page.

```python {output=auto}
import os

data = bytearray(b"original")
address = id(data)
pid = os.fork()
if pid == 0:
    data[:] = b"CHANGED!"                        # the child writes: its page is copied
    print("child sees:", bytes(data), "| same virtual address:", id(data) == address, flush=True)
    os._exit(0)
os.waitpid(pid, 0)
print("parent still sees:", bytes(data))
```

```text {filename="Output"}
child sees: b'CHANGED!' | same virtual address: True
parent still sees: b'original'
```

The child and the parent used the **same virtual address** for `data`, yet they saw **different content**. Each address space has its own mapping.

| Symptom | Likely cause | First action |
|---|---|---|
| `ps` shows huge VSZ | Reserved address space (threads, mapped files, allocators) | Look at RSS, not VSZ |
| RSS keeps growing | Pages are being touched and kept | Use `tracemalloc` or a heap profiler |
| Many forked workers use less memory than expected | Copy-on-write sharing | Measure the **total** with proportional set size (PSS) |

{{< part "impact" "What you can do now" >}}

- Explain what virtual memory gives you: isolation, simplicity and lazy allocation.
- Read the memory map of a process and tell VSZ from RSS.
- Explain copy-on-write, and why `fork` is cheap.

{{< callout type="exercise" title="Exercise: Show lazy allocation with numbers" >}}
Write `lazy_allocation(mb)`. It reserves `mb` megabytes with `mmap`, and returns three values: how many MB the **virtual** size grew, whether the **resident** size grew by less than 1 MB before touching, and how many MB the resident size grew **after touching every page**. Use `/proc/self/status`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import mmap

def sizes_kb() -> tuple[int, int]:
    fields = {}
    for line in open("/proc/self/status", encoding="utf-8"):
        key, _, value = line.partition(":")
        fields[key] = value.strip()
    return int(fields["VmSize"].split()[0]), int(fields["VmRSS"].split()[0])

def lazy_allocation(mb: int) -> tuple[int, bool, int]:
    vm0, rss0 = sizes_kb()
    block = mmap.mmap(-1, mb * 1024 * 1024)
    vm1, rss1 = sizes_kb()
    small_before_touch = rss1 - rss0 < 1024
    for offset in range(0, len(block), 4096):
        block[offset] = 1
    _, rss2 = sizes_kb()
    block.close()
    return (vm1 - vm0) // 1024, small_before_touch, (rss2 - rss0) // 1024

virtual_mb, lazy, resident_mb = lazy_allocation(32)
assert virtual_mb == 32
assert lazy is True
assert 30 <= resident_mb <= 34
```

</details>

{{< quiz id="vm1" q="What does resident set size (RSS) measure?" options="The part of the memory that is in RAM now|All reserved address space|The size of the program file" answer="1" explain="RSS is the memory a process currently holds in RAM. Virtual size is only reserved address space." >}}

**Further reading**

- [Linux man-pages: proc_pid_maps and proc_pid_status](https://man7.org/linux/man-pages/man5/proc_pid_maps.5.html)
- [Linux man-pages: mmap](https://man7.org/linux/man-pages/man2/mmap.2.html)
- [Linux kernel documentation: Memory Management](https://docs.kernel.org/admin-guide/mm/index.html)
