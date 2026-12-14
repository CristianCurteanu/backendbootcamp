---
title: "Heap Allocation"
linkTitle: "Heap Allocation"
description: "Learn how malloc and free hand out heap memory, how allocators get memory from the kernel, why fragmentation happens, and how Python builds on this."
weight: 1
---

{{< part "concept" "Why an allocator sits between you and the kernel" >}}

Programs need blocks of memory of many sizes, created and freed at unpredictable times. Asking the kernel for every small block would be slow, because pages are 4096 bytes and a system call is expensive.

So programs use an **allocator** (in C: `malloc` and `free`). The allocator asks the kernel for **large areas** (with `brk` or `mmap`) and **cuts them into blocks** for you. When you `free` a block, the allocator keeps it for later reuse.

Problems an allocator must solve:
- **Speed:** finding a free block quickly.
- **Fragmentation:** after many allocations and frees, free memory is split into many small holes. A big request may fail even though the **total** free memory is large enough.
- **Overhead:** each block needs some bookkeeping.

In **C** you call `free`. Forgetting it is a **leak**. Freeing twice or using a block after freeing it are severe bugs. In **Python**, reference counting and the garbage collector call the allocator for you. Python also has its own allocator for small objects.

An allocator hands out blocks from the heap and takes them back when they are freed.

```mermaid
flowchart LR
  A["malloc 32 bytes"] --> H["Allocator free list"] --> B["block returned"]
  C["free"] --> H
```

{{< part "code" "malloc and free, and what Python does" >}}

You can call the real C allocator from Python with `ctypes`.

```python {output=auto}
import ctypes

libc = ctypes.CDLL(None)
libc.malloc.restype = ctypes.c_void_p
libc.malloc.argtypes = [ctypes.c_size_t]
libc.calloc.restype = ctypes.c_void_p
libc.calloc.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
libc.free.argtypes = [ctypes.c_void_p]

first = libc.malloc(1024)
second = libc.malloc(1024)
print("two blocks have different addresses:", first != second)

ctypes.memset(first, 0x41, 1024)                         # fill with the letter A
print(ctypes.string_at(first, 4))

zeroed = libc.calloc(4, 256)                             # calloc gives zeroed memory
print(ctypes.string_at(zeroed, 4))

for block in (first, second, zeroed):
    libc.free(block)                                     # give them back, once each
```

```text {filename="Output"}
two blocks have different addresses: True
b'AAAA'
b'\x00\x00\x00\x00'
```

Python builds objects through its own layers. Count the blocks it holds:

```python {output=auto}
import sys

before = sys.getallocatedblocks()
objects = [object() for _ in range(10_000)]
print("Python allocated more than 10,000 blocks:", sys.getallocatedblocks() - before >= 10_000)
del objects
print("and released them:", sys.getallocatedblocks() - before < 100)
```

```text {filename="Output"}
Python allocated more than 10,000 blocks: True
and released them: True
```

Large requests go straight to the kernel. `strace` can show the `mmap` call:

```bash {output=auto}
strace -e trace=mmap -o trace.txt python3 -c "block = bytearray(50 * 1024 * 1024)"
echo "a 50 MB mmap appears in the trace: $(grep -c 'mmap(NULL, 524' trace.txt | awk '{print ($1 >= 1)}')"
```

```text {filename="Output"}
a 50 MB mmap appears in the trace: 1
```

{{< part "ops" "Heap problems and how to find them" >}}

- **Leak:** memory that is allocated and never freed. In Python, usually a reference that stays alive (see *Memory Leaks* in the previous tutorial). In C: use **Valgrind** or the **AddressSanitizer**.
- **Fragmentation:** the process holds much more memory (RSS) than the live data needs. Restarting workers regularly, or using a different allocator (for example jemalloc), helps.
- **Memory not returned to the system:** after you free memory, the allocator often **keeps** it for reuse. `RSS` stays high. This is normal if it does not keep growing.
- **Use after free, double free:** possible in C and with `ctypes`. Never call `free` twice for one block.

| Symptom | Likely cause | First action |
|---|---|---|
| RSS grows slowly and never shrinks | A leak, or fragmentation | Compare heap snapshots over time |
| `MemoryError` with free memory left | A large block does not fit, or a limit is set | Check limits (`ulimit -v`, container limit) |
| Crash with `free(): double free detected` | Freed a block twice (C, `ctypes`) | Use a memory checker such as Valgrind |

{{< part "impact" "What you can do now" >}}

- Explain what an allocator does, and why it requests large areas from the kernel.
- Use `malloc`, `calloc` and `free` correctly through `ctypes`, and name the bugs that can happen.
- Tell fragmentation and leaks apart, and know that Python frees memory for you.

{{< callout type="exercise" title="Exercise: Build an arena allocator" >}}
An **arena** (or bump) allocator hands out blocks from one fixed area by moving a pointer, and frees **everything at once**. Write `Arena(size)` with `alloc(nbytes)` (returns the offset, aligned to 8 bytes) and `reset()`. When the arena is full, `alloc` must raise `MemoryError`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class Arena:
    def __init__(self, size: int) -> None:
        self.size = size
        self.next_free = 0

    def alloc(self, nbytes: int) -> int:
        start = (self.next_free + 7) & ~7              # round up to a multiple of 8
        if start + nbytes > self.size:
            raise MemoryError("arena is full")
        self.next_free = start + nbytes
        return start

    def reset(self) -> None:
        self.next_free = 0

arena = Arena(64)
assert arena.alloc(10) == 0
assert arena.alloc(10) == 16            # the next free byte is 10, rounded up to 16
assert arena.alloc(1) == 32             # 26 rounded up to 32
try:
    arena.alloc(31)                     # starts at 40, needs 71 bytes: more than 64
except MemoryError:
    pass
else:
    raise AssertionError("expected MemoryError")
arena.reset()
assert arena.alloc(64) == 0             # everything is free again
```

</details>

{{< quiz id="heap1" q="What is fragmentation?" options="Free memory split into many small unusable holes|A program that is too big|A kind of memory leak" answer="1" explain="After many allocations and frees, the free space can be too scattered for a large request." >}}

**Further reading**

- [Linux man-pages: malloc](https://man7.org/linux/man-pages/man3/malloc.3.html)
- [Python Documentation: Memory Management](https://docs.python.org/3/c-api/memory.html)
- [Python Library: ctypes](https://docs.python.org/3/library/ctypes.html)
