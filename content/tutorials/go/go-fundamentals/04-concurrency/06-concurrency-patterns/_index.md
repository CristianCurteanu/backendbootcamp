---
title: "Concurrency Patterns"
linkTitle: "Concurrency Patterns"
description: "Combine goroutines, channels and context into reliable patterns: worker pools, bounded concurrency, an error group with cancellation, and leak-free pipelines."
weight: 6
---

{{< part "concept" "Patterns that scale" >}}

A few patterns cover most real concurrent work. They are built from the pieces of the previous lessons.
- **Worker pool.** A fixed number of goroutines read **jobs** from one channel and send **results** to another. It **bounds** the resources used, no matter how many jobs arrive.
- **Bounded concurrency with a semaphore.** A buffered channel of size `N` acts as a counter: send to acquire a slot, receive to release it. At most `N` tasks run at once.
- **Fan-out and fan-in.** Start several goroutines that read from one input (fan-out), and merge their outputs into one channel (fan-in).
- **Error group.** Run several tasks that return errors. The **first failure cancels** the shared context, so the others stop early, and `Wait` returns that first error. The package `golang.org/x/sync/errgroup` provides this. Below you build the idea yourself from the standard library, so you see how it works.
- **Pipelines with cancellation.** Every stage accepts a context and stops sending when it is canceled. Without that, a consumer that stops early leaves producers **blocked forever**.

All of them follow three rules: **know who closes each channel**, **give every blocking operation a way out** (a context), and **wait for every goroutine** before you return.

A worker pool reads jobs from one channel, many workers process them, and results are collected from another channel.

```mermaid
flowchart LR
  P["Producer"] --> J(("jobs channel"))
  J --> W1["Worker 1"] --> RS(("results channel"))
  J --> W2["Worker 2"] --> RS
  J --> W3["Worker 3"] --> RS
  RS --> C["Collector"]
```

{{< part "code" "A worker pool, a semaphore, an error group and a leak-free stream" >}}

### A worker pool

A fixed number of goroutines take jobs from one channel and send results to another.

```go {output=auto race=true}
package main

import (
	"context"
	"errors"
	"fmt"
	"runtime"
	"sync"
	"sync/atomic"
	"time"
)

type result struct {
	index int
	value int
}

// workerPool processes the jobs with a fixed number of goroutines.
func workerPool(jobs []int, workers int, work func(int) int) []int {
	jobCh := make(chan result)
	resultCh := make(chan result)
	var wg sync.WaitGroup
	for range workers {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for job := range jobCh {
				resultCh <- result{job.index, work(job.value)}
			}
		}()
	}
	go func() {
		for i, value := range jobs {
			jobCh <- result{i, value}
		}
		close(jobCh)
		wg.Wait()
		close(resultCh)
	}()
	out := make([]int, len(jobs))
	for r := range resultCh {
		out[r.index] = r.value // each result carries its index, so the order is restored
	}
	return out
}

```

### An error group with cancellation

The first error cancels the others, and Wait returns that error.

```go {cont=true}
// Group runs functions concurrently; the first error cancels the others.
type Group struct {
	wg     sync.WaitGroup
	cancel context.CancelCauseFunc
	once   sync.Once
	err    error
}

func NewGroup(ctx context.Context) (*Group, context.Context) {
	ctx, cancel := context.WithCancelCause(ctx)
	return &Group{cancel: cancel}, ctx
}

func (g *Group) Go(f func() error) {
	g.wg.Add(1)
	go func() {
		defer g.wg.Done()
		if err := f(); err != nil {
			g.once.Do(func() {
				g.err = err
				g.cancel(err)
			})
		}
	}()
}

func (g *Group) Wait() error {
	g.wg.Wait()
	g.cancel(nil)
	return g.err
}

```

### A generator that never leaks

A goroutine that sends values must also watch the context, or it blocks forever when nobody reads.

```go {cont=true}
// numbers streams integers until the context ends. It never leaks.
func numbers(ctx context.Context) <-chan int {
	out := make(chan int)
	go func() {
		defer close(out)
		for i := 1; ; i++ {
			select {
			case out <- i:
			case <-ctx.Done():
				return
			}
		}
	}()
	return out
}

```

### Run the worker pool

Run the pool and check that no more than the allowed number of workers ever ran at once.

```go {cont=true}
func main() {
	squares := workerPool([]int{1, 2, 3, 4, 5, 6, 7, 8, 9}, 3, func(n int) int { return n * n })
	fmt.Println("worker pool, in input order:", squares)

	var running, peak atomic.Int32
	var wg sync.WaitGroup
	slots := make(chan struct{}, 3) // at most three tasks at once
	for range 12 {
		wg.Add(1)
		slots <- struct{}{} // acquire; blocks while three tasks are running
		go func() {
			defer wg.Done()
			defer func() { <-slots }() // release
			now := running.Add(1)
			for {
				old := peak.Load()
				if now <= old || peak.CompareAndSwap(old, now) {
					break
				}
			}
			time.Sleep(5 * time.Millisecond)
			running.Add(-1)
		}()
	}
	wg.Wait()
	fmt.Println("semaphore kept concurrency at or below 3:", peak.Load() <= 3, "| and above 1:", peak.Load() > 1)

```

### Run the group and check for leaks

This continues inside the function above. Run the error group, then compare the goroutine count before and after to prove nothing leaked.

```go {cont=true}
	group, ctx := NewGroup(context.Background())
	var canceled atomic.Int32
	group.Go(func() error { return errors.New("task 1 failed") })
	for range 3 {
		group.Go(func() error {
			select {
			case <-ctx.Done():
				canceled.Add(1)
				return ctx.Err()
			case <-time.After(5 * time.Second):
				return nil
			}
		})
	}
	err := group.Wait()
	fmt.Println("first error:", err, "| other tasks that stopped early:", canceled.Load())

	before := runtime.NumGoroutine()
	streamCtx, stop := context.WithCancel(context.Background())
	var taken []int
	for n := range numbers(streamCtx) {
		taken = append(taken, n)
		if len(taken) == 3 {
			break
		}
	}
	stop() // without this, the producer would block forever on its next send
	for i := 0; i < 100 && runtime.NumGoroutine() > before; i++ {
		time.Sleep(5 * time.Millisecond)
	}
	fmt.Println("took", taken, "| producer goroutine exited:", runtime.NumGoroutine() <= before)
}
```

```text {filename="Output"}
worker pool, in input order: [1 4 9 16 25 36 49 64 81]
semaphore kept concurrency at or below 3: true | and above 1: true
first error: task 1 failed | other tasks that stopped early: 3
took [1 2 3] | producer goroutine exited: true
```

Read the results:
- The pool handled nine jobs with three workers, and the results are in input order because each result carries its **index**.
- The semaphore admitted at most three tasks at a time, even though twelve goroutines were started. `atomic.CompareAndSwap` tracked the peak safely.
- The group's first error canceled the shared context, and the three waiting tasks stopped at once instead of waiting for five seconds. `Wait` returned the first error.
- The consumer took three numbers and canceled the context. The producer, which was blocked on a send, saw `Done`, closed its channel and exited, and the goroutine count went back to its starting value.

{{< part "ops" "Patterns in production" >}}

- **Bound everything.** Every pool, queue and fan-out needs a limit: workers, buffer size, number in flight. Unbounded goroutines or queues turn a traffic spike into an out-of-memory crash.
- **Choose the pool size by the bottleneck.** CPU-bound work: about `runtime.GOMAXPROCS(0)`. I/O-bound work: the limit of the downstream (a database pool of 20 connections means about 20 workers). Measure and adjust.
- **Prefer `errgroup` in real projects.** `golang.org/x/sync/errgroup` adds `SetLimit` for bounded concurrency, and it is the maintained version of the `Group` above. It is a separate module, so add it with `go get golang.org/x/sync`.
- **Propagate cancellation to every stage and every goroutine.** A pipeline stage that blocks on `out <- value` without a `select` on `ctx.Done()` leaks when the consumer stops.
- **Preserve what you need: order, errors, partial results.** A worker pool loses input order unless results carry an index. Decide how a single failure affects the rest, and write it down.
- **Close channels from one place.** Use the pattern in `workerPool`: one coordinator closes the output after `wg.Wait()`.
- **Detect leaks in tests.** Compare `runtime.NumGoroutine()` before and after, or use a leak-checking helper in your tests. A leaked goroutine in a request path is a slow memory leak.
- **Do not overuse concurrency.** A sequential loop that takes 2 ms is better than a worker pool that adds complexity. Parallelize when measurements show a need, and keep the sequential version for tests.

{{< part "impact" "What you can do now" >}}

- Build worker pools, semaphores and error groups from goroutines, channels and context.
- Write pipelines that cancel cleanly and do not leak goroutines.
- Bound concurrency and decide how errors and order are handled.

{{< callout type="exercise" title="Exercise: A parallel map with a limit" >}}
Write the generic function `ParallelMap[T, U any](ctx context.Context, items []T, limit int, f func(context.Context, T) (U, error)) ([]U, error)`. It runs `f` for every item with **at most `limit`** calls in flight, returns the results **in input order**, and on the **first error** cancels the context given to the other calls and returns that error. Check order and the limit, an error that stops the remaining work, and an empty input. Run with the race detector.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true race=true}
package main

import (
	"context"
	"errors"
	"fmt"
	"slices"
	"sync"
	"sync/atomic"
	"time"
)

func ParallelMap[T, U any](ctx context.Context, items []T, limit int, f func(context.Context, T) (U, error)) ([]U, error) {
	results := make([]U, len(items))
	if len(items) == 0 {
		return results, nil
	}
	if limit < 1 {
		limit = 1
	}
	ctx, cancel := context.WithCancelCause(ctx)
	defer cancel(nil)

	var (
		wg       sync.WaitGroup
		once     sync.Once
		firstErr error
	)
	slots := make(chan struct{}, limit)
loop:
	for i, item := range items {
		select {
		case slots <- struct{}{}:
		case <-ctx.Done():
			break loop
		}
		wg.Add(1)
		go func() {
			defer wg.Done()
			defer func() { <-slots }()
			value, err := f(ctx, item)
			if err != nil {
				once.Do(func() {
					firstErr = err
					cancel(err)
				})
				return
			}
			results[i] = value
		}()
	}
	wg.Wait()
	if firstErr != nil {
		return nil, firstErr
	}
	if err := ctx.Err(); err != nil {
		return nil, context.Cause(ctx)
	}
	return results, nil
}

func main() {
	ctx := context.Background()

	var running, peak atomic.Int32
	got, err := ParallelMap(ctx, []int{1, 2, 3, 4, 5, 6, 7, 8}, 3, func(_ context.Context, n int) (string, error) {
		now := running.Add(1)
		for {
			old := peak.Load()
			if now <= old || peak.CompareAndSwap(old, now) {
				break
			}
		}
		time.Sleep(5 * time.Millisecond)
		running.Add(-1)
		return fmt.Sprint(n * 10), nil
	})
	want := []string{"10", "20", "30", "40", "50", "60", "70", "80"}
	if err != nil || !slices.Equal(got, want) || peak.Load() > 3 {
		panic(fmt.Sprint("ordered results: ", got, err, peak.Load()))
	}

	boom := errors.New("boom")
	var started atomic.Int32
	_, err = ParallelMap(ctx, make([]int, 100), 2, func(ctx context.Context, _ int) (int, error) {
		if started.Add(1) == 2 {
			return 0, boom
		}
		select {
		case <-ctx.Done():
			return 0, ctx.Err()
		case <-time.After(20 * time.Millisecond):
			return 1, nil
		}
	})
	if !errors.Is(err, boom) || started.Load() >= 100 {
		panic(fmt.Sprint("error case: ", err, started.Load()))
	}

	empty, err := ParallelMap(ctx, []int(nil), 4, func(context.Context, int) (int, error) { return 0, nil })
	if err != nil || len(empty) != 0 {
		panic("empty input")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="pat1" q="Why do worker-pool results usually carry the index of the input item?" options="Workers finish in any order, and the index restores the input order|The index makes the workers faster|Channels require an index to deliver values" answer="0" explain="Goroutines complete in an unpredictable order, so each result carries the position it belongs to, and the collector writes it to that slot." >}}

**Further reading**

- [Go Blog: Go Concurrency Patterns: Pipelines and cancellation](https://go.dev/blog/pipelines)
- [Go Concurrency Patterns (Rob Pike, talk)](https://go.dev/talks/2012/concurrency.slide)
- [golang.org/x/sync/errgroup](https://pkg.go.dev/golang.org/x/sync/errgroup)
