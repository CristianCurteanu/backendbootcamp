---
title: "Control Flow"
linkTitle: "Control Flow"
description: "Make decisions and repeat work with if, for and switch, the only loop keyword in Go, range over values, labeled breaks, and per-iteration loop variables."
weight: 1
---

{{< part "concept" "Few keywords, several forms" >}}

Go has **three** control structures, and each has more than one form.

**`if`** has no parentheses around the condition, and the braces are required. It can start with a **short statement** whose variables live only inside the `if` and its `else` branches:
`if value, err := parse(text); err != nil { ... }`. This is the standard shape of error handling.

**`for`** is the **only loop**. There is no `while`:
- `for i := 0; i < 10; i++ { }` the classic three-part loop,
- `for condition { }` what other languages call `while`,
- `for { }` an infinite loop, left with `break` or `return`,
- `for index, value := range collection { }` iterates over a **slice, array, string, map, channel, integer or function iterator**. Since Go 1.22, `for i := range 5` counts from 0 to 4.

**`switch`** picks the first matching case and **does not fall through**: there is no `break` at the end of a case. A case can list several values, a `switch` with no expression is a clean chain of conditions, and `fallthrough` exists for the rare case you want it.

`break` and `continue` apply to the innermost loop, unless you give a **label** to say which loop. Since Go 1.22 each iteration of a `for` loop has its **own copy** of the loop variable, so closures created in the loop capture the value of their own iteration.

{{< part "code" "if, for, switch and labels" >}}

### The three forms of the for loop

A helper that uses switch, then the classic loop, the condition-only loop and range over an integer.

```go {output=auto}
package main

import (
	"fmt"
	"strconv"
)

func describe(n int) string {
	switch {
	case n < 0:
		return "negative"
	case n == 0:
		return "zero"
	case n%2 == 0:
		return "even"
	default:
		return "odd"
	}
}

func main() {
	if value, err := strconv.Atoi("42"); err == nil {
		fmt.Println("parsed", value)
	}
	if _, err := strconv.Atoi("4x2"); err != nil {
		fmt.Println("error:", err)
	}

	for i := 0; i < 3; i++ {
		fmt.Print("i=", i, " ")
	}
	fmt.Println()

	n := 1
	for n < 100 {
		n *= 3
	}
	fmt.Println("first power of 3 above 100:", n)

	for i := range 3 {
		fmt.Print("range int ", i, "; ")
	}
	fmt.Println()

```

### Range, switch and labels

This continues inside the function above. Range over a string and a slice, then switch with and without a tag, and a labeled break out of nested loops.

```go {cont=true}
	for position, letter := range "héy" {
		fmt.Printf("%d:%c ", position, letter)
	}
	fmt.Println()

	for _, n := range []int{-4, 0, 7, 10} {
		fmt.Print(n, " is ", describe(n), "; ")
	}
	fmt.Println()

	switch day := 6; day {
	case 6, 7:
		fmt.Println("weekend")
	case 1, 2, 3, 4, 5:
		fmt.Println("weekday")
	}

outer:
	for row := 1; row <= 3; row++ {
		for col := 1; col <= 3; col++ {
			if col == 3 {
				continue outer
			}
			if row == 3 {
				break outer
			}
			fmt.Printf("(%d,%d) ", row, col)
		}
	}
	fmt.Println()

```

### A new variable for each iteration

This continues inside the function above. Since Go 1.22 each loop iteration has its own copy of the loop variable, which matters for closures.

```go {cont=true}
	var printers []func()
	for i := 0; i < 3; i++ {
		printers = append(printers, func() { fmt.Print("closure sees ", i, "; ") })
	}
	for _, print := range printers {
		print()
	}
	fmt.Println()
}
```

```text {filename="Output"}
parsed 42
error: strconv.Atoi: parsing "4x2": invalid syntax
i=0 i=1 i=2 
first power of 3 above 100: 243
range int 0; range int 1; range int 2; 
0:h 1:é 3:y 
-4 is negative; 0 is zero; 7 is odd; 10 is even; 
weekend
(1,1) (1,2) (2,1) (2,2) 
closure sees 0; closure sees 1; closure sees 2; 
```

A condition must be a real boolean. Go does not treat numbers as true or false:

```go {expect=error}
package main

import "fmt"

func main() {
	count := 1
	if count {
		fmt.Println("has items")
	}
}
```

```text {filename="Output"}
./main.go:7:5: non-boolean condition in if statement
```

Read the results:
- The variables `value` and `err` exist only inside the `if`. Outside it, the names are free again.
- `range` over a string yields **byte positions and runes**: `é` takes two bytes, so the next letter is at position 3, not 2. The strings lesson explains this.
- `switch` with no expression ran the cases top to bottom and stopped at the first match, and the `day` switch listed several values per case.
- `continue outer` skipped to the next row, and `break outer` left both loops at row 3. Without the label, `break` would have ended only the inner loop.
- Each closure remembers **its own** `i` (`0`, `1`, `2`). Before Go 1.22, all three would have shared one variable and printed the final value. The behavior depends on the `go` line in `go.mod`, which is `go 1.23` or later in these examples.

{{< part "ops" "Writing loops that hold up" >}}

- **Return early to keep the happy path unindented.** `if err != nil { return err }` followed by the main logic reads better than a nested `else`. Go style avoids `else` after a `return`.
- **Use `range` over an index loop when you do not need the index**, and `for i := range n` when you only count. Fewer indexes means fewer off-by-one mistakes.
- **Know what `range` copies.** In `for _, item := range items`, `item` is a **copy** of the element. Changing it does not change the slice. For large structs or when you need to modify elements, use the index: `items[i].Count++`.
- **Do not modify a map or slice in a way that confuses the loop.** Deleting from a map during `range` is allowed. Appending to the slice you are ranging over does not extend the loop, because the range expression is evaluated once.
- **Check your `go.mod` version.** Per-iteration loop variables need `go 1.22` or later. A project whose `go.mod` says `go 1.21` keeps the old behavior, and closures or goroutines started in a loop can all see the last value.
- **Keep `switch` for several values or conditions,** and prefer a map lookup when you map a value to another value in many cases.
- **Avoid `goto`, and use labels sparingly.** A labeled `break` is the clean way to leave nested loops. If you need many labels, extract a function and `return`.
- **An infinite `for {}` needs an exit.** In services, a loop must also watch for cancellation (`ctx.Done()`), or it never stops. The concurrency module returns to this.

{{< part "impact" "What you can do now" >}}

- Write conditions with short statements, loops in all four forms, and switches without fall-through.
- Use labels to leave nested loops, and know what a closure sees in a loop.
- Read and write the `if err != nil` pattern that structures most Go code.

{{< callout type="exercise" title="Exercise: FizzBuzz and a countdown" >}}
Write `fizzBuzz(n int) string` returning `"FizzBuzz"` for multiples of 15, `"Fizz"` for multiples of 3, `"Buzz"` for multiples of 5, and the number as text otherwise (`strconv.Itoa`). Write `firstMultiple(of, above int) int` using a `for` loop: the smallest multiple of `of` that is greater than `above`. Check `fizzBuzz` for 1, 3, 5, 15 and 14, and `firstMultiple(7, 50) == 56`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"fmt"
	"strconv"
)

func fizzBuzz(n int) string {
	switch {
	case n%15 == 0:
		return "FizzBuzz"
	case n%3 == 0:
		return "Fizz"
	case n%5 == 0:
		return "Buzz"
	default:
		return strconv.Itoa(n)
	}
}

func firstMultiple(of, above int) int {
	multiple := of
	for multiple <= above {
		multiple += of
	}
	return multiple
}

func main() {
	want := map[int]string{1: "1", 3: "Fizz", 5: "Buzz", 15: "FizzBuzz", 14: "14"}
	for n, expected := range want {
		if got := fizzBuzz(n); got != expected {
			panic(fmt.Sprintf("fizzBuzz(%d) = %q, want %q", n, got, expected))
		}
	}
	if got := firstMultiple(7, 50); got != 56 {
		panic(fmt.Sprintf("firstMultiple = %d", got))
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="cf1" q="Which loop keyword does Go provide?" options="Only for|for and while|for, while and do" answer="0" explain="Go has a single loop keyword, for, in several forms: the classic three-part loop, a condition-only loop, an infinite loop and range." >}}

**Further reading**

- [A Tour of Go: Flow control](https://go.dev/tour/flowcontrol/1)
- [Go Spec: For statements](https://go.dev/ref/spec#For_statements)
- [Go 1.22 release notes: loop variables](https://go.dev/doc/go1.22#language)
