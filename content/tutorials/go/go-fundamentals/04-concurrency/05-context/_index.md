---
title: "Context"
linkTitle: "Context"
description: "Carry cancellation, deadlines and request-scoped values through a call tree with context.Context, and write functions that stop when their context ends."
weight: 5
---

{{< part "concept" "One signal to stop everything" >}}

When a user closes a browser tab, or a request exceeds its time limit, the work done for that request should **stop**: the database query, the calls to other services and the goroutines that were started. **`context.Context`** is Go's standard way to carry that signal through a program.
- A context has a **`Done()` channel** that is closed when the context ends, and an **`Err()`** that says why: `context.Canceled` or `context.DeadlineExceeded`.
- You create contexts from a parent: `context.Background()` is the root, used in `main`, tests and top-level work. **`WithCancel`** gives a `cancel` function. **`WithTimeout`** and **`WithDeadline`** cancel automatically. **`WithValue`** attaches a request-scoped value.
- Contexts form a **tree**: canceling a parent cancels all its children, and canceling a child does not affect the parent.
- You **must call the `cancel` function** of every `WithCancel`, `WithTimeout` and `WithDeadline`, usually with `defer cancel()`. It releases timers and children.
- **`WithCancelCause`** and `context.Cause(ctx)` let you record **why** a context was canceled.

The conventions are strict, and the standard library relies on them: a function that can block or take a long time takes **`ctx context.Context` as its first parameter**, and it returns when `ctx.Done()` fires. Do **not** store a context in a struct, and do not pass `nil`.

Cancelling a parent context cancels every child, so a whole tree of work stops together.

```mermaid
flowchart TD
  R["context.Background"] --> T["WithTimeout: request context"]
  T --> A["WithCancel: database query"]
  T --> B["HTTP call to an upstream"]
  T -->|"deadline or cancel()"| X["ctx.Done() closes in all children"]
```

{{< part "code" "Cancel, time out, record a cause, and carry a value" >}}

### Helpers that respect cancellation

A function that waits or works takes a context and returns early when it is cancelled.

```go {output=auto race=true}
package main

import (
	"context"
	"errors"
	"fmt"
	"time"
)

// sleep waits for d, but returns early with the context's error.
func sleep(ctx context.Context, d time.Duration) error {
	timer := time.NewTimer(d)
	defer timer.Stop()
	select {
	case <-timer.C:
		return nil
	case <-ctx.Done():
		return ctx.Err()
	}
}

func worker(ctx context.Context, report chan<- string) {
	for ticks := 0; ; ticks++ {
		if err := sleep(ctx, 5*time.Millisecond); err != nil {
			report <- "worker stopped: " + err.Error()
			return
		}
	}
}

type requestIDKey struct{} // an unexported type avoids collisions between packages

func withRequestID(ctx context.Context, id string) context.Context {
	return context.WithValue(ctx, requestIDKey{}, id)
}

func requestID(ctx context.Context) string {
	id, _ := ctx.Value(requestIDKey{}).(string)
	return id
}

```

### Timeouts, cancellation and causes

A context can end by deadline, by cancel, or with a recorded cause, and children end with their parent.

```go {cont=true}
func main() {
	ctx, cancel := context.WithCancel(context.Background())
	report := make(chan string)
	go worker(ctx, report)
	time.Sleep(20 * time.Millisecond)
	cancel()
	fmt.Println(<-report)

	timeoutCtx, cancelTimeout := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer cancelTimeout()
	err := sleep(timeoutCtx, time.Second)
	fmt.Println("error:", err, "| is DeadlineExceeded:", errors.Is(err, context.DeadlineExceeded))
	_, hasDeadline := timeoutCtx.Deadline()
	fmt.Println("the context reports its deadline:", hasDeadline)

	parent, cancelParent := context.WithCancel(context.Background())
	child, cancelChild := context.WithTimeout(parent, time.Hour)
	defer cancelChild()
	cancelParent()
	<-child.Done()
	fmt.Println("canceling the parent canceled the child:", child.Err())

	solo, cancelSolo := context.WithCancel(context.Background())
	grandchild, cancelGrandchild := context.WithCancel(solo)
	cancelGrandchild()
	fmt.Println("canceling a child leaves the parent running:", solo.Err() == nil, "| child:", grandchild.Err())
	cancelSolo()

	causeCtx, cancelCause := context.WithCancelCause(context.Background())
	cancelCause(errors.New("the client disconnected"))
	fmt.Println("Err:", causeCtx.Err(), "| Cause:", context.Cause(causeCtx))

```

### Values and expired contexts

This continues inside the function above. Request-scoped values travel in the context, and an already expired context fails fast.

```go {cont=true}
	valueCtx := withRequestID(context.Background(), "req-42")
	fmt.Println("request id:", requestID(valueCtx), "| missing id:", requestID(context.Background()) == "")

	// An already expired context fails fast.
	expired, cancelExpired := context.WithTimeout(context.Background(), -time.Second)
	defer cancelExpired()
	fmt.Println("expired context:", sleep(expired, time.Second))
}
```

```text {filename="Output"}
worker stopped: context canceled
error: context deadline exceeded | is DeadlineExceeded: true
the context reports its deadline: true
canceling the parent canceled the child: context canceled
canceling a child leaves the parent running: true | child: context canceled
Err: context canceled | Cause: the client disconnected
request id: req-42 | missing id: true
expired context: context deadline exceeded
```

Read the results:
- `cancel()` closed `Done()`, and the worker noticed within one tick, reported `context canceled` and returned.
- The timeout produced `context deadline exceeded`, and `errors.Is` matches it. `Deadline()` reports the time limit.
- Cancellation flows **down** the tree: the parent's cancel ended the child, but a child's cancel left the parent untouched.
- `context.Cause` returned the reason that was given to the cancel function, while `Err()` still returned the standard `context canceled`.
- A value is read with a **typed key** (`requestIDKey{}`) that no other package can create, so keys cannot collide.

{{< part "ops" "Using context in services" >}}

- **Put `ctx` first and pass it everywhere.** Pass it to database calls (`QueryContext`), HTTP requests (`http.NewRequestWithContext`) and your own goroutines. A function that ignores its context cannot be canceled.
- **Always defer `cancel()`.** Forgetting it leaks a timer and a goroutine until the timeout fires, and `go vet` reports the common cases (`lostcancel`).
- **Derive timeouts from the request.** An HTTP handler gets `r.Context()`, which is canceled when the client disconnects or the server shuts down. Add per-call limits on top with `WithTimeout`, so that each dependency has its own budget inside the overall deadline.
- **Use `WithValue` only for request-scoped data** that crosses API boundaries: a request ID, an authenticated user, a trace ID. Do not use it to pass optional parameters or dependencies. Values are untyped and invisible in function signatures.
- **Do not store contexts in structs.** A context belongs to one call. Store it only in short-lived structs that represent one operation (such as an `http.Request`).
- **Check `ctx.Err()` in long loops,** or `select` on `ctx.Done()` in blocking calls. A CPU loop that never looks at the context cannot be stopped.
- **Do not cancel work that must finish.** For cleanup that has to run after cancellation, such as writing a final audit record, use `context.WithoutCancel(ctx)` (Go 1.21) with its own timeout.
- **Return `ctx.Err()` (or wrap it with `%w`) when you stop early.** Callers use `errors.Is(err, context.Canceled)` to tell a canceled request from a real failure, and should not log it as an error.

{{< part "impact" "What you can do now" >}}

- Create cancelable and time-limited contexts, and always release them with `defer cancel()`.
- Write blocking functions that return promptly when their context ends.
- Carry request-scoped values safely, and know what not to put in a context.

{{< callout type="exercise" title="Exercise: A retry helper that respects its context" >}}
Write `retry(ctx context.Context, attempts int, delay time.Duration, fn func(context.Context) error) error`. It calls `fn` up to `attempts` times, **waiting `delay` between attempts**, and returns `nil` at the first success. After the last failed attempt it returns an error that wraps the last error and mentions the number of attempts. When the context ends during a wait, or before an attempt, it returns the context's error (wrapped) **at once**. Check success on the third try, exhaustion, and cancellation.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true race=true}
package main

import (
	"context"
	"errors"
	"fmt"
	"strings"
	"time"
)

func retry(ctx context.Context, attempts int, delay time.Duration, fn func(context.Context) error) error {
	var last error
	for attempt := 1; attempt <= attempts; attempt++ {
		if err := ctx.Err(); err != nil {
			return fmt.Errorf("retry stopped before attempt %d: %w", attempt, err)
		}
		if last = fn(ctx); last == nil {
			return nil
		}
		if attempt == attempts {
			break
		}
		timer := time.NewTimer(delay)
		select {
		case <-timer.C:
		case <-ctx.Done():
			timer.Stop()
			return fmt.Errorf("retry stopped while waiting: %w", ctx.Err())
		}
	}
	return fmt.Errorf("giving up after %d attempts: %w", attempts, last)
}

func main() {
	calls := 0
	err := retry(context.Background(), 5, time.Millisecond, func(context.Context) error {
		calls++
		if calls < 3 {
			return errors.New("not yet")
		}
		return nil
	})
	if err != nil || calls != 3 {
		panic(fmt.Sprint("success case: ", err, calls))
	}

	boom := errors.New("boom")
	err = retry(context.Background(), 3, time.Millisecond, func(context.Context) error { return boom })
	if !errors.Is(err, boom) || !strings.Contains(err.Error(), "after 3 attempts") {
		panic(fmt.Sprint("exhaustion: ", err))
	}

	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Millisecond)
	defer cancel()
	start := time.Now()
	err = retry(ctx, 100, time.Second, func(context.Context) error { return boom })
	if !errors.Is(err, context.DeadlineExceeded) || time.Since(start) > 500*time.Millisecond {
		panic(fmt.Sprint("cancellation: ", err, time.Since(start)))
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="ctx1" q="Why must you call the cancel function returned by context.WithTimeout?" options="It releases the timer and resources even when the work finishes early|It starts the timeout|It is optional and only used for logging" answer="0" explain="Calling cancel stops the timer and frees the context's resources as soon as the work is done, instead of waiting for the timeout to fire." >}}

**Further reading**

- [Package context](https://pkg.go.dev/context)
- [Go Blog: Go Concurrency Patterns: Context](https://go.dev/blog/context)
- [Go Blog: Contexts and structs](https://go.dev/blog/context-and-structs)
