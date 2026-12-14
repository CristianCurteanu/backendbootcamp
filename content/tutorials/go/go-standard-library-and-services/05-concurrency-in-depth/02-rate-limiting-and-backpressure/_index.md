---
title: "Rate Limiting and Backpressure"
linkTitle: "Rate Limiting and Backpressure"
description: "Limit how fast work enters a system with a token bucket, bound concurrency with semaphores, and use backpressure so overload slows callers and cannot crash you."
weight: 2
---

{{< part "concept" "Say no early, or fail everywhere" >}}

Every system has a capacity. When more work arrives than it can handle, queues grow, latency climbs, memory fills, and eventually everything fails together. **Backpressure** pushes the problem back to the caller: slow down, wait or retry later, rather than accept work that you cannot finish.

Tools, from simplest to most flexible:
- **A bounded channel** is a queue with a limit. A send blocks (or `select` with `default` fails fast) when it is full, which is backpressure for free.
- **A semaphore** limits how many operations run **at the same time**. In Go, a buffered channel of size `N` works: send to acquire, receive to release.
- **A token bucket** limits the **rate**: tokens refill at a steady rate up to a maximum **burst**, and each operation takes one. This allows short bursts and a steady average. The package `golang.org/x/time/rate` is the standard implementation. This lesson builds a small one with an injectable clock, so it can be tested exactly.
- **Load shedding**: when overloaded, reject new work quickly (`503` or `429` with `Retry-After`) rather than queue it until it times out.

Choose the limit based on the resource you protect: requests per second for an external API, concurrent operations for a database pool, bytes per second for bandwidth.

A token bucket refills at a steady rate up to the burst size, and each request takes a token or is rejected.

```mermaid
flowchart LR
  R["Refill: rate tokens per second, up to burst"] --> B(("Bucket"))
  Q["Request"] --> T{"Token available?"}
  B --> T
  T -->|yes| OK["Take one: process the request"]
  T -->|no| X["Reject: 429 and Retry-After"]
```

{{< part "code" "A token bucket, a semaphore and a bounded queue" >}}

### A token bucket

The bucket refills at a steady rate up to its burst size, and Allow takes a token or refuses.

```go {output=auto}
package main

import (
	"fmt"
	"sync"
	"sync/atomic"
	"time"
)

// Bucket is a token bucket driven by an injectable clock.
type Bucket struct {
	mu     sync.Mutex
	rate   float64 // tokens per second
	burst  float64
	tokens float64
	last   time.Time
	now    func() time.Time
}

func NewBucket(rate float64, burst int, now func() time.Time) *Bucket {
	return &Bucket{rate: rate, burst: float64(burst), tokens: float64(burst), last: now(), now: now}
}

func (b *Bucket) Allow() bool {
	b.mu.Lock()
	defer b.mu.Unlock()
	current := b.now()
	b.tokens = min(b.burst, b.tokens+current.Sub(b.last).Seconds()*b.rate)
	b.last = current
	if b.tokens >= 1 {
		b.tokens--
		return true
	}
	return false
}

```

### Use the bucket with a fake clock

A controlled clock makes the refill exact and the output repeatable.

```go {cont=true}
func main() {
	// 1. Token bucket: 2 tokens per second, burst of 3, with a fake clock.
	clock := time.Date(2025, 1, 1, 0, 0, 0, 0, time.UTC)
	bucket := NewBucket(2, 3, func() time.Time { return clock })
	attempt := func(label string) {
		fmt.Printf("%-22s allowed=%v\n", label, bucket.Allow())
	}
	attempt("t=0.0s (1st of burst)")
	attempt("t=0.0s (2nd of burst)")
	attempt("t=0.0s (3rd of burst)")
	attempt("t=0.0s (bucket empty)")
	clock = clock.Add(500 * time.Millisecond)
	attempt("t=0.5s (1 token back)")
	attempt("t=0.5s (empty again)")
	clock = clock.Add(10 * time.Second)
	attempt("t=10.5s (refilled)")
	allowed := 0
	for i := 0; i < 10; i++ {
		if bucket.Allow() {
			allowed++
		}
	}
	fmt.Println("after a long pause, a burst of 10 allows only:", allowed, "(more tokens are never stored than the burst)")

```

### Limit concurrency with a semaphore

This continues inside the function above. A buffered channel lets at most three jobs run at the same time.

```go {cont=true}
	// 2. Semaphore: at most 3 jobs run at once, however many are started.
	semaphore := make(chan struct{}, 3)
	var running, maxRunning atomic.Int32
	var wg sync.WaitGroup
	for i := 0; i < 12; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			semaphore <- struct{}{}        // acquire (blocks when 3 are running)
			defer func() { <-semaphore }() // release
			n := running.Add(1)
			for {
				old := maxRunning.Load()
				if n <= old || maxRunning.CompareAndSwap(old, n) {
					break
				}
			}
			time.Sleep(10 * time.Millisecond)
			running.Add(-1)
		}()
	}
	wg.Wait()
	fmt.Println("12 jobs finished, highest concurrency seen:", maxRunning.Load())

```

### A bounded queue that sheds load

This continues inside the function above. When the queue is full, new work is rejected immediately.

```go {cont=true}
	// 3. A bounded queue with load shedding: reject instead of waiting.
	queue := make(chan int, 2)
	accepted, shed := 0, 0
	for i := 0; i < 5; i++ {
		select {
		case queue <- i:
			accepted++
		default:
			shed++ // the caller would get 429 Too Many Requests
		}
	}
	fmt.Println("queue of 2 with 5 arrivals: accepted", accepted, "shed", shed)
}
```

```text {filename="Output"}
t=0.0s (1st of burst)  allowed=true
t=0.0s (2nd of burst)  allowed=true
t=0.0s (3rd of burst)  allowed=true
t=0.0s (bucket empty)  allowed=false
t=0.5s (1 token back)  allowed=true
t=0.5s (empty again)   allowed=false
t=10.5s (refilled)     allowed=true
after a long pause, a burst of 10 allows only: 2 (more tokens are never stored than the burst)
12 jobs finished, highest concurrency seen: 3
queue of 2 with 5 arrivals: accepted 2 shed 3
```

Read the results:
- The bucket allowed three requests at once (the burst), refused the fourth, and allowed one again after 0.5 s because the rate is 2 tokens per second. Both the refill and the cap are visible, and the fake clock makes the result exact.
- After a long idle time the bucket held **only the burst size**, not the sum of all missed tokens, so a rate limiter cannot be used to store up unlimited credit.
- The semaphore let 12 jobs start but never more than 3 run together.
- The bounded queue accepted two items and shed the other three immediately instead of growing without bound.

{{< part "ops" "Backpressure in production" >}}

- **Every queue needs a limit.** An unbounded channel, slice or goroutine-per-request is a memory leak waiting for a traffic spike. Decide the limit, and decide what happens when it is full: block, drop the oldest, or reject.
- **Reject early and clearly.** Return `429 Too Many Requests` (client exceeded its share) or `503 Service Unavailable` (server overloaded) with a `Retry-After` header, so well-behaved clients back off.
- **Limit per client and globally.** A per-IP or per-API-key bucket protects fairness, and a global limit protects the service. Keep per-client state in a map with expiry, or it grows forever.
- **For production use `golang.org/x/time/rate`.** Its `Limiter` has `Allow`, `Wait(ctx)` (blocks, honoring cancellation) and `Reserve`. It is in the extended module, so it needs `go get`, and it is not run in this lesson.
- **Size semaphores to the downstream resource.** If the database pool has 20 connections, allow about that many concurrent queries, not 1000 goroutines waiting on 20 connections.
- **`golang.org/x/sync/errgroup` with `SetLimit(n)`** runs a group of tasks with bounded concurrency and error propagation, which is the usual way to process a batch.
- **Limit retries too.** Retrying failed calls multiplies the load on a struggling service, so use backoff, a retry budget, and circuit breakers.
- **Watch queue depth and latency percentiles** and alert on them. A growing queue is the early warning that the system is past its capacity.
- **Distributed limits need shared state** (Redis, or the API gateway), because each instance only sees its own traffic.

{{< part "impact" "What you can do now" >}}

- Implement a token bucket with a testable clock, and explain rate versus burst.
- Bound concurrency with a semaphore and bound queues with a buffered channel, shedding load when full.
- Choose between blocking, dropping and rejecting, and report overload to clients with the right status.

{{< callout type="exercise" title="Exercise: A fixed-size worker pool with shedding" >}}
Write `type Pool struct` created by `NewPool(workers, queueSize int)` with `Submit(job func()) bool` that returns `false` immediately when the queue is full (without blocking), and `Close()` that stops accepting jobs, waits for queued and running jobs to finish, and can be called safely. Also `Submit` after `Close` must return `false`, never panic. Test with `-race`: all accepted jobs run exactly once; with workers blocked on a channel and a queue of 2, submitting 5 jobs accepts exactly `workers + 2` of them and sheds the rest; `Close` waits for completion; `Submit` after `Close` returns `false`.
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

type Pool struct {
	mu     sync.Mutex
	closed bool
	jobs   chan func()
	wg     sync.WaitGroup
}

func NewPool(workers, queueSize int) *Pool {
	p := &Pool{jobs: make(chan func(), queueSize)}
	for i := 0; i < workers; i++ {
		p.wg.Add(1)
		go func() {
			defer p.wg.Done()
			for job := range p.jobs {
				job()
			}
		}()
	}
	return p
}

func (p *Pool) Submit(job func()) bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.closed {
		return false
	}
	select {
	case p.jobs <- job:
		return true
	default:
		return false
	}
}

func (p *Pool) Close() {
	p.mu.Lock()
	if !p.closed {
		p.closed = true
		close(p.jobs)
	}
	p.mu.Unlock()
	p.wg.Wait()
}

func TestPoolRunsAcceptedJobsOnce(t *testing.T) {
	pool := NewPool(4, 100)
	var ran atomic.Int32
	accepted := 0
	for i := 0; i < 50; i++ {
		if pool.Submit(func() { ran.Add(1) }) {
			accepted++
		}
	}
	pool.Close()
	if int(ran.Load()) != accepted || accepted != 50 {
		t.Errorf("ran %d, accepted %d, want 50 each", ran.Load(), accepted)
	}
}

func TestPoolSheds(t *testing.T) {
	const workers, queue = 2, 2
	pool := NewPool(workers, queue)
	release := make(chan struct{})
	started := make(chan struct{}, workers)
	blocked := func() { started <- struct{}{}; <-release }

	// Occupy every worker first, so the queue size is the only remaining capacity.
	for i := 0; i < workers; i++ {
		if !pool.Submit(blocked) {
			t.Fatal("a worker slot must be available")
		}
	}
	for i := 0; i < workers; i++ {
		<-started
	}
	accepted, shed := 0, 0
	for i := 0; i < 5; i++ {
		if pool.Submit(func() {}) {
			accepted++
		} else {
			shed++
		}
	}
	if accepted != queue || shed != 3 {
		t.Errorf("accepted %d shed %d, want %d and 3", accepted, shed, queue)
	}
	close(release)
	pool.Close()
	if pool.Submit(func() {}) {
		t.Error("Submit after Close must return false")
	}
	pool.Close() // closing twice is safe
}
```

</details>

{{< quiz id="bp1" q="What is the main benefit of a bounded queue with load shedding?" options="The service stays responsive and rejects excess work early, instead of growing queues until it fails|It makes every request faster|It removes the need for timeouts" answer="0" explain="Unbounded queues turn overload into huge latency and memory use. A bound with fast rejection keeps accepted requests healthy and tells clients to back off." >}}

**Further reading**

- [Package golang.org/x/time/rate](https://pkg.go.dev/golang.org/x/time/rate)
- [Google SRE Book: Handling Overload](https://sre.google/sre-book/handling-overload/)
- [Go Concurrency Patterns: Pipelines and cancellation](https://go.dev/blog/pipelines)
