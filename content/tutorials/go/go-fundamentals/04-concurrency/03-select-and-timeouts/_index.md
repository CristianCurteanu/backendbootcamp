---
title: "Select and Timeouts"
linkTitle: "Select and Timeouts"
description: "Wait on several channels with select, add timeouts and tickers, make non-blocking attempts with default, and stop goroutines cleanly with a done channel."
weight: 3
---

{{< part "concept" "Choosing between events" >}}

**`select`** is a `switch` for channel operations. It waits until **one of its cases can proceed**, runs that case, and continues. If several are ready, it picks one **at random**. This is how a goroutine reacts to whichever event comes first: a result, a timeout, a cancellation, a new message.
- A **`default`** case runs immediately when no other case is ready, which makes the operation **non-blocking**.
- **`time.After(d)`** returns a channel that receives after `d`. It is the shortest way to add a **timeout** to a wait.
- A **`time.Timer`** is a single delayed event that you can `Stop` or `Reset`. A **`time.Ticker`** sends repeatedly at an interval, and must be **stopped** with `Stop`.
- A **done channel** (`chan struct{}`) that is **closed** to signal "stop" can be waited on by any number of goroutines in a `select`.
- A **nil channel** in a `select` is never ready. Setting a channel variable to `nil` disables that case, which is a useful trick when merging streams.

The pattern at the heart of reliable concurrent programs is a loop with a `select` that watches for work **and** for a stop signal.

select waits for the first ready case, and time.After turns waiting into a timeout.

```mermaid
flowchart TD
  S["select"] --> C1{"result ready?"}
  S --> C2{"timer fired?"}
  C1 -->|"first"| R["Use the result"]
  C2 -->|"first"| T["Give up: timeout error"]
```

{{< part "code" "Timeouts, non-blocking operations, a ticker and cancellation" >}}

### A call that can time out

A slow call runs in a goroutine, and select waits for its result or for a timer, whichever comes first.

```go {output=auto race=true}
package main

import (
	"errors"
	"fmt"
	"time"
)

var ErrTimeout = errors.New("timed out")

func slowCall(delay time.Duration) <-chan string {
	ch := make(chan string, 1) // buffered, so the goroutine can finish even if nobody receives
	go func() {
		time.Sleep(delay)
		ch <- "answer"
	}()
	return ch
}

func callWithTimeout(delay, limit time.Duration) (string, error) {
	select {
	case result := <-slowCall(delay):
		return result, nil
	case <-time.After(limit):
		return "", ErrTimeout
	}
}

```

### Receive from several channels

A select with a default case never blocks, and a select without one waits for the first ready channel.

```go {cont=true}
func main() {
	result, err := callWithTimeout(10*time.Millisecond, time.Second)
	fmt.Printf("fast call: result=%q err=%v\n", result, err)
	result, err = callWithTimeout(time.Second, 20*time.Millisecond)
	fmt.Printf("slow call: result=%q err=%v\n", result, err)

	messages := make(chan string, 1)
	select {
	case m := <-messages:
		fmt.Println("got", m)
	default:
		fmt.Println("nothing ready, did not block")
	}
	messages <- "hello"
	select {
	case m := <-messages:
		fmt.Println("got", m)
	default:
		fmt.Println("nothing ready")
	}
	select {
	case messages <- "one":
		fmt.Println("sent without blocking")
	default:
		fmt.Println("buffer full")
	}
	select {
	case messages <- "two":
		fmt.Println("sent")
	default:
		fmt.Println("buffer full, skipped the send")
	}

```

### Stop a goroutine with a done channel

This continues inside the function above. Closing a channel tells every waiting goroutine to stop.

```go {cont=true}
	done := make(chan struct{})
	ticks := make(chan int)
	stopped := make(chan struct{})
	go func() {
		defer close(stopped)
		ticker := time.NewTicker(5 * time.Millisecond)
		defer ticker.Stop()
		count := 0
		for {
			select {
			case <-ticker.C:
				count++
			case <-done:
				ticks <- count
				return
			}
		}
	}()
	time.Sleep(60 * time.Millisecond)
	close(done)
	fmt.Println("the ticker ticked at least three times:", <-ticks >= 3)
	<-stopped
	fmt.Println("the goroutine stopped cleanly")

```

### Timers and nil channels

This continues inside the function above. A stopped timer should be released, and a nil channel is never ready, which disables a case.

```go {cont=true}
	timer := time.NewTimer(time.Hour)
	fmt.Println("timer stopped before firing:", timer.Stop())

	var noInput chan int // nil: never ready
	select {
	case <-noInput:
		fmt.Println("impossible")
	case <-time.After(10 * time.Millisecond):
		fmt.Println("a nil channel is never selected")
	}
}
```

```text {filename="Output"}
fast call: result="answer" err=<nil>
slow call: result="" err=timed out
nothing ready, did not block
got hello
sent without blocking
buffer full, skipped the send
the ticker ticked at least three times: true
the goroutine stopped cleanly
timer stopped before firing: true
a nil channel is never selected
```

Read the results:
- The first call finished before its 1 s limit and returned the answer. The second took 1 s, so the `time.After` case won after 20 ms and returned `ErrTimeout`.
- `slowCall` uses a **buffered** channel of size 1. When the caller gives up, the goroutine can still send and exit, instead of blocking forever, which would be a leak.
- `default` made the receive and the send non-blocking: the first `select` found nothing, and the last found the buffer full.
- The ticker goroutine counted ticks until `done` was closed, reported the count and stopped. `defer ticker.Stop()` released the ticker.
- The timer, stopped before it fired, returned `true`. A nil channel was never chosen, so the timeout case ran.

{{< part "ops" "Timeouts and cancellation" >}}

- **Every wait on the outside world needs a timeout.** Calls to networks, databases and other services hang when the other side hangs. Put a deadline on them with `context.WithTimeout` (next lesson), which is the more general tool than `time.After`.
- **Know the cost of `time.After` in loops.** Each call creates a timer. Before Go 1.23 an unfired timer was not garbage collected until it fired, so calling `time.After` in a hot loop leaked memory. From Go 1.23 unreferenced timers are collected, but reusing a `time.Timer` with `Reset` is still better in a hot path.
- **Always stop tickers.** `defer ticker.Stop()` in the goroutine that created it.
- **Select is random among ready cases.** Do not rely on the order of cases for priority. If a stop signal must win, check it first in a separate non-blocking `select` before doing work.
- **Make results channels buffered when the receiver may leave.** Otherwise the sender goroutine blocks forever after a timeout. A buffer of one is enough for a single result.
- **Do not use `time.Sleep` in a select loop to poll.** Use a ticker, or better, a channel that signals the event.
- **Avoid busy loops.** `for { select { default: } }` spins a core at 100 percent. Remove the `default` so that the goroutine sleeps until something happens.
- **Test timing code with generous margins,** or inject a clock. Tests that depend on 10 ms precision are flaky on busy CI machines.

{{< part "impact" "What you can do now" >}}

- Use `select` to wait for the first of several events, with or without blocking.
- Add timeouts, tickers and cancellation to goroutines without leaks.
- Disable `select` cases with nil channels, and avoid busy loops.

{{< callout type="exercise" title="Exercise: First result wins" >}}
Write `firstResult(timeout time.Duration, tasks ...func() string) (string, error)` that starts every task in its own goroutine, returns the **first** result, and returns an error containing `timeout` when none finishes in time. The result channel must be **buffered** so slow tasks do not leak. Check a fast task beating a slow one, and a timeout case.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true race=true}
package main

import (
	"errors"
	"fmt"
	"time"
)

func firstResult(timeout time.Duration, tasks ...func() string) (string, error) {
	if len(tasks) == 0 {
		return "", errors.New("no tasks")
	}
	results := make(chan string, len(tasks)) // buffered: late tasks can finish and exit
	for _, task := range tasks {
		go func() { results <- task() }()
	}
	select {
	case result := <-results:
		return result, nil
	case <-time.After(timeout):
		return "", fmt.Errorf("no result before the timeout of %v", timeout)
	}
}

func main() {
	slow := func() string { time.Sleep(500 * time.Millisecond); return "slow" }
	fast := func() string { time.Sleep(10 * time.Millisecond); return "fast" }

	if got, err := firstResult(time.Second, slow, fast); err != nil || got != "fast" {
		panic(fmt.Sprint("first result = ", got, err))
	}
	if _, err := firstResult(30*time.Millisecond, slow); err == nil {
		panic("expected a timeout")
	}
	if _, err := firstResult(time.Second); err == nil {
		panic("expected an error for no tasks")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="sel1" q="Which select case runs when several cases are ready at the same time?" options="One of them, chosen at random|The first one in the source code|All of them" answer="0" explain="When more than one case can proceed, select picks one pseudo-randomly. Do not rely on case order for priority." >}}

**Further reading**

- [A Tour of Go: Select](https://go.dev/tour/concurrency/5)
- [Package time: Timer and Ticker](https://pkg.go.dev/time#Timer)
- [Go Concurrency Patterns: Pipelines and cancellation](https://go.dev/blog/pipelines)
