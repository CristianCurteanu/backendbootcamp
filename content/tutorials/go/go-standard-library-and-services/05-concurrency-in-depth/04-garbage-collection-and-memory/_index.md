---
title: "Garbage Collection and Memory"
linkTitle: "Garbage Collection and Memory"
description: "See how Go allocates on the stack and heap, how escape analysis decides, how the concurrent garbage collector works, and how GOGC and GOMEMLIMIT tune memory."
weight: 4
---

{{< part "concept" "Where values live, and who cleans up" >}}

Go manages memory for you, but the costs are still yours to understand.

**Stack versus heap.** Each goroutine has a stack, which is cheap: allocation is a pointer move, and the memory is released when the function returns. The **heap** is shared and cleaned up by the **garbage collector (GC)**. The compiler decides with **escape analysis** which one a value gets. A value **escapes to the heap** when it may outlive its function: returned by pointer, stored in an interface or a global, captured by a closure that escapes, or too big for the stack. See the decisions with `go build -gcflags=-m`.

**The garbage collector** is a **concurrent, tri-color mark and sweep** collector. It marks everything reachable from roots (goroutine stacks, globals) while your program keeps running, with only very short stop-the-world pauses, then sweeps unreachable memory. It does **not move or compact** objects. Cost scales with the **live heap** (what must be marked), not with the garbage.

**Tuning has two knobs:**
- **`GOGC`** (default `100`): the GC starts a new cycle when the heap has grown by this percentage over the live heap left by the previous cycle. `100` means about twice the live data. A higher value means fewer collections and more memory. `off` disables the GC.
- **`GOMEMLIMIT`** (Go 1.19 and later): a **soft limit** on the total memory the Go runtime uses. As usage approaches it, the GC runs more often. Together they let you say: "collect lazily, but never beyond N bytes." In a container, set it to about **90% of the memory limit**.

Less garbage is the best optimization: **allocate less**. Preallocate slices (`make([]T, 0, n)`), reuse buffers (`sync.Pool`), avoid needless conversions between `string` and `[]byte`, and avoid pointer-heavy data when a slice of structs would do.

The collector marks everything reachable from the roots while the program runs, then sweeps what was not marked.

```mermaid
flowchart LR
  A["Heap reaches GOGC growth"] --> B["Mark: follow pointers from stacks and globals"] --> C["Sweep: free unmarked memory"] --> D["Program continues, next cycle later"]
```

{{< part "code" "Measuring allocations and GC cycles" >}}

### Stack, heap and appending

Functions that do and do not escape, and two ways to build a slice.

```go {output=auto}
package main

import (
	"fmt"
	"runtime"
	"runtime/debug"
	"testing"
)

type Point struct{ X, Y int }

//go:noinline
func onStack() int {
	p := Point{1, 2} // does not outlive the function
	return p.X + p.Y
}

//go:noinline
func onHeap() *Point {
	return &Point{1, 2} // returned by pointer: escapes to the heap
}

func appendWithoutHint(n int) []int {
	var s []int
	for i := 0; i < n; i++ {
		s = append(s, i)
	}
	return s
}

func appendWithHint(n int) []int {
	s := make([]int, 0, n)
	for i := 0; i < n; i++ {
		s = append(s, i)
	}
	return s
}

var sink *Point
var sinkSlice []int

```

### Measure allocations and GC cycles

testing.AllocsPerRun counts allocations, and MemStats counts collections.

```go {cont=true}
func main() {
	// Allocations per call, measured by the testing package.
	fmt.Println("stack value, allocations per call:", testing.AllocsPerRun(1000, func() { onStack() }))
	fmt.Println("escaping pointer, allocations per call:", testing.AllocsPerRun(1000, func() { sink = onHeap() }))

	without := testing.AllocsPerRun(100, func() { sinkSlice = appendWithoutHint(1000) })
	with := testing.AllocsPerRun(100, func() { sinkSlice = appendWithHint(1000) })
	fmt.Println("append without capacity hint allocates more than once:", without > 1)
	fmt.Println("append with capacity hint allocates once:", with == 1)

	// GC cycles, counted through MemStats.
	debug.SetGCPercent(100)
	var before, after runtime.MemStats
	runtime.ReadMemStats(&before)
	var keep [][]byte
	for i := 0; i < 2000; i++ {
		buffer := make([]byte, 100_000) // 200 MB of short-lived garbage in total
		buffer[0] = byte(i)
		if i%100 == 0 {
			keep = append(keep, buffer) // a little stays alive
		}
	}
	runtime.ReadMemStats(&after)
	fmt.Println("the GC ran while allocating garbage:", after.NumGC > before.NumGC)
	fmt.Println("live heap stays far below total allocated:", after.HeapAlloc < after.TotalAlloc-before.TotalAlloc)
	fmt.Println("kept buffers:", len(keep))

```

### Tune the collector

This continues inside the function above. SetGCPercent and SetMemoryLimit change when the collector runs, and runtime.GC forces a collection.

```go {cont=true}
	// GOGC and the memory limit change when the collector runs.
	oldPercent := debug.SetGCPercent(400)
	fmt.Println("previous GC percent:", oldPercent)
	oldLimit := debug.SetMemoryLimit(512 << 20)
	fmt.Println("memory limit was unlimited before:", oldLimit > 1<<60)
	debug.SetMemoryLimit(oldLimit)
	debug.SetGCPercent(oldPercent)

	// Forcing a collection frees what is unreachable.
	keep = nil
	runtime.GC()
	var final runtime.MemStats
	runtime.ReadMemStats(&final)
	fmt.Println("live heap shrank after dropping the references:", final.HeapAlloc < after.HeapAlloc)
}
```

```text {filename="Output"}
stack value, allocations per call: 0
escaping pointer, allocations per call: 1
append without capacity hint allocates more than once: true
append with capacity hint allocates once: true
the GC ran while allocating garbage: true
live heap stays far below total allocated: true
kept buffers: 20
previous GC percent: 100
memory limit was unlimited before: true
live heap shrank after dropping the references: true
```

Read the results:
- A plain value that does not leave the function takes no heap allocation, and a returned pointer takes one. The compiler made that decision, and `-gcflags=-m` prints it.
- Appending to a slice with no capacity allocates several times as it grows, and `make([]int, 0, n)` allocates once. This is the cheapest optimization in most Go code.
- Allocating 200 MB of short-lived buffers caused GC cycles, yet the live heap stayed small. The cost of a collection follows the live data.
- `SetGCPercent` and `SetMemoryLimit` return the previous setting, so they can be restored, and the default limit is effectively unlimited.
- After the references were dropped and a collection ran, the heap shrank.

{{< part "ops" "Memory in production" >}}

- **Set `GOMEMLIMIT` in containers** to about 90% of the container's memory limit, so the GC works harder before the kernel's OOM killer acts. Keep `GOGC` at the default unless a profile says otherwise, or raise it when memory is plentiful and the CPU spent on GC is high.
- **Watch the right numbers:** heap in use, GC cycles per second, GC pause time, and the share of CPU spent in GC (`GODEBUG=gctrace=1` prints one line per cycle). Total process memory (RSS) is higher than the heap, because of stacks, runtime structures and memory the runtime has not returned yet.
- **Find leaks with the heap profile.** In Go, a "leak" is usually memory that is still **reachable**: a growing map, a cache without eviction, goroutines that never end, a slice that holds a huge backing array through a small sub-slice, or timers that are not stopped. Compare `inuse_space` between two profiles.
- **Cut allocations in hot paths:** preallocate, reuse with `sync.Pool`, use `strings.Builder`, avoid `fmt.Sprintf` in loops, pass pointers to large structs only if a profile says copying hurts, and avoid interface conversions that force an escape. Confirm with `-benchmem`.
- **Reduce pointers in large heaps.** The GC must scan pointers. A big `map[string]*Item` is much more expensive to mark than a slice of values, and a large cache of pointer-free data is cheap to scan.
- **Do not call `runtime.GC()` in production code.** It is for tests and measurements. Do not disable the GC (`GOGC=off`) without a memory limit.
- **Memory returns to the OS lazily.** A dropped heap may not show in RSS immediately. This is normal, and `debug.FreeOSMemory()` is rarely needed.
- **Check escape decisions** with `go build -gcflags='-m'` when a benchmark shows unexpected allocations, but do not contort the code to avoid every escape. Clarity first, then measure.

{{< part "impact" "What you can do now" >}}

- Explain stack versus heap allocation and escape analysis, and measure allocations with `testing.AllocsPerRun` and `-benchmem`.
- Describe the concurrent mark and sweep collector, what its cost depends on, and what `GOGC` and `GOMEMLIMIT` do.
- Reduce allocations, find retained memory, and set sensible memory limits for containers.

{{< callout type="exercise" title="Exercise: Prove a buffer reuse saves allocations" >}}
Write `renderSlow(items []string) string` that builds output with `+=` and `fmt.Sprintf`, and `renderFast(items []string, buf *bytes.Buffer) string` that writes into a reusable `bytes.Buffer` (reset at the start). Both produce lines like `1. alpha` separated by newlines. Test that they return identical output for several inputs (empty slice, one item, 50 items), and that with a reused buffer `renderFast` performs far fewer allocations per call than `renderSlow` for 50 items, measured with `testing.AllocsPerRun` (assert that fast allocates less than a fifth of slow, and fast stays under 5).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"bytes"
	"fmt"
	"strconv"
	"testing"
)

func renderSlow(items []string) string {
	out := ""
	for i, item := range items {
		out += fmt.Sprintf("%d. %s\n", i+1, item)
	}
	return out
}

func renderFast(items []string, buf *bytes.Buffer) string {
	buf.Reset()
	for i, item := range items {
		buf.WriteString(strconv.Itoa(i + 1))
		buf.WriteString(". ")
		buf.WriteString(item)
		buf.WriteByte('\n')
	}
	return buf.String()
}

func items(n int) []string {
	list := make([]string, n)
	for i := range list {
		list[i] = "alpha"
	}
	return list
}

func TestSameOutput(t *testing.T) {
	var buf bytes.Buffer
	for _, in := range [][]string{nil, {"only"}, items(50)} {
		if renderSlow(in) != renderFast(in, &buf) {
			t.Errorf("different output for %d items", len(in))
		}
	}
}

func TestFastAllocatesLess(t *testing.T) {
	list := items(50)
	var buf bytes.Buffer
	renderFast(list, &buf) // grow the buffer once
	slow := testing.AllocsPerRun(50, func() { renderSlow(list) })
	fast := testing.AllocsPerRun(50, func() { renderFast(list, &buf) })
	if fast*5 >= slow {
		t.Errorf("fast %.0f allocs, slow %.0f: want fast below a fifth of slow", fast, slow)
	}
	if fast >= 5 {
		t.Errorf("fast allocates %.0f times, want fewer than 5", fast)
	}
}
```

</details>

{{< quiz id="gc1" q="What does the cost of one garbage collection cycle mostly depend on?" options="The size of the live heap that must be marked|The amount of garbage to free|The number of goroutines only" answer="0" explain="Go uses a mark and sweep collector. Marking walks the reachable objects, so more live data and more pointers mean more work. Garbage itself is not scanned." >}}

**Further reading**

- [A Guide to the Go Garbage Collector](https://go.dev/doc/gc-guide)
- [Package runtime: MemStats](https://pkg.go.dev/runtime#MemStats)
- [Go Blog: Getting to Go, the journey of Go's garbage collector](https://go.dev/blog/ismmkeynote)
