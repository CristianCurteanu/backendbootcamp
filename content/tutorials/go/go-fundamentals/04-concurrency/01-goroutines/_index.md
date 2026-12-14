---
title: "Goroutines"
linkTitle: "Goroutines"
description: "Start concurrent work with the go keyword, wait with sync.WaitGroup, collect results without data races, and use the race detector to find the bugs left."
weight: 1
---

{{< part "concept" "Cheap concurrent functions" >}}

A **goroutine** is a function that runs **concurrently** with the rest of the program. You start one by putting `go` in front of a call: `go process(job)`. It is not an operating system thread. It is managed by the **Go runtime**, starts with a stack of a few kilobytes that grows as needed, and the runtime multiplexes thousands of goroutines onto a small number of OS threads. Starting one costs about as much as a function call and some memory, so programs start tens of thousands of them.

Three facts decide how you write concurrent code:
- **`main` does not wait.** When `main` returns, the program exits and every goroutine dies, finished or not. You must **wait** explicitly, usually with a **`sync.WaitGroup`** (`Add`, `Done`, `Wait`) or by receiving from a channel.
- **Goroutines share memory.** Two goroutines that touch the same variable, where at least one **writes**, with no synchronization, have a **data race**. The result is undefined: lost updates, torn values and crashes that appear once a week.
- **Concurrency is not parallelism.** Concurrency is a way to **structure** a program as independent tasks. Parallelism is **running** them at the same moment on several cores. Go gives you the first and uses the second when cores are available (`GOMAXPROCS`, by default the number of CPU cores).

Go's guidance is: **do not communicate by sharing memory; share memory by communicating.** Prefer passing values between goroutines (channels, next lesson) over protecting shared variables, and use a mutex when sharing is simpler.

The main goroutine starts others with go, and the program ends when main returns, even if others still run.

```mermaid
flowchart TD
  M["main goroutine"] -->|"go worker()"| W1["goroutine 1"]
  M -->|"go worker()"| W2["goroutine 2"]
  W1 --> D["WaitGroup.Done"]
  W2 --> D
  D --> M2["main: wg.Wait returns, then exits"]
```

{{< part "code" "Start, wait, collect and detect a race" >}}

```go {output=auto race=true}
package main

import (
	"fmt"
	"sync"
	"time"
)

func main() {
	var wg sync.WaitGroup

	// Each goroutine writes only to its own slot, so there is no race.
	results := make([]int, 5)
	for i := range results {
		wg.Add(1)
		go func() {
			defer wg.Done()
			time.Sleep(time.Duration(5-i) * 10 * time.Millisecond) // later indexes finish first
			results[i] = i * i
		}()
	}
	wg.Wait()
	fmt.Println("results in index order, whatever the finishing order:", results)

	// A mutex protects a shared counter.
	var mu sync.Mutex
	counter := 0
	for range 1000 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			mu.Lock()
			counter++
			mu.Unlock()
		}()
	}
	wg.Wait()
	fmt.Println("1000 goroutines, protected counter:", counter)

	// Without wg.Wait, main would return before the goroutine runs.
	done := make(chan struct{})
	go func() {
		fmt.Println("a goroutine says hello")
		close(done)
	}()
	<-done
}
```

```text {filename="Output"}
results in index order, whatever the finishing order: [0 1 4 9 16]
1000 goroutines, protected counter: 1000
a goroutine says hello
```

The same counter without protection is a **data race**. Build or run with `-race`, and the detector reports it:

```go {expect=error race=true}
package main

import (
	"fmt"
	"sync"
)

func main() {
	var wg sync.WaitGroup
	counter := 0
	for range 2 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for range 1000 {
				counter++ // read, add, write: not atomic
			}
		}()
	}
	wg.Wait()
	fmt.Println(counter)
}
```

```text {filename="Output"}
2000
WARNING: DATA RACE
```

Read the results:
- All five goroutines ran at the same time. Their finishing order was reversed, and the result slice was still correct, because each goroutine wrote only to **its own index**.
- With the mutex, the counter is exactly `1000`. Each `Lock` and `Unlock` pair lets only one goroutine in at a time.
- The channel `done` made `main` wait until the goroutine had printed. `close` signals "finished" to everyone waiting.
- The race detector found the unprotected `counter++` and printed `WARNING: DATA RACE`, with the two goroutine stacks that touched the variable. The program itself printed `2000` this time, because the two short loops did not happen to collide. That is the danger: the bug is real, but the result depends on timing, and on a busy machine the program can print less than `2000`. Only the race detector reports the bug reliably.
- `for i := range results` with `go func() { ... i ... }()` is correct since Go 1.22, because each iteration has its own `i`.

{{< part "ops" "Goroutines in production" >}}

- **Every goroutine needs an owner and an exit.** Know who starts it, who waits for it, and what makes it stop (a closed channel, a canceled context). A goroutine blocked forever is a **leak**: it holds memory and never ends. Leaks show up as slowly growing `runtime.NumGoroutine()`.
- **Run tests with `go test -race`,** in CI always. The race detector finds races only in code paths that execute, so combine it with tests that exercise concurrency. It slows the program by roughly five to ten times, and uses more memory, so it is for tests and staging, not usually production.
- **Add before you start.** Call `wg.Add(1)` **before** `go func()`, never inside the goroutine, or `Wait` can run before the `Add`. Go 1.25 adds `wg.Go(func() { ... })`, which does both.
- **Do not start unbounded goroutines for unbounded input.** One goroutine per item is fine for 1,000 items and dangerous for 100 million. Use a worker pool or a semaphore (the patterns lesson).
- **Pass data in, do not capture shared variables.** Give each goroutine its own copy or its own slice index. Shared mutable captures are where races come from.
- **A panic in a goroutine kills the process.** Recover at the top of goroutines that run untrusted or complex work, and report the error.
- **`time.Sleep` is not synchronization.** Using it to "wait for the goroutine" works on your laptop and fails under load. Wait on a `WaitGroup` or a channel.
- **Do not rely on goroutine ordering.** The scheduler decides who runs. Code that needs an order must enforce it with channels or locks.

{{< part "impact" "What you can do now" >}}

- Start goroutines, wait for them with `WaitGroup` and channels, and collect results safely.
- Explain what a data race is, and find one with the race detector.
- Recognize leaks, and describe who owns each goroutine and how it ends.

{{< callout type="exercise" title="Exercise: Parallel squares with a total" >}}
Write `squares(numbers []int) ([]int, int)` that computes the square of each number in its **own goroutine**, returns the squares **in input order**, and also returns their sum, without any data race. Use a `WaitGroup` and write each result to its own index. Verify with the race detector on.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true race=true}
package main

import (
	"fmt"
	"slices"
	"sync"
)

func squares(numbers []int) ([]int, int) {
	results := make([]int, len(numbers))
	var wg sync.WaitGroup
	for i, n := range numbers {
		wg.Add(1)
		go func() {
			defer wg.Done()
			results[i] = n * n
		}()
	}
	wg.Wait()
	total := 0
	for _, value := range results {
		total += value
	}
	return results, total
}

func main() {
	got, total := squares([]int{1, 2, 3, 4})
	if !slices.Equal(got, []int{1, 4, 9, 16}) || total != 30 {
		panic(fmt.Sprint("squares = ", got, total))
	}
	empty, zero := squares(nil)
	if len(empty) != 0 || zero != 0 {
		panic("empty input")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="gor1" q="What happens to running goroutines when main returns?" options="They are stopped and the program exits|They keep running in the background|They finish first, then the program exits" answer="0" explain="The program ends when main returns, and all other goroutines end with it. Use a WaitGroup or a channel to wait for work to finish." >}}

**Further reading**

- [A Tour of Go: Goroutines](https://go.dev/tour/concurrency/1)
- [Go Blog: Data Race Detector](https://go.dev/doc/articles/race_detector)
- [Go Blog: Concurrency is not parallelism](https://go.dev/blog/waza-talk)
