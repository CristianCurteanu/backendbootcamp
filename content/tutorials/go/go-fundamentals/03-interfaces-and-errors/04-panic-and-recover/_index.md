---
title: "Panic and Recover"
linkTitle: "Panic and Recover"
description: "Know when Go panics, how deferred functions and recover turn a panic into an error at a boundary, and why a panic in a goroutine takes down the whole program."
weight: 4
---

{{< part "concept" "For the impossible, not for the expected" >}}

**`panic`** stops the normal flow of a function. Deferred functions run as the stack **unwinds**, up to the top of the goroutine, and if nothing stops it, the program prints the panic message and a stack trace and exits with status 2.

Panics come from two places:
- **The runtime**: index out of range, nil pointer dereference, integer division by zero, writing to a nil map, a failed type assertion.
- **Your code**, with `panic(value)`, for situations that **should never happen**: a broken invariant, an impossible switch case, a missing required value at startup.

Ordinary failures (bad input, missing files, network errors) use **errors**, not panics.

**`recover()`** returns the panic value and stops the unwinding. It only works **inside a deferred function**. The right place for it is a **boundary**: the top of a request handler, a worker goroutine or a plugin call, where you convert the panic into an error or a 500 response and keep the program alive.

Two facts to remember:
- A panic **does not cross goroutines**. A panic in a goroutine that has no `recover` of its own **terminates the whole process**.
- A few failures are not panics but **fatal errors** that cannot be recovered, such as a concurrent map write and running out of memory.

A panic unwinds the stack running deferred calls, and recover in a deferred call stops it.

```mermaid
flowchart TD
  P["panic(value)"] --> U["Unwind: run deferred calls"] --> Q{"deferred call used recover()?"}
  Q -->|yes| OK["Panic stops, function returns normally"]
  Q -->|no| CR["Crash: goroutine stack trace, exit code 2"]
```

{{< part "code" "Recover at a boundary" >}}

### Turn a panic into an error

A deferred function calls recover and returns the panic as an ordinary error.

```go {output=auto}
package main

import (
	"errors"
	"fmt"
	"runtime"
)

// safely runs work and converts a panic into an error.
func safely(work func()) (err error) {
	defer func() {
		if r := recover(); r != nil {
			switch value := r.(type) {
			case runtime.Error:
				err = fmt.Errorf("runtime error recovered: %w", value)
			case error:
				err = fmt.Errorf("panic with an error: %w", value)
			default:
				err = fmt.Errorf("panic: %v", value)
			}
		}
	}()
	work()
	return nil
}

func mustPositive(n int) int {
	if n <= 0 {
		panic(fmt.Sprintf("mustPositive called with %d", n)) // a programmer error
	}
	return n
}

```

### Trigger panics and recover from them

Runtime errors and explicit panics are recovered, and the deferred calls still run during the unwind.

```go {cont=true}
func main() {
	fmt.Println(safely(func() { fmt.Println("fine") }))

	fmt.Println(safely(func() {
		var items []int
		_ = items[3]
	}))

	fmt.Println(safely(func() {
		var user *struct{ Name string }
		_ = user.Name
	}))

	fmt.Println(safely(func() { mustPositive(-1) }))

	sentinel := errors.New("custom failure")
	err := safely(func() { panic(sentinel) })
	fmt.Println(err, "| wraps the original:", errors.Is(err, sentinel))

	divisor := 0
	err = safely(func() { fmt.Println(10 / divisor) })
	var runtimeErr runtime.Error
	fmt.Println(err, "| is a runtime.Error:", errors.As(err, &runtimeErr))

	steps := []string{}
	func() {
		defer func() { steps = append(steps, "deferred ran during the panic") }()
		defer func() { _ = recover() }()
		panic("stop")
	}()
	fmt.Println(steps)
}
```

```text {filename="Output"}
fine
<nil>
runtime error recovered: runtime error: index out of range [3] with length 0
runtime error recovered: runtime error: invalid memory address or nil pointer dereference
panic: mustPositive called with -1
panic with an error: custom failure | wraps the original: true
runtime error recovered: runtime error: integer divide by zero | is a runtime.Error: true
[deferred ran during the panic]
```

A panic in a goroutine ends the **whole program**, even when `main` has a `recover`:

```go {expect=error}
package main

import (
	"fmt"
	"time"
)

func main() {
	defer func() {
		if r := recover(); r != nil {
			fmt.Println("main recovered:", r)
		}
	}()
	go func() {
		panic("boom in a goroutine")
	}()
	time.Sleep(200 * time.Millisecond)
	fmt.Println("never reached")
}
```

```text {filename="Output"}
panic: boom in a goroutine
```

Read the results:
- `safely` returned `nil` for normal work and an error for every kind of panic. The named result `err` is what the deferred function sets.
- Runtime panics carry the type `runtime.Error`, which you can detect with `errors.As`, and a panic with an error value keeps the error in the chain.
- The deferred function that recovers is a normal function, and the other deferred calls still ran during the panic.
- The goroutine panic was **not** recovered by `main`. The program crashed with exit status 2 and printed `panic: boom in a goroutine`, and `never reached` is never printed.

{{< part "ops" "Panics in production" >}}

- **Do not use panics for control flow or for expected errors.** Callers cannot see a panic in the signature, and it skips the normal error handling. The exception is a documented `Must...` helper used at startup, such as `regexp.MustCompile` on a constant pattern.
- **Recover at the edges of work units.** `net/http` recovers a panic in a handler for you (it logs the stack and closes the connection), but your own goroutines, workers and background jobs need their own `recover`.
- **Every goroutine you start needs a plan for panics.** Either the function cannot panic (it is small and checks its inputs), or it recovers and reports. A forgotten goroutine with an unchecked index is a way to crash the whole service.
- **Log the stack trace when you recover.** `runtime/debug.Stack()` returns it. A recovered panic that logs only `index out of range` is hard to fix.
- **Do not swallow panics.** After recovering, return an error, report to monitoring, and consider shutting down when the state may be corrupt. A silent `recover` hides bugs.
- **Do not recover and continue in a half-updated state.** If a panic left a lock held (without a deferred unlock) or a structure half modified, continuing can be worse than crashing. Always `defer mu.Unlock()`.
- **`log.Fatal` and `os.Exit` do not run deferred functions.** They end the program immediately. Use them only in `main`, after cleanup, and never in library code.
- **Let the process crash when a supervisor restarts it.** For true invariant violations, failing fast under a process manager or Kubernetes is often the safest recovery.

{{< part "impact" "What you can do now" >}}

- Tell apart errors, which are expected, from panics, which are programmer mistakes.
- Convert a panic to an error with `defer` and `recover` at a boundary.
- Protect goroutines, and explain why a panic in one can end the whole program.

{{< callout type="exercise" title="Exercise: A safe task runner" >}}
Write `runAll(tasks []func() error) []error` that runs each task in order and returns one result per task: the task's error, or an error built from its **panic**, or `nil` for success. A panicking task must not stop the later tasks. Check a mix of success, error, string panic and nil-map panic, and that the results stay in order.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"errors"
	"fmt"
)

func runOne(task func() error) (err error) {
	defer func() {
		if r := recover(); r != nil {
			err = fmt.Errorf("task panicked: %v", r)
		}
	}()
	return task()
}

func runAll(tasks []func() error) []error {
	results := make([]error, len(tasks))
	for i, task := range tasks {
		results[i] = runOne(task)
	}
	return results
}

func main() {
	failure := errors.New("plain failure")
	results := runAll([]func() error{
		func() error { return nil },
		func() error { return failure },
		func() error { panic("custom panic") },
		func() error {
			var m map[string]int
			m["x"] = 1
			return nil
		},
		func() error { return nil },
	})
	if len(results) != 5 {
		panic("one result per task")
	}
	if results[0] != nil || results[4] != nil {
		panic("successful tasks should give nil")
	}
	if !errors.Is(results[1], failure) {
		panic("the returned error should pass through")
	}
	if results[2] == nil || results[2].Error() != "task panicked: custom panic" {
		panic(fmt.Sprint("string panic: ", results[2]))
	}
	if results[3] == nil {
		panic("nil map write should become an error")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="pan1" q="Where must recover be called to stop a panic?" options="Inside a deferred function|Anywhere in the function that panicked|Only in main" answer="0" explain="recover only has an effect when it is called directly by a deferred function while the panic is unwinding the stack." >}}

**Further reading**

- [Go Blog: Defer, Panic, and Recover](https://go.dev/blog/defer-panic-and-recover)
- [Effective Go: Recover](https://go.dev/doc/effective_go#recover)
- [Package runtime: Error](https://pkg.go.dev/runtime#Error)
