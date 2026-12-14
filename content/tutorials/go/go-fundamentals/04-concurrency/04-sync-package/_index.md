---
title: "The sync Package"
linkTitle: "The sync Package"
description: "Protect shared state with sync.Mutex and RWMutex, run initialization once with sync.Once, use sync/atomic counters, and know when a lock beats a channel."
weight: 4
---

{{< part "concept" "Locks for shared state" >}}

Channels move data between goroutines. When goroutines must **share** a piece of state, such as a cache, a counter or a registry, a **lock** is usually simpler. The `sync` package provides the tools:
- **`sync.Mutex`**: mutual exclusion. `Lock()` waits until no one else holds the lock, and `Unlock()` releases it. The standard idiom is `mu.Lock(); defer mu.Unlock()`.
- **`sync.RWMutex`**: many readers **or** one writer. Readers use `RLock`/`RUnlock`, writers use `Lock`/`Unlock`. It helps when reads are much more frequent than writes.
- **`sync.WaitGroup`**: wait for a group of goroutines to finish.
- **`sync.Once`**: run a function **exactly once**, even if many goroutines call it. `sync.OnceValue` (Go 1.21) returns a function that computes a value once and caches it.
- **`sync/atomic`**: lock-free operations on single numbers, such as `atomic.Int64` with `Add` and `Load`. Use them for counters and flags.
- Also: `sync.Map` (a concurrent map for special access patterns), `sync.Pool` (a pool of reusable temporary objects) and `sync.Cond`. You will use these less often.

The rules: a mutex protects **data**, so keep the mutex next to the data it guards, in the same struct. **Never copy** a mutex after first use. Every access to the guarded data, **reads too**, must hold the lock.

{{< part "code" "A counter, a read-mostly cache, Once and atomics" >}}

### A counter protected by a mutex

A mutex makes the read and the write of a shared map one indivisible step.

```go {output=auto race=true}
package main

import (
	"fmt"
	"sync"
	"sync/atomic"
)

type SafeCounter struct {
	mu     sync.Mutex
	counts map[string]int
}

func NewSafeCounter() *SafeCounter {
	return &SafeCounter{counts: make(map[string]int)}
}

func (c *SafeCounter) Inc(key string) {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.counts[key]++
}

func (c *SafeCounter) Get(key string) int {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.counts[key]
}

```

### A cache with a read-write lock

Many goroutines may read at once, and a writer waits for exclusive access.

```go {cont=true}
type Cache struct {
	mu    sync.RWMutex
	items map[string]string
}

func (c *Cache) Get(key string) (string, bool) {
	c.mu.RLock() // many readers can hold this at once
	defer c.mu.RUnlock()
	value, ok := c.items[key]
	return value, ok
}

func (c *Cache) Set(key, value string) {
	c.mu.Lock() // a writer is exclusive
	defer c.mu.Unlock()
	if c.items == nil {
		c.items = make(map[string]string)
	}
	c.items[key] = value
}

```

### Count safely from many goroutines

Run many goroutines against the counter and the cache, and compare the totals.

```go {cont=true}
func main() {
	var wg sync.WaitGroup

	counter := NewSafeCounter()
	for range 100 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for range 100 {
				counter.Inc("hits")
			}
		}()
	}
	wg.Wait()
	fmt.Println("mutex-protected map counter:", counter.Get("hits"))

	var cache Cache
	cache.Set("language", "Go")
	for range 20 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			cache.Get("language")
		}()
	}
	wg.Wait()
	value, _ := cache.Get("language")
	fmt.Println("cache after concurrent reads:", value)

```

### Atomic values and sync.Once

This continues inside the function above. Atomic counters need no lock, and sync.Once runs an initialization exactly one time.

```go {cont=true}
	var requests atomic.Int64
	for range 50 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for range 200 {
				requests.Add(1)
			}
		}()
	}
	wg.Wait()
	fmt.Println("atomic counter:", requests.Load())

	var once sync.Once
	initialized := 0
	for range 10 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			once.Do(func() { initialized++ })
		}()
	}
	wg.Wait()
	fmt.Println("Once ran the function", initialized, "time")

	loads := 0
	config := sync.OnceValue(func() string {
		loads++
		return "loaded configuration"
	})
	fmt.Println(config(), "|", config(), "| computed", loads, "time")
}
```

```text {filename="Output"}
mutex-protected map counter: 10000
cache after concurrent reads: Go
atomic counter: 10000
Once ran the function 1 time
loaded configuration | loaded configuration | computed 1 time
```

Read the results:
- 100 goroutines each incremented a **map** 100 times, and the total is exactly `10000`. A map without the mutex would crash with a fatal error, and with `-race` the detector would report it.
- The cache uses `RWMutex`: reads share the lock, and `Set` is exclusive.
- `atomic.Int64` gave the exact total of `10000` with no lock, because each `Add` is one indivisible operation.
- `Once` ran its function a single time out of ten calls, and all callers waited until it finished. `OnceValue` computed the value once and returned the cached result afterward.

{{< part "ops" "Locks and state in production" >}}

- **Keep critical sections short.** Hold a lock only while you touch the shared data. Do **not** call the network, a database or `time.Sleep` while holding a mutex. Copy what you need, unlock, then do the slow work.
- **Always `defer Unlock`** right after `Lock`, unless you have a measured reason. It makes every return path, and a panic, release the lock.
- **Mutexes are not reentrant.** A method that holds the lock and calls another method that locks the same mutex **deadlocks**. Split into a locking public method and an unexported method that assumes the lock is held (`incLocked`).
- **Lock ordering prevents deadlocks.** If code ever takes two locks, always take them in the same order everywhere.
- **Never copy a type that contains a mutex.** Pass it by pointer. `go vet` reports copies (`copylocks`).
- **Return copies, not the guarded data.** A method that returns the internal map or slice hands the caller unsynchronized access. Return a copy (`maps.Clone`, `slices.Clone`) or provide the operations as methods.
- **Choose `atomic` only for a single value.** Two atomics are not atomic together. When an invariant spans several fields, use a mutex.
- **Choose `RWMutex` only when reads dominate and measured contention exists.** A plain `Mutex` is faster in many cases, because an `RWMutex` has more bookkeeping.
- **Measure contention.** The `pprof` mutex profile and the block profile show which locks goroutines wait on. The tooling module shows pprof.

{{< part "impact" "What you can do now" >}}

- Protect shared maps and counters with `Mutex` and `RWMutex`, and use atomics for single numbers.
- Initialize shared state once with `Once` and `OnceValue`.
- Avoid the classic lock mistakes: reentrancy, copying, long critical sections and returning guarded data.

{{< callout type="exercise" title="Exercise: A concurrent stats collector" >}}
Write `Stats` with `Record(key string, duration time.Duration)`, `Count(key string) int`, `Total(key string) time.Duration` and `Snapshot() map[string]int` that returns a **copy** of the counts. It must be safe for many goroutines (use an `RWMutex`), and it must work as a zero value (create the maps lazily). Check it with 50 goroutines recording 100 times each, with the race detector on, and check that changing the snapshot does not change the stats.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true race=true}
package main

import (
	"fmt"
	"maps"
	"sync"
	"time"
)

type Stats struct {
	mu     sync.RWMutex
	counts map[string]int
	totals map[string]time.Duration
}

func (s *Stats) Record(key string, duration time.Duration) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.counts == nil {
		s.counts = make(map[string]int)
		s.totals = make(map[string]time.Duration)
	}
	s.counts[key]++
	s.totals[key] += duration
}

func (s *Stats) Count(key string) int {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return s.counts[key]
}

func (s *Stats) Total(key string) time.Duration {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return s.totals[key]
}

func (s *Stats) Snapshot() map[string]int {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return maps.Clone(s.counts)
}

func main() {
	var stats Stats
	var wg sync.WaitGroup
	for range 50 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for range 100 {
				stats.Record("query", 2*time.Millisecond)
			}
		}()
	}
	wg.Wait()
	if stats.Count("query") != 5000 || stats.Total("query") != 10*time.Second {
		panic(fmt.Sprint("stats = ", stats.Count("query"), stats.Total("query")))
	}
	snapshot := stats.Snapshot()
	snapshot["query"] = -1
	if stats.Count("query") != 5000 {
		panic("the snapshot must be a copy")
	}
	var empty Stats
	if empty.Count("x") != 0 || len(empty.Snapshot()) != 0 {
		panic("the zero value must work")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="sync1" q="What happens when a goroutine calls Lock on a sync.Mutex that it already holds?" options="It deadlocks, because mutexes are not reentrant|It succeeds and counts the lock twice|It panics immediately" answer="0" explain="A sync.Mutex is not reentrant. A second Lock by the same goroutine waits forever for an Unlock that only that goroutine could perform." >}}

**Further reading**

- [Package sync](https://pkg.go.dev/sync)
- [Package sync/atomic](https://pkg.go.dev/sync/atomic)
- [The Go Memory Model](https://go.dev/ref/mem)
