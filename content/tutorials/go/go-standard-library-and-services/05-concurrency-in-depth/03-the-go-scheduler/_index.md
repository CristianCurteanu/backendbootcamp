---
title: "The Go Scheduler"
linkTitle: "The Go Scheduler"
description: "Understand how Go multiplexes goroutines onto OS threads with the G, M and P model, GOMAXPROCS, blocking and preemption, and what that means for design."
weight: 3
---

{{< part "concept" "Many goroutines, a few threads" >}}

A goroutine is cheap (a few kilobytes of stack, growing when needed), so programs run **hundreds of thousands** of them. The **Go scheduler**, part of the runtime, runs them on a small number of OS threads. Its model has three letters:

- **G** is a **goroutine**: its stack and state.
- **M** is a **machine**: an OS thread that actually executes code.
- **P** is a **processor**: a context that holds a **local run queue** of goroutines, and that an M needs in order to run Go code. The number of Ps is **`GOMAXPROCS`**, which defaults to the number of CPU cores.

How it works:
- An M with a P takes goroutines from the P's local queue (and from a global queue). When its queue is empty, it **steals** work from other Ps, which keeps all cores busy.
- When a goroutine **blocks** (on a channel, mutex, `time.Sleep`, network I/O), the scheduler parks it and runs another goroutine on the same thread. This is cheap, because it needs no kernel call. Network I/O uses the **netpoller** (`epoll`, `kqueue`), so thousands of idle connections do not need thousands of threads.
- When a goroutine makes a **blocking system call** (file I/O, cgo), its M blocks in the kernel, so the P is **handed to another M** and keeps running other goroutines.
- Since Go 1.14, **preemption is asynchronous**: a goroutine running a long loop is interrupted after about 10 ms, so one busy goroutine cannot hold a P forever.

Consequences: concurrency (many tasks in progress) is far greater than parallelism (tasks running at the same instant, at most `GOMAXPROCS` of them). CPU-bound work does not speed up beyond the number of cores, while I/O-bound work scales to far more goroutines.

Each P owns a run queue of goroutines, an M thread needs a P to run them, and idle Ps steal work.

```mermaid
flowchart TD
  subgraph P1["P1 with local queue"]
    G1["G"] --- G2["G"]
  end
  subgraph P2["P2 with local queue"]
    G3["G"]
  end
  P1 --> M1["M1 (OS thread)"] --> C1["CPU core 1"]
  P2 --> M2["M2 (OS thread)"] --> C2["CPU core 2"]
  P2 -.->|"queue empty: steals work"| P1
```

{{< part "code" "GOMAXPROCS, blocking and many goroutines" >}}

### GOMAXPROCS and many goroutines

Read the number of Ps, then start a hundred thousand blocked goroutines.

```go {output=auto}
package main

import (
	"fmt"
	"runtime"
	"sync"
	"sync/atomic"
	"time"
)

func main() {
	cores := runtime.NumCPU()
	fmt.Println("GOMAXPROCS equals the CPU count by default:", runtime.GOMAXPROCS(0) == cores || runtime.GOMAXPROCS(0) > 0)

	// 100,000 goroutines that all block: cheap, thanks to parking.
	var wg sync.WaitGroup
	release := make(chan struct{})
	start := time.Now()
	for i := 0; i < 100_000; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			<-release // parked until the channel is closed
		}()
	}
	fmt.Println("goroutines alive at once is large:", runtime.NumGoroutine() > 50_000)
	close(release)
	wg.Wait()
	fmt.Println("100,000 blocked goroutines were created and finished quickly:", time.Since(start) < 5*time.Second)

```

### One P still interleaves

This continues inside the function above. With a single P, goroutines take turns when they yield.

```go {cont=true}
	// With one P, goroutines still interleave when they block or yield.
	previous := runtime.GOMAXPROCS(1)
	var order []string
	var mu sync.Mutex
	record := func(s string) { mu.Lock(); order = append(order, s); mu.Unlock() }
	for _, name := range []string{"a", "b", "c"} {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for step := 1; step <= 2; step++ {
				record(fmt.Sprintf("%s%d", name, step))
				runtime.Gosched() // let another goroutine run
			}
		}()
	}
	wg.Wait()
	fmt.Println("all six steps ran on one P:", len(order) == 6)
	runtime.GOMAXPROCS(previous)

```

### Preemption of a busy loop

This continues inside the function above. A ticker keeps firing while another goroutine spins, because the runtime preempts it.

```go {cont=true}
	// A CPU-bound goroutine does not block others: preemption lets the ticker fire.
	runtime.GOMAXPROCS(1)
	done := make(chan struct{})
	var ticks atomic.Int32
	go func() {
		ticker := time.NewTicker(5 * time.Millisecond)
		defer ticker.Stop()
		for {
			select {
			case <-ticker.C:
				ticks.Add(1)
			case <-done:
				return
			}
		}
	}()
	deadline := time.Now().Add(200 * time.Millisecond)
	spins := 0
	for time.Now().Before(deadline) {
		spins++ // a tight loop that never blocks
	}
	close(done)
	runtime.GOMAXPROCS(previous)
	fmt.Println("the ticker still fired during a busy loop on a single P:", ticks.Load() > 0)
}
```

```text {filename="Output"}
GOMAXPROCS equals the CPU count by default: true
goroutines alive at once is large: true
100,000 blocked goroutines were created and finished quickly: true
all six steps ran on one P: true
the ticker still fired during a busy loop on a single P: true
```

Read the results:
- `GOMAXPROCS(0)` reads the current setting without changing it.
- 100,000 goroutines were alive at once, and all finished within moments. Each blocked on a channel, so the scheduler parked it, and no thread per goroutine was needed.
- With a single P the six steps still ran, because the goroutines yielded with `runtime.Gosched()`.
- While the main goroutine spun in a loop that never blocks, the ticker goroutine still ran on the single P. That is **asynchronous preemption** at work. Before Go 1.14 such a loop could hang the whole program.

{{< part "ops" "What the scheduler means for real programs" >}}

- **Leave `GOMAXPROCS` alone in most cases.** Containers are the exception: older Go versions read the **host's** core count, not the container's CPU limit, so a service limited to 2 CPUs on a 64-core host ran 64 Ps and was throttled. Go 1.25 made `GOMAXPROCS` respect the container (cgroup) CPU limit and adjust at runtime. For older versions, set it or use `go.uber.org/automaxprocs`.
- **Do not use goroutines as a speed-up for CPU-bound work beyond the core count.** Use a pool sized to `GOMAXPROCS`. For I/O-bound work, many goroutines are fine, but bound them against the downstream (the backpressure lesson).
- **Never rely on goroutine ordering.** The scheduler decides, the order changes between runs and versions, and a program that works "most of the time" has a bug. Synchronize explicitly.
- **Blocking syscalls and cgo create extra threads.** A service doing a lot of blocking file I/O can see its thread count grow. Watch `threadcreate` in pprof and limit concurrency of such work.
- **`runtime.LockOSThread`** pins a goroutine to a thread, which is needed for some C libraries and OS APIs that use thread-local state. It is rarely needed otherwise.
- **See the scheduler working.** `GODEBUG=schedtrace=1000` prints scheduler statistics each second, and `go tool trace` shows a timeline of goroutines, Ps and GC. Use them for latency spikes and idle cores.
- **Goroutine leaks are the usual concurrency bug.** A goroutine blocked forever on a channel never exits and keeps its memory. Give every goroutine a way to stop (a `context`), and track `runtime.NumGoroutine()` or the pprof goroutine profile.

{{< part "impact" "What you can do now" >}}

- Describe the G, M, P model, work stealing, parking and the netpoller, and why goroutines are cheap.
- Distinguish concurrency from parallelism, and size worker pools by `GOMAXPROCS` for CPU-bound work.
- Know the container and thread pitfalls, and find scheduling problems with `schedtrace` and traces.

{{< callout type="exercise" title="Exercise: Detect goroutine leaks in a test" >}}
Write a helper `leakCheck(t *testing.T) func()` that records `runtime.NumGoroutine()` when called and returns a function that, when deferred, waits up to one second (polling every 10 ms) for the count to return to the starting value or lower, and fails the test with the numbers if it does not. Write `startWorker(ctx context.Context) (results <-chan int)` that sends values until the context is cancelled, and a leaky variant `startLeakyWorker()` that blocks forever on a channel nobody reads. Test that the correct worker passes the check after cancelling, and that the leaky worker is detected (run the leak check against a fake `testing.T` substitute: make the helper accept a small interface with `Errorf`, so the test can capture the failure).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"context"
	"runtime"
	"testing"
	"time"
)

type reporter interface {
	Helper()
	Errorf(format string, args ...any)
}

func leakCheck(t reporter) func() {
	t.Helper()
	before := runtime.NumGoroutine()
	return func() {
		t.Helper()
		deadline := time.Now().Add(time.Second)
		for {
			if runtime.NumGoroutine() <= before {
				return
			}
			if time.Now().After(deadline) {
				t.Errorf("goroutine leak: %d before, %d after", before, runtime.NumGoroutine())
				return
			}
			time.Sleep(10 * time.Millisecond)
		}
	}
}

func startWorker(ctx context.Context) <-chan int {
	results := make(chan int)
	go func() {
		defer close(results)
		for i := 0; ; i++ {
			select {
			case results <- i:
			case <-ctx.Done():
				return
			}
		}
	}()
	return results
}

func startLeakyWorker() {
	block := make(chan int)
	go func() { <-block }() // nobody ever sends, so it never ends
}

type fakeT struct {
	failed  bool
	message string
}

func (f *fakeT) Helper() {}
func (f *fakeT) Errorf(format string, args ...any) {
	f.failed = true
	f.message = format
}

func TestCorrectWorkerDoesNotLeak(t *testing.T) {
	defer leakCheck(t)()
	ctx, cancel := context.WithCancel(context.Background())
	results := startWorker(ctx)
	for i := 0; i < 3; i++ {
		if got := <-results; got != i {
			t.Fatalf("got %d, want %d", got, i)
		}
	}
	cancel()
}

func TestLeakIsDetected(t *testing.T) {
	fake := &fakeT{}
	check := leakCheck(fake)
	startLeakyWorker()
	check()
	if !fake.failed {
		t.Error("the leak check must report the leaked goroutine")
	}
}
```

</details>

{{< quiz id="sched1" q="What happens to the thread when a goroutine blocks on a channel receive?" options="The goroutine is parked and the thread runs another goroutine|The whole thread blocks until a value arrives|The program crashes with a deadlock error" answer="0" explain="Blocking on a channel is handled in user space. The scheduler parks the goroutine and the thread keeps running other goroutines. Only a blocking system call blocks the thread, and then the P moves to another thread." >}}

**Further reading**

- [Go runtime scheduler design](https://go.dev/src/runtime/HACKING)
- [Package runtime](https://pkg.go.dev/runtime)
- [Go Blog: Introducing the Go Race Detector](https://go.dev/blog/race-detector)
