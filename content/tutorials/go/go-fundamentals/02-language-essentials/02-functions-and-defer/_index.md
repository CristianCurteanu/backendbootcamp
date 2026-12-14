---
title: "Functions and defer"
linkTitle: "Functions and defer"
description: "Write functions with multiple results, named results and variadic parameters, treat functions as values and closures, and use defer to clean up reliably."
weight: 2
---

{{< part "concept" "Functions are values, and they can return more than one" >}}

A Go function is declared with the types **after** the names: `func divide(a, b int) (int, error)`. Four features matter in daily work:
- **Multiple results.** A function can return several values. This is how Go reports errors: the last result is an `error`, and the caller checks it. There are no exceptions.
- **Named results** give the results names that act as variables. A bare `return` returns their current values. Use them for documentation and with `defer`, not to save typing in long functions.
- **Variadic parameters.** `func sum(nums ...int)` accepts any number of arguments, and inside the function `nums` is a slice. Pass an existing slice with `sum(values...)`.
- **First-class functions and closures.** A function is a value: you can store it in a variable, pass it and return it. A function literal **captures the variables** around it, which is how you build counters, middleware and callbacks.

**`defer`** schedules a call to run **when the surrounding function returns**, however it returns (normally, with an error, or by panic). Deferred calls run in **last-in, first-out** order, and their **arguments are evaluated at the `defer` statement**. Its main use is to pair acquisition with release right next to each other: open then `defer Close()`, lock then `defer Unlock()`.

Deferred calls run when the function returns, in last-in first-out order.

```mermaid
flowchart TD
  S["Function starts"] --> D1["defer A (queued)"] --> D2["defer B (queued)"] --> W["Rest of the function runs"] --> R["Function returns"]
  R --> RB["B runs first"] --> RA["A runs second"]
```

{{< part "code" "Results, closures and defer" >}}

### Multiple results, named results and variadics

Functions return several values, may name their results, and can accept any number of arguments.

```go {output=auto}
package main

import (
	"errors"
	"fmt"
	"strings"
)

func divide(a, b int) (int, error) {
	if b == 0 {
		return 0, errors.New("division by zero")
	}
	return a / b, nil
}

// minMax uses named results; a bare return sends them back.
func minMax(first int, rest ...int) (low, high int) {
	low, high = first, first
	for _, n := range rest {
		low = min(low, n)
		high = max(high, n)
	}
	return
}

```

### Closures and functions as values

A function can capture variables from where it was written, and can be passed to another function.

```go {cont=true}
func counter() func() int {
	count := 0
	return func() int {
		count++
		return count
	}
}

func apply(values []int, transform func(int) int) []int {
	result := make([]int, 0, len(values))
	for _, v := range values {
		result = append(result, transform(v))
	}
	return result
}

func order() (log string) {
	var steps []string
	defer func() { log = strings.Join(steps, ",") }() // runs last, and can change the named result
	for i := 1; i <= 3; i++ {
		defer func() { steps = append(steps, fmt.Sprint("deferred", i)) }()
	}
	steps = append(steps, "body")
	return "ignored"
}

```

### Defer, and the main function that calls everything

Deferred calls run in last-in first-out order, and their arguments are evaluated at the moment of the defer.

```go {cont=true}
func deferArguments() {
	x := 1
	defer fmt.Println("deferred print saw x =", x) // arguments are evaluated now
	x = 2
	fmt.Println("function body sees x =", x)
}

func main() {
	if result, err := divide(7, 2); err == nil {
		fmt.Println("7 / 2 =", result)
	}
	if _, err := divide(1, 0); err != nil {
		fmt.Println("error:", err)
	}

	fmt.Println(minMax(5))
	fmt.Println(minMax(5, 9, -2, 7))
	numbers := []int{4, 8}
	fmt.Println(minMax(numbers[0], numbers[1:]...))

	next := counter()
	other := counter()
	fmt.Println("counters:", next(), next(), next(), other())

	double := func(n int) int { return n * 2 }
	fmt.Println("apply:", apply([]int{1, 2, 3}, double))

	fmt.Println("defer order:", order())
	deferArguments()
}
```

```text {filename="Output"}
7 / 2 = 3
error: division by zero
5 5
-2 9
4 8
counters: 1 2 3 1
apply: [2 4 6]
defer order: body,deferred3,deferred2,deferred1
function body sees x = 2
deferred print saw x = 1
```

The compiler checks argument counts and types at every call:

```go {expect=error}
package main

import "fmt"

func divide(a, b int) int {
	return a / b
}

func main() {
	fmt.Println(divide(10))
}
```

```text {filename="Output"}
./main.go:10:21: not enough arguments in call to divide
```

Read the results:
- `divide` returns a value and an error. The caller handles the error right where it happens.
- `minMax(5)` has no extra arguments, so the variadic slice is empty. `numbers[1:]...` passes a slice as the variadic arguments.
- Each call of `counter` creates its **own** `count`, which the returned closure keeps alive. `next` and `other` do not interfere.
- Deferred calls ran after the body, **in reverse order**: `deferred3`, `deferred2`, `deferred1`, and then the first deferred function joined them. That function **replaced the named result**, so `"ignored"` never reached the caller.
- In `deferArguments`, the deferred `Println` printed `1`, the value of `x` when `defer` ran, not `2`.

{{< part "ops" "Functions in real code" >}}

- **Defer cleanup immediately after acquiring.** `f, err := os.Open(name); if err != nil { return err }; defer f.Close()`. The release is next to the acquisition, so you cannot forget it on one of the return paths.
- **Do not defer inside a long loop.** Deferred calls run when the **function** returns, not at the end of each iteration. Opening 10,000 files in a loop with `defer f.Close()` keeps them all open. Move the loop body into a function.
- **Check the error of a deferred `Close` for writes.** For a file you wrote, `Close` can report a failed flush. Use a named result to return it: `defer func() { if cerr := f.Close(); err == nil { err = cerr } }()`.
- **Keep functions small and with few parameters.** More than three or four parameters usually means a struct or functional options (a later lesson) is clearer.
- **Return errors, do not hide them.** A function that can fail must say so in its signature. Returning `(value, error)` and ignoring the error with `_` needs a good reason.
- **Prefer unnamed results unless they document something.** `func Split(s string) (before, after string)` explains two strings of the same type. Naked returns in long functions hide what is returned.
- **Closures capture variables, not values.** A closure that outlives its function keeps the captured variables alive, and sees later changes. Two closures that capture the same variable share it.
- **Functions are the unit of testing and reuse.** A function that takes its dependencies as parameters, including other functions, can be tested without the real thing.

{{< part "impact" "What you can do now" >}}

- Declare functions with multiple results and variadic parameters, and call them correctly.
- Create closures, and pass functions as arguments.
- Use `defer` for cleanup, and predict its order and the values it sees.

{{< callout type="exercise" title="Exercise: Variadic sum, a stateful function and defer order" >}}
Write `sum(numbers ...int) int`, write `makeAccumulator() func(int) int` that returns the **running total** each time it is called, and write `process(log *[]string)`, which appends `"start"`, defers appending `"cleanup A"`, then defers appending `"cleanup B"`, then appends `"end"`. Check that the log is `start, end, cleanup B, cleanup A`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"fmt"
	"slices"
)

func sum(numbers ...int) int {
	total := 0
	for _, n := range numbers {
		total += n
	}
	return total
}

func makeAccumulator() func(int) int {
	total := 0
	return func(n int) int {
		total += n
		return total
	}
}

func process(log *[]string) {
	*log = append(*log, "start")
	defer func() { *log = append(*log, "cleanup A") }()
	defer func() { *log = append(*log, "cleanup B") }()
	*log = append(*log, "end")
}

func main() {
	if sum() != 0 || sum(1, 2, 3) != 6 || sum([]int{4, 5}...) != 9 {
		panic("sum is wrong")
	}
	acc := makeAccumulator()
	acc(10)
	acc(5)
	if got := acc(-3); got != 12 {
		panic(fmt.Sprint("accumulator = ", got))
	}
	var log []string
	process(&log)
	if !slices.Equal(log, []string{"start", "end", "cleanup B", "cleanup A"}) {
		panic(fmt.Sprint("log = ", log))
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="fn1" q="In what order do deferred calls in one function run?" options="Last in, first out|First in, first out|In parallel" answer="0" explain="Deferred calls are pushed onto a stack and run in reverse order when the function returns, so the last defer statement runs first." >}}

**Further reading**

- [A Tour of Go: Functions](https://go.dev/tour/basics/4)
- [Go Blog: Defer, Panic, and Recover](https://go.dev/blog/defer-panic-and-recover)
- [Effective Go: Functions](https://go.dev/doc/effective_go#functions)
