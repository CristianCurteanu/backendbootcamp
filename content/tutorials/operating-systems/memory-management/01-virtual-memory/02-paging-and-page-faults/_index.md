---
title: "Paging and Page Faults"
linkTitle: "Paging and Page Faults"
description: "Learn how memory is divided into pages, what happens when a program touches a page that is not mapped, and how to count and read page faults."
weight: 2
---

{{< part "concept" "Why memory is divided into pages" >}}

Translating every single byte address would need a huge table. So the kernel divides memory into fixed-size blocks called **pages**, usually **4096 bytes**. The **page table** maps **virtual pages** to **physical page frames**. The CPU keeps recent translations in a fast cache called the **TLB**.

When a program touches a virtual page that is **not mapped to RAM yet**, the CPU raises a **page fault** and the kernel handles it:
- A **minor fault:** the page can be provided without reading the disk (a new zero-filled page, or a page that is already in memory). It costs microseconds.
- A **major fault:** the data must be read from disk (a file page not in the cache, or a page that was moved to swap). It costs milliseconds.

Page faults are **normal**. They are how demand paging works. Only a **high number of major faults** is a warning.

A page fault lets the kernel load or fix a page, then retry the access.

```mermaid
sequenceDiagram
  participant P as Program
  participant M as MMU
  participant K as Kernel
  P->>M: read virtual address
  M-->>K: page fault: page not present
  K->>K: load page from disk, update page table
  K-->>P: retry the instruction
```

{{< part "code" "Count page faults" >}}

```python {output=auto}
import mmap
import os
import resource

print("page size:", os.sysconf("SC_PAGE_SIZE"))

def faults() -> tuple[int, int]:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_minflt, usage.ru_majflt

pages = 100
region = mmap.mmap(-1, pages * 4096)

minor_before, major_before = faults()
for page in range(pages):
    region[page * 4096] = 1                        # first touch of each page
minor_after, major_after = faults()
print("minor faults for", pages, "new pages:", minor_after - minor_before)
print("major faults:", major_after - major_before)

for page in range(pages):
    region[page * 4096] = 2                        # the pages are mapped now
minor_again, _ = faults()
print("faults when touching them again:", minor_again - minor_after)
region.close()
```

```text {filename="Output"}
page size: 4096
minor faults for 100 new pages: 100
major faults: 0
faults when touching them again: 0
```

- The kernel used **one minor fault per new page**: 100 pages, 100 faults.
- The second pass caused **no** new faults: the pages were already mapped.

{{< part "ops" "Reading page-fault numbers in production" >}}

- **Many minor faults** during start-up are normal: the program loads code and data page by page.
- **Many major faults** while running mean the system reads pages from disk: the memory is too small (swapping) or files are not cached. This makes the service slow.
- **Huge pages** (2 MB) reduce the number of faults and TLB misses for large memory areas. Databases often use them. They need careful setup.

You can see the counters per process on a running system (commands are shown, not run):

```bash {norun=true}
ps -o pid,min_flt,maj_flt,rss,comm -p "$PID"
/usr/bin/time -v ./program 2>&1 | grep -i "page faults"
vmstat 1                  # the "si" and "so" columns show swap in and out
```

| Symptom | Likely cause | First action |
|---|---|---|
| Latency spikes under load | Major faults (swap or cold cache) | Check `vmstat` swap columns and free memory |
| High minor faults after each request | Allocating and freeing big buffers each time | Reuse buffers |
| A service is slow right after start | Cold page cache and demand paging | Warm up before taking traffic |

{{< part "impact" "What you can do now" >}}

- Explain pages, page tables, and minor versus major page faults.
- Measure page faults of your own code with `resource.getrusage`.
- Recognize when many major faults mean memory trouble.

{{< callout type="exercise" title="Exercise: Predict and measure page faults" >}}
Write `pages_needed(nbytes)` (round up to whole 4096-byte pages) and `measure_faults(nbytes)`. The second function maps `nbytes` with `mmap`, touches **one byte in every page**, and returns the number of minor faults it caused. Show that the measured number is close to `pages_needed`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import mmap
import resource

PAGE = 4096

def pages_needed(nbytes: int) -> int:
    return (nbytes + PAGE - 1) // PAGE

def minor_faults() -> int:
    return resource.getrusage(resource.RUSAGE_SELF).ru_minflt

def measure_faults(nbytes: int) -> int:
    region = mmap.mmap(-1, nbytes)
    before = minor_faults()
    for offset in range(0, nbytes, PAGE):
        region[offset] = 1
    used = minor_faults() - before
    region.close()
    return used

assert pages_needed(1) == 1 and pages_needed(4096) == 1 and pages_needed(4097) == 2
for size in (50 * PAGE, 200 * PAGE + 17):
    expected = pages_needed(size)
    measured = measure_faults(size)
    assert expected <= measured <= expected + 20, (expected, measured)
```

</details>

{{< quiz id="pf1" q="Which page fault is slow, because it reads from disk?" options="A major fault|A minor fault|A soft fault" answer="1" explain="A major fault needs data from disk (a file or swap). A minor fault is handled in memory." >}}

**Further reading**

- [Linux man-pages: getrusage](https://man7.org/linux/man-pages/man2/getrusage.2.html)
- [Linux kernel documentation: Concepts overview, memory management](https://docs.kernel.org/admin-guide/mm/concepts.html)
- [Python Library: resource](https://docs.python.org/3/library/resource.html)
