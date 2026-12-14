---
title: "Channels"
linkTitle: "Channels"
description: "Communicate between goroutines with channels: unbuffered and buffered, close and range, directional types, deadlocks and nil channels."
weight: 2
---

{{< part "concept" "Typed pipes between goroutines" >}}

A **channel** carries values of one type from one goroutine to another: `make(chan int)`. You send with `ch <- value` and receive with `value := <-ch`. A channel is also a **synchronization point**, which is its second purpose.
- **Unbuffered** (`make(chan T)`): a send **blocks until another goroutine receives**, and a receive blocks until someone sends. Both sides meet. This guarantees that the receiver has the value when the sender continues.
- **Buffered** (`make(chan T, n)`): a send blocks only when the buffer is **full**, and a receive blocks only when it is **empty**. It decouples the speed of producers and consumers, up to `n` values.
- **`close(ch)`** says "no more values will be sent". Receivers still get the values already in the buffer, then the **zero value** with `ok == false`. `for value := range ch` reads until the channel is closed. **Only the sender closes**, and sending on a closed channel **panics**.
- **Direction types** document and enforce intent: `chan<- int` can only send, `<-chan int` can only receive. A function that returns `<-chan int` hands out a read-only stream.
- A **nil channel** blocks forever on send and receive. That is a feature in `select`, and a bug elsewhere.
- If every goroutine is blocked, the runtime stops the program with **`fatal error: all goroutines are asleep - deadlock!`**.

An unbuffered channel makes sender and receiver meet, and a buffered channel lets the sender run ahead until the buffer is full.

```mermaid
flowchart LR
  S["Sender goroutine"] -->|"ch <- v (blocks until received)"| CH(("channel")) -->|"v := <-ch"| R["Receiver goroutine"]
```

{{< part "code" "Pass values, close, range, and a pipeline" >}}

### Generate and square: a pipeline

Channels connect goroutines, and a function that returns a receive-only channel makes a stage in a pipeline.

```go {output=auto race=true}
package main

import (
	"fmt"
	"sync"
)

func generate(numbers ...int) <-chan int {
	out := make(chan int)
	go func() {
		defer close(out) // the sender closes
		for _, n := range numbers {
			out <- n
		}
	}()
	return out
}

func square(in <-chan int) <-chan int {
	out := make(chan int)
	go func() {
		defer close(out)
		for n := range in {
			out <- n * n
		}
	}()
	return out
}

```

### Buffered channels and range

A buffered channel lets the sender run ahead, and range reads until the channel is closed.

```go {cont=true}
func main() {
	ping := make(chan string) // unbuffered: send and receive meet
	go func() { ping <- "ping" }()
	fmt.Println("received:", <-ping)

	buffered := make(chan int, 3)
	buffered <- 1
	buffered <- 2
	fmt.Println("buffered len and cap:", len(buffered), cap(buffered))
	close(buffered)
	for v := range buffered {
		fmt.Print("drained ", v, "; ")
	}
	value, ok := <-buffered
	fmt.Println("| after close:", value, ok)

	var squares []int
	for result := range square(generate(1, 2, 3, 4)) {
		squares = append(squares, result)
	}
	fmt.Println("pipeline:", squares)

```

### Fan-in with a WaitGroup, and a done channel

This continues inside the function above. Several senders share one channel, a WaitGroup closes it when all are finished, and a closed done channel broadcasts a stop.

```go {cont=true}
	// Many senders, one receiver; a WaitGroup closes the channel when all senders are done.
	results := make(chan string)
	var wg sync.WaitGroup
	for _, name := range []string{"a", "b", "c"} {
		wg.Add(1)
		go func() {
			defer wg.Done()
			results <- "worker " + name
		}()
	}
	go func() {
		wg.Wait()
		close(results)
	}()
	count := 0
	for range results {
		count++
	}
	fmt.Println("results received:", count)

	done := make(chan struct{})
	go func() {
		defer close(done)
	}()
	<-done
	_, open := <-done
	fmt.Println("a closed channel never blocks, open =", open)
}
```

```text {filename="Output"}
received: ping
buffered len and cap: 2 3
drained 1; drained 2; | after close: 0 false
pipeline: [1 4 9 16]
results received: 3
a closed channel never blocks, open = false
```

If every goroutine is waiting, the runtime detects it:

```go {expect=error}
package main

import "fmt"

func main() {
	ch := make(chan int)
	ch <- 1 // nobody will ever receive
	fmt.Println("unreachable")
}
```

```text {filename="Output"}
fatal error: all goroutines are asleep - deadlock!
```

Read the results:
- The unbuffered send in the goroutine completed when `main` received the value.
- The buffer held two values without a receiver. `close` kept them readable, and after they were drained, receiving returned `0` and `false`.
- In the pipeline, each stage is a goroutine that reads from one channel and writes to the next, and each stage closes its output, so `range` ends cleanly.
- The `WaitGroup` plus a small goroutine that calls `close` after `Wait` is the standard way to close a channel that has **several senders**. No sender may close it alone.
- A closed channel returns immediately, which makes `close(done)` a broadcast to any number of waiting goroutines.
- The last program stopped with `fatal error: all goroutines are asleep - deadlock!` instead of hanging.

{{< part "ops" "Channels in real programs" >}}

- **The sender closes, never the receiver.** Closing twice or sending after close panics. With several senders, close from a coordinator after they all finish.
- **Close only when receivers need to know.** A channel that is never closed is garbage collected when unused. Closing is for signaling the end of a stream to `range` loops.
- **Prefer unbuffered or small buffers.** A big buffer hides a slow consumer until memory runs out. A buffer of 1 is useful for "don't block the sender when nobody is listening" signals.
- **Always give a blocked send or receive a way out.** A goroutine that sends to a channel with no reader blocks forever, which is a leak. Select on a `done` channel or a context (the next lessons).
- **Use directional channel types in function signatures.** They turn mistakes (a consumer that sends) into compile errors.
- **Do not use channels where a mutex is simpler.** A cache or a counter with a lock is clearer than a goroutine that owns it and answers requests on channels.
- **Do not copy a "done" signal through a value.** `chan struct{}` is the idiomatic signal. The empty struct carries no data and uses no memory.
- **Deadlock detection is only for the whole program.** In a server with other goroutines running, a stuck pair of goroutines is not reported. Use timeouts, and look at goroutine dumps (`kill -SIGQUIT`, or pprof) to find them.

{{< part "impact" "What you can do now" >}}

- Send and receive on unbuffered and buffered channels, and close them correctly.
- Build a pipeline of goroutines connected by directional channels.
- Recognize deadlocks, nil-channel blocking and the rules of closing.

{{< callout type="exercise" title="Exercise: A fan-in with ordered closing" >}}
Write `merge(inputs ...<-chan int) <-chan int` that reads from **all** input channels concurrently and sends every value to one output channel. The output must close **after all inputs have closed**, and no value may be lost. Check with three inputs of different lengths that the sorted output equals all the values, and that merging zero channels gives a closed channel.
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

func merge(inputs ...<-chan int) <-chan int {
	out := make(chan int)
	var wg sync.WaitGroup
	for _, in := range inputs {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for value := range in {
				out <- value
			}
		}()
	}
	go func() {
		wg.Wait()
		close(out)
	}()
	return out
}

func source(values ...int) <-chan int {
	ch := make(chan int)
	go func() {
		defer close(ch)
		for _, v := range values {
			ch <- v
		}
	}()
	return ch
}

func main() {
	var got []int
	for v := range merge(source(1, 2, 3), source(10), source(), source(20, 30)) {
		got = append(got, v)
	}
	slices.Sort(got)
	if !slices.Equal(got, []int{1, 2, 3, 10, 20, 30}) {
		panic(fmt.Sprint("merged = ", got))
	}
	if _, open := <-merge(); open {
		panic("merging nothing should give a closed channel")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="ch1" q="What does a send on an unbuffered channel do?" options="It blocks until another goroutine receives the value|It stores the value and continues|It panics when there is no receiver" answer="0" explain="An unbuffered channel has no storage, so the sender and the receiver must meet. The send completes when a receive takes the value." >}}

**Further reading**

- [A Tour of Go: Channels](https://go.dev/tour/concurrency/2)
- [Go Blog: Share Memory By Communicating](https://go.dev/blog/codelab-share)
- [Go Spec: Channel types](https://go.dev/ref/spec#Channel_types)
