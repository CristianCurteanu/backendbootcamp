---
title: "Atomics, sync.Pool and the Memory Model"
linkTitle: "Atomics, sync.Pool and the Memory Model"
description: "Use sync/atomic for lock-free counters and flags, sync.Pool and sync.Once for reuse and setup, and learn what the Go memory model guarantees between goroutines."
weight: 1
---

{{< part "concept" "When a mutex is more than you need" >}}

A mutex protects a **section of code**. For a single number or flag, **`sync/atomic`** is lighter: one indivisible CPU operation, no locking. The typed values (Go 1.19 and later) are the easiest to use correctly: `atomic.Int64`, `atomic.Bool`, `atomic.Pointer[T]`, `atomic.Value`.

- **`Add`, `Load`, `Store`, `Swap`, `CompareAndSwap`** are the operations. `CompareAndSwap(old, new)` changes the value only if it still equals `old`, which is the building block of lock-free algorithms, and of "run once" flags.
- **Atomics fix one variable, not a relationship between variables.** Two atomics updated one after the other can be seen half-way by another goroutine. When values must change together, use a mutex, or publish an **immutable snapshot** through one `atomic.Pointer`.

Related tools:
- **`sync.Once`** (and `sync.OnceValue`, `OnceFunc` from Go 1.21) runs an initialization exactly once, and every caller waits until it has finished.
- **`sync.Pool`** keeps a set of reusable temporary objects (buffers, encoders) so the garbage collector has less to do. The pool may drop objects at any time, so it is a cache for performance, never a store for data you need.

**The Go memory model** says when one goroutine is **guaranteed to see** what another did. The core rule is **happens-before**: a write is visible to a read only if something orders them, such as a channel send before the matching receive, `Unlock` before a later `Lock`, the end of `once.Do` before `Do` returns, an atomic store before an atomic load that sees it, or `go` statement before the goroutine runs. Without such an ordering, a read may see an old value, a new value or a torn mix, and the program has a **data race**.

{{< part "code" "Counters, flags, snapshots, Once and Pool" >}}

### A counter without a lock

An atomic counter is updated by fifty goroutines.

```go {output=auto}
package main

import (
	"bytes"
	"fmt"
	"sync"
	"sync/atomic"
)

type Settings struct {
	Name    string
	Retries int
}

func main() {
	// 1. A counter shared by many goroutines, without a lock.
	var requests atomic.Int64
	var wg sync.WaitGroup
	for i := 0; i < 50; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := 0; j < 1000; j++ {
				requests.Add(1)
			}
		}()
	}
	wg.Wait()
	fmt.Println("requests counted:", requests.Load())

```

### CompareAndSwap

This continues inside the function above. Exactly one of many goroutines wins a one-time transition.

```go {cont=true}
	// 2. CompareAndSwap: exactly one goroutine wins a one-time transition.
	var started atomic.Bool
	var winners atomic.Int32
	for i := 0; i < 20; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			if started.CompareAndSwap(false, true) {
				winners.Add(1)
			}
		}()
	}
	wg.Wait()
	fmt.Println("goroutines that won the race to start:", winners.Load())

```

### Publish an immutable snapshot

This continues inside the function above. Readers load a pointer to a complete value, so they never see a half-updated one.

```go {cont=true}
	// 3. Publish an immutable snapshot: readers never see a half-updated value.
	var current atomic.Pointer[Settings]
	current.Store(&Settings{Name: "v1", Retries: 3})
	for i := 0; i < 5; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := 0; j < 1000; j++ {
				s := current.Load() // always a complete Settings
				if s.Name == "v1" && s.Retries != 3 || s.Name == "v2" && s.Retries != 5 {
					panic("torn read")
				}
			}
		}()
	}
	current.Store(&Settings{Name: "v2", Retries: 5}) // replace the whole value at once
	wg.Wait()
	fmt.Println("final settings:", *current.Load())

```

### Run something once

This continues inside the function above. sync.Once and OnceValue run an initialization a single time.

```go {cont=true}
	// 4. Once: initialization happens one time, and everybody waits for it.
	var once sync.Once
	var initialized atomic.Int32
	for i := 0; i < 10; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			once.Do(func() { initialized.Add(1) })
		}()
	}
	wg.Wait()
	fmt.Println("init ran:", initialized.Load(), "time(s)")

	expensive := sync.OnceValue(func() int { fmt.Println("computing the value once"); return 42 })
	fmt.Println("OnceValue:", expensive(), expensive())

```

### Reuse buffers with a Pool

This continues inside the function above. A sync.Pool avoids allocating a new buffer for every use.

```go {cont=true}
	// 5. Pool: reuse buffers instead of allocating a new one each time.
	var created atomic.Int32
	pool := sync.Pool{New: func() any { created.Add(1); return new(bytes.Buffer) }}
	for i := 0; i < 1000; i++ {
		buffer := pool.Get().(*bytes.Buffer)
		buffer.Reset() // always clear a pooled object before use
		fmt.Fprintf(buffer, "message %d", i)
		pool.Put(buffer)
	}
	fmt.Println("buffers created for 1000 uses is far fewer:", created.Load() < 100)
}
```

```text {filename="Output"}
requests counted: 50000
goroutines that won the race to start: 1
final settings: {v2 5}
init ran: 1 time(s)
computing the value once
OnceValue: 42 42
buffers created for 1000 uses is far fewer: true
```

Read the results:
- 50 goroutines added 1000 each, and the counter shows exactly 50000. With a plain `int` the same code would lose updates, and the race detector (`go run -race`) would report it.
- Only one of 20 goroutines won the `CompareAndSwap`, so exactly one initialization or start can happen.
- The `atomic.Pointer` snapshot gave readers a **complete** `Settings` value every time. Replacing the pointer is one atomic step, while changing two fields one by one would not be.
- `sync.Once` ran its function a single time for ten callers, and `OnceValue` computed once and returned the cached result to both calls.
- The pool allowed 1000 uses with far fewer buffers than uses. The exact count is not fixed, because the pool may free objects at a garbage collection.

{{< part "ops" "Rules that keep concurrent code correct" >}}

- **Prefer channels and mutexes first,** and reach for atomics when you have measured a need or the pattern is simple (a counter, a flag, a swapped pointer). Clever lock-free code is easy to get wrong.
- **Never mix atomic and plain access to the same variable.** If it is atomic anywhere, it is atomic everywhere. The typed `atomic.Int64` makes that mistake impossible, because the value cannot be read without its methods.
- **Always run tests with `-race`.** The detector finds the races that the memory model forbids, and does it with high accuracy. It is not a proof, since it only sees executions that happened.
- **Do not copy values that contain atomics, mutexes or `sync.Pool`.** `go vet` reports copied locks.
- **Reset pooled objects when you take them,** and never keep a pointer to a pooled object after `Put`. Pool large or frequently allocated temporary objects only, because for small values the pool costs more than it saves. Benchmark first.
- **Use `sync.Once` for lazy initialization** instead of double-checked locking with a flag, which is racy without atomics. In Go 1.21 and later, `OnceValue` and `OnceValues` are shorter.
- **Do not use a data race as a "benign" optimization.** The compiler and the CPU may reorder or cache values, and a "harmless" race can still produce a wrong result on another architecture or compiler version.
- **A false-sharing note:** counters updated by different goroutines but living on the same cache line slow each other down. For hot per-CPU counters, shard them, and pad if a profile shows the problem.

{{< part "impact" "What you can do now" >}}

- Choose between an atomic, a mutex and a channel for a given piece of shared state.
- Publish immutable snapshots with `atomic.Pointer`, run setup once with `sync.Once`, and reuse buffers with `sync.Pool`.
- Explain happens-before, and use the race detector as the default check.

{{< callout type="exercise" title="Exercise: A lock-free statistics counter" >}}
Write `type Stats struct` with `Hit()`, `Miss()` and `Snapshot() (hits, misses int64, ratio float64)`, using `atomic.Int64` fields. `ratio` is `hits / (hits + misses)`, and `0` when there are no requests. Also write `type Config` holder: `Config.Store(map[string]string)` copying the map and `Config.Get(key)` reading through an `atomic.Pointer` snapshot, so that updates replace the whole map. Test with `-race`: 100 goroutines recording hits and misses, with the totals checked, the ratio on an empty counter, and concurrent `Get` while another goroutine calls `Store`, where a reader must never see a map that mixes two versions (store maps whose keys `a` and `b` always have the same value).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true race=true}
package main

import (
	"sync"
	"sync/atomic"
	"testing"
)

type Stats struct{ hits, misses atomic.Int64 }

func (s *Stats) Hit()  { s.hits.Add(1) }
func (s *Stats) Miss() { s.misses.Add(1) }

func (s *Stats) Snapshot() (hits, misses int64, ratio float64) {
	hits, misses = s.hits.Load(), s.misses.Load()
	if total := hits + misses; total > 0 {
		ratio = float64(hits) / float64(total)
	}
	return hits, misses, ratio
}

type ConfigHolder struct {
	current atomic.Pointer[map[string]string]
}

func (c *ConfigHolder) Store(values map[string]string) {
	copied := make(map[string]string, len(values))
	for k, v := range values {
		copied[k] = v
	}
	c.current.Store(&copied)
}

func (c *ConfigHolder) Get(key string) (string, bool) {
	m := c.current.Load()
	if m == nil {
		return "", false
	}
	v, ok := (*m)[key]
	return v, ok
}

func (c *ConfigHolder) snapshot() map[string]string {
	if m := c.current.Load(); m != nil {
		return *m
	}
	return nil
}

func TestStats(t *testing.T) {
	var s Stats
	if h, m, r := s.Snapshot(); h != 0 || m != 0 || r != 0 {
		t.Errorf("empty = %d %d %v", h, m, r)
	}
	var wg sync.WaitGroup
	for i := 0; i < 100; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for j := 0; j < 100; j++ {
				s.Hit()
				if j%4 == 0 {
					s.Miss()
				}
			}
		}()
	}
	wg.Wait()
	hits, misses, ratio := s.Snapshot()
	if hits != 10000 || misses != 2500 {
		t.Errorf("hits %d misses %d, want 10000 and 2500", hits, misses)
	}
	if want := 10000.0 / 12500.0; ratio != want {
		t.Errorf("ratio = %v, want %v", ratio, want)
	}
}

func TestConfigNeverMixesVersions(t *testing.T) {
	var holder ConfigHolder
	if _, ok := holder.Get("a"); ok {
		t.Fatal("empty holder must report not found")
	}
	holder.Store(map[string]string{"a": "0", "b": "0"})

	done := make(chan struct{})
	var wg sync.WaitGroup
	for i := 0; i < 4; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for {
				select {
				case <-done:
					return
				default:
				}
				m := holder.snapshot()
				if m["a"] != m["b"] {
					t.Errorf("mixed versions: %v", m)
					return
				}
			}
		}()
	}
	for v := 1; v <= 200; v++ {
		value := string(rune('0' + v%10))
		holder.Store(map[string]string{"a": value, "b": value})
	}
	close(done)
	wg.Wait()
}
```

</details>

{{< quiz id="atomic1" q="When must you use a mutex instead of separate atomic variables?" options="When several values must change together as one consistent unit|When you only need a counter|When the variable is a boolean" answer="0" explain="Each atomic operation is indivisible on its own, but two atomics updated in sequence can be observed half-way. Use a mutex, or swap one immutable snapshot through a single atomic pointer." >}}

**Further reading**

- [The Go Memory Model](https://go.dev/ref/mem)
- [Package sync/atomic](https://pkg.go.dev/sync/atomic)
- [Package sync: Pool](https://pkg.go.dev/sync#Pool)
