---
title: "Profiling with pprof"
linkTitle: "Profiling with pprof"
description: "Find CPU and memory hot spots with runtime/pprof and net/http/pprof, read profiles with go tool pprof, and measure first, so optimization targets real costs."
weight: 5
---

{{< part "concept" "Measure, then change" >}}

Guessing where a program is slow is wrong most of the time. A **profiler** samples the running program and tells you where time and memory go. Go ships one: **pprof**.

Profile types:
- **CPU**: samples the stack about 100 times per second while the program runs. Shows which functions use CPU time.
- **Heap**: memory **in use** (and allocated since the start) by the code that allocated it. Finds leaks and heavy allocators.
- **Goroutine**: the stacks of all goroutines right now. Finds leaks and stuck goroutines.
- **Block** and **mutex**: where goroutines wait on channels and locks (off by default, you enable them).
- **Execution trace** (`runtime/trace`, `go tool trace`): a timeline of scheduling, GC and syscalls, for latency problems.

Three ways to collect:
1. **In tests and benchmarks:** `go test -bench . -cpuprofile cpu.out -memprofile mem.out`.
2. **In a program,** with `runtime/pprof` (`StartCPUProfile`, `WriteHeapProfile`) for tools and batch jobs.
3. **In a server,** by importing `net/http/pprof`, which registers handlers under `/debug/pprof/`. Then run `go tool pprof http://host:port/debug/pprof/profile?seconds=30`.

Reading a profile with `go tool pprof`: `top` lists the heaviest functions, **flat** is the time inside the function itself, **cum** includes everything it calls. `list FuncName` shows the source lines, `web` draws a call graph, and `-diff_base` compares two profiles.

{{< part "code" "Profile a program, and expose pprof on a server" >}}

### Profile CPU work

A CPU-bound function runs under StartCPUProfile.

```go {output=auto}
package main

import (
	"bytes"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	httppprof "net/http/pprof"
	"runtime"
	"runtime/pprof"
	"strings"
)

//go:noinline
func slowWork() int {
	total := 0
	for i := 0; i < 300_000_000; i++ {
		total += i % 7
	}
	return total
}

func main() {
	// CPU profile of a CPU-bound function, written to memory here (usually a file).
	var cpu bytes.Buffer
	if err := pprof.StartCPUProfile(&cpu); err != nil {
		panic(err)
	}
	result := slowWork()
	pprof.StopCPUProfile()
	fmt.Println("work result computed:", result > 0)
	fmt.Println("CPU profile is gzip data:", cpu.Len() > 2 && cpu.Bytes()[0] == 0x1f && cpu.Bytes()[1] == 0x8b)

```

### Heap and goroutine profiles

This continues inside the function above. Allocate memory that stays alive, then write the heap and goroutine profiles.

```go {cont=true}
	// Heap profile after allocating something that stays alive.
	keep := make([][]byte, 0, 100)
	for i := 0; i < 100; i++ {
		keep = append(keep, make([]byte, 100_000))
	}
	runtime.GC() // a heap profile shows data as of the last garbage collection
	var heap bytes.Buffer
	if err := pprof.Lookup("heap").WriteTo(&heap, 0); err != nil {
		panic(err)
	}
	fmt.Println("heap profile written:", heap.Len() > 0, "| kept", len(keep), "buffers alive")

	// The named profiles that exist.
	var names []string
	for _, p := range pprof.Profiles() {
		names = append(names, p.Name())
	}
	fmt.Println("available profiles:", strings.Join(names, ", "))

	// Text form of the goroutine profile (debug=1 is human readable).
	var goroutines bytes.Buffer
	pprof.Lookup("goroutine").WriteTo(&goroutines, 1)
	fmt.Println("goroutine profile header:", strings.SplitN(goroutines.String(), "\n", 2)[0])

	serveIndex()
}

```

### Serve pprof on a private mux

The pprof handlers are mounted on their own mux, never on a public listener.

```go {cont=true}
// The HTTP handlers, mounted on a private mux: never on a public listener.
func debugMux() *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("/debug/pprof/", httppprof.Index)
	mux.HandleFunc("/debug/pprof/cmdline", httppprof.Cmdline)
	mux.HandleFunc("/debug/pprof/profile", httppprof.Profile)
	return mux
}

func serveIndex() {
	server := httptest.NewServer(debugMux())
	defer server.Close()
	response, err := http.Get(server.URL + "/debug/pprof/")
	if err != nil {
		panic(err)
	}
	defer response.Body.Close()
	page, _ := io.ReadAll(response.Body)
	fmt.Println("pprof index served:", response.StatusCode, "| lists heap:", strings.Contains(string(page), "heap"))
}
```

```text {filename="Output"}
work result computed: true
CPU profile is gzip data: true
heap profile written: true | kept 100 buffers alive
available profiles: allocs, block, goroutine, heap, mutex, threadcreate
goroutine profile header: goroutine profile: total 1
pprof index served: 200 | lists heap: true
```

Read the results:
- The CPU profile was captured while `slowWork` ran, and it is a gzip-compressed protocol buffer, which `go tool pprof` reads. Normally you write it to a file with `os.Create`.
- The heap profile reports the memory held by `keep`, as of the last garbage collection, which is why the demo calls `runtime.GC()` first.
- `net/http/pprof` served an index of the available profiles from a private mux.

{{< part "ops" "Profiling in production" >}}

- **Never expose pprof on the public listener.** It reveals internals and lets anyone trigger CPU-heavy profiling. Serve it on a **separate address bound to localhost** (or an internal network), behind authentication, and reach it with an SSH tunnel or `kubectl port-forward`. Importing `net/http/pprof` for its side effect registers on `http.DefaultServeMux`, so also check that nothing serves the default mux publicly.
- **Profile under realistic load.** An idle service has an uninteresting profile. Run a load test, then take 30 seconds of CPU.
- **Read heap profiles with the right sample.** `inuse_space` shows what is retained now (leaks), `alloc_space` shows what was allocated overall (GC pressure). Compare two profiles taken minutes apart with `-diff_base`.
- **Goroutine count growing without bound is a leak.** Look at `/debug/pprof/goroutine?debug=2` and find the stacks that pile up, usually a goroutine blocked on a channel or a missing context cancellation.
- **Enable mutex and block profiles only while investigating** (`runtime.SetMutexProfileFraction`, `runtime.SetBlockProfileRate`), because they add overhead.
- **Optimize the top, then re-measure.** Fix the heaviest entry, run the benchmark again, and stop when the profile is flat. Keep a benchmark that proves the improvement.
- **Continuous profiling** services (Pyroscope, Parca, Google Cloud Profiler) collect profiles from production at low overhead and let you compare releases.
- **Benchmarks come first for micro-optimization.** `testing.B` with `-benchmem` (see the benchmarks lesson) shows allocations per operation before you open a profiler.

Typical interactive session (illustrative, the numbers depend on your machine, so no output is shown):

```bash {norun=true}
go test -bench=Parse -cpuprofile cpu.out -memprofile mem.out
go tool pprof -top cpu.out        # heaviest functions
go tool pprof -list 'Parse' cpu.out
go tool pprof -http=:8081 cpu.out # flame graph in the browser
```

{{< part "impact" "What you can do now" >}}

- Choose the right profile for a symptom: CPU, heap, goroutine, block or mutex.
- Capture profiles from tests, from a program and from a server, and read them with `go tool pprof`.
- Expose pprof safely, and verify an optimization with before and after measurements.

{{< callout type="exercise" title="Exercise: Find the hot spot" >}}
The program below counts word frequencies, but it builds the result by repeatedly concatenating strings. Write a test file with a benchmark `BenchmarkJoin` for `slowJoin` and one for `fastJoin` (using `strings.Builder` with `Grow`), and a test that both return the same text for several inputs, including an empty slice. Run the benchmarks with `go test -bench . -benchmem` in a shell block and assert in the test only the **allocation** difference using `testing.AllocsPerRun` (the fast version must allocate less than the slow one for 200 parts).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"strings"
	"testing"
)

func slowJoin(parts []string) string {
	result := ""
	for _, part := range parts {
		result += part + ","
	}
	return result
}

func fastJoin(parts []string) string {
	size := 0
	for _, part := range parts {
		size += len(part) + 1
	}
	var builder strings.Builder
	builder.Grow(size)
	for _, part := range parts {
		builder.WriteString(part)
		builder.WriteByte(',')
	}
	return builder.String()
}

func makeParts(n int) []string {
	parts := make([]string, n)
	for i := range parts {
		parts[i] = strings.Repeat("x", i%10+1)
	}
	return parts
}

func TestSameResult(t *testing.T) {
	for _, parts := range [][]string{nil, {}, {"a"}, {"a", "b", "c"}, makeParts(50)} {
		if slowJoin(parts) != fastJoin(parts) {
			t.Errorf("different results for %d parts", len(parts))
		}
	}
}

func TestFastAllocatesLess(t *testing.T) {
	parts := makeParts(200)
	slow := testing.AllocsPerRun(20, func() { slowJoin(parts) })
	fast := testing.AllocsPerRun(20, func() { fastJoin(parts) })
	if fast >= slow {
		t.Errorf("fast allocs %.0f, slow allocs %.0f: fast must allocate less", fast, slow)
	}
	if fast > 2 {
		t.Errorf("fast allocates %.0f times, want at most 2", fast)
	}
}

func BenchmarkJoin(b *testing.B) {
	parts := makeParts(200)
	b.Run("slow", func(b *testing.B) {
		b.ReportAllocs()
		for i := 0; i < b.N; i++ {
			slowJoin(parts)
		}
	})
	b.Run("fast", func(b *testing.B) {
		b.ReportAllocs()
		for i := 0; i < b.N; i++ {
			fastJoin(parts)
		}
	})
}
```

</details>

{{< quiz id="pprof1" q="Why must net/http/pprof not be reachable from the public internet?" options="It exposes internals and lets anyone start expensive profiling on your server|It only works over HTTPS|It slows down every request permanently" answer="0" explain="The endpoints reveal program internals and can be used to load the service. Bind them to localhost or an internal network behind authentication." >}}

**Further reading**

- [Go Blog: Profiling Go Programs](https://go.dev/blog/pprof)
- [Package runtime/pprof](https://pkg.go.dev/runtime/pprof)
- [Go Diagnostics](https://go.dev/doc/diagnostics)
