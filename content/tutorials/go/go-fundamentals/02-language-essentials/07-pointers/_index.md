---
title: "Pointers"
linkTitle: "Pointers"
description: "Understand pointers in Go: the & and * operators, nil pointers, pointers to structs, when to pass by pointer, and why there is no pointer arithmetic."
weight: 7
---

{{< part "concept" "A pointer is the address of a value" >}}

Every variable lives at an **address** in memory. A **pointer** is a value that holds such an address, and its type is `*T` ("pointer to T").
- **`&x`** takes the address of `x`. The result has type `*T`.
- **`*p`** follows the pointer to read or write the value it points to. This is called **dereferencing**.
- The zero value of a pointer is **`nil`**: it points to nothing. Dereferencing `nil` is a **runtime panic**.
- **`new(T)`** allocates a zero value of `T` and returns a pointer to it. `&T{...}` does the same with a literal, and is more common.
- For pointers to structs, **`p.Field`** is shorthand for `(*p).Field`.
- Go has **no pointer arithmetic**, so you cannot step through memory by accident. It is safe to return a pointer to a local variable: the compiler moves the value to the heap, and the garbage collector frees it later.

Go always **passes by value**: a function receives a **copy** of each argument. Copying a pointer copies the address, so both copies reach the same data. That is how a function modifies its caller's variable. Slices, maps and channels already contain pointers internally, so you rarely take their address.

Use a pointer when: the function must **modify** the value, the value is **large** (copying costs more than sharing), the value must not be copied (a mutex), or you need to express **"absent"** with `nil`.

A pointer holds the address of a value, so a function that receives it can change the original.

```mermaid
flowchart LR
  P["p (pointer)"] -->|"holds the address of"| X["x = 42"]
  P -->|"*p = 7 changes"| X
  F["func(p *int)"] -.->|"gets a copy of the address"| P
```

{{< part "code" "Addresses, modification and nil" >}}

```go {output=auto}
package main

import "fmt"

type Counter struct{ Value int }

func incrementCopy(c Counter)     { c.Value++ }
func incrementShared(c *Counter)  { c.Value++ }
func swap(a, b *int)              { *a, *b = *b, *a }
func zeroSlice(values []int)      { values[0] = 0 }
func appendTo(values []int) []int { return append(values, 99) }

func newCounter() *Counter {
	local := Counter{Value: 10}
	return &local // safe: the value moves to the heap
}

func describe(age *int) string {
	if age == nil {
		return "age unknown"
	}
	return fmt.Sprint("age ", *age)
}

func main() {
	x := 5
	p := &x
	*p = 6
	fmt.Println("x through the pointer:", x, "| same address:", p == &x, "| type:", fmt.Sprintf("%T", p))

	a, b := 1, 2
	swap(&a, &b)
	fmt.Println("swapped:", a, b)

	c := Counter{}
	incrementCopy(c)
	fmt.Println("copy:", c.Value)
	incrementShared(&c)
	fmt.Println("pointer:", c.Value)

	pc := &c
	pc.Value += 10 // same as (*pc).Value
	fmt.Println("through a struct pointer:", c.Value, newCounter().Value)

	numbers := []int{1, 2, 3}
	zeroSlice(numbers)
	grown := appendTo(numbers)
	fmt.Println("slice elements are shared:", numbers, "| the append result must be used:", grown)

	age := 30
	fmt.Println(describe(&age), "|", describe(nil))

	n := new(int)
	fmt.Println("new(int) holds the zero value:", *n)

	var nothing *Counter
	fmt.Println("nil pointer:", nothing == nil)
}
```

```text {filename="Output"}
x through the pointer: 6 | same address: true | type: *int
swapped: 2 1
copy: 0
pointer: 1
through a struct pointer: 11 10
slice elements are shared: [0 2 3] | the append result must be used: [0 2 3 99]
age 30 | age unknown
new(int) holds the zero value: 0
nil pointer: true
```

Following a nil pointer is a runtime panic:

```go {expect=error}
package main

import "fmt"

type User struct{ Name string }

func main() {
	var user *User
	fmt.Println(user.Name)
}
```

```text {filename="Output"}
panic: runtime error: invalid memory address or nil pointer dereference
```

Read the results:
- Writing `*p = 6` changed `x`, because `p` holds the address of `x`.
- `incrementCopy` modified a copy, so `c` did not change. `incrementShared` received the address, so it did. Methods with pointer receivers use the same mechanism.
- `newCounter` returns the address of a local variable, and it is valid after the function returns.
- The slice's **elements** changed through a copy of the slice header, because both headers point to the same array. The length did not change for the caller, so the appended `99` is visible only in `grown`.
- A pointer expresses an optional value: `describe(nil)` is "unknown", and `describe(&age)` is a value, even when the age is `0`.
- Dereferencing a nil pointer stopped the program with a panic. The message names the problem.

{{< part "ops" "Pointers in practice" >}}

- **Check for `nil` before you dereference** pointers that come from outside: function results, struct fields, JSON decoding and map lookups of pointer values. A nil-pointer panic in a request handler is a classic production incident.
- **Do not return a nil pointer inside an interface.** A function returning `error` that returns a typed nil pointer produces a non-nil `error`. The interfaces lesson shows this trap. Return the plain `nil` literal.
- **Prefer values for small, immutable data.** Copying a small struct is cheap, and it removes sharing bugs. Pointers add garbage collector work, because the objects live on the heap.
- **Use pointer fields for optional JSON and database values.** `*int` distinguishes missing from zero. The standard `database/sql` package has `sql.NullInt64` for the same reason.
- **Do not take the address of the loop variable of a range loop in old code.** Before Go 1.22 all iterations shared one variable, so `&item` pointed to the same place each time. With `go 1.22` or later in `go.mod`, each iteration has its own variable.
- **A pointer is not a reference to a variable you can reassign from far away.** Hidden shared state makes programs hard to understand, so keep the number of mutating functions small and visible.
- **`go build -gcflags=-m` shows escape analysis.** It prints which values moved to the heap. Use it when you measure allocation problems, and not as a style rule.
- **Do not use pointers to interfaces or to slices of structs for speed.** `*[]int` and `*io.Reader` are almost always wrong. Slices and interfaces are already small headers.

{{< part "impact" "What you can do now" >}}

- Use `&`, `*`, `new` and `nil` correctly, and read pointer code.
- Decide between passing a value and passing a pointer, and explain why.
- Avoid nil-pointer panics with explicit checks.

{{< callout type="exercise" title="Exercise: A linked stack" >}}
Write a stack that uses a linked list of nodes (`type node struct { value int; next *node }`) and a `Stack` with `Push(value int)`, `Pop() (int, bool)` (the boolean is `false` when empty), `Peek() (int, bool)` and `Len() int`. The zero value of `Stack` must be an empty stack that is ready to use. Also write `intOrDefault(p *int, fallback int) int`. Check LIFO order, the empty cases, and the optional integer.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import "fmt"

type node struct {
	value int
	next  *node
}

type Stack struct {
	top  *node
	size int
}

func (s *Stack) Push(value int) {
	s.top = &node{value: value, next: s.top}
	s.size++
}

func (s *Stack) Pop() (int, bool) {
	if s.top == nil {
		return 0, false
	}
	value := s.top.value
	s.top = s.top.next
	s.size--
	return value, true
}

func (s *Stack) Peek() (int, bool) {
	if s.top == nil {
		return 0, false
	}
	return s.top.value, true
}

func (s *Stack) Len() int { return s.size }

func intOrDefault(p *int, fallback int) int {
	if p == nil {
		return fallback
	}
	return *p
}

func main() {
	var stack Stack // the zero value is ready to use
	if _, ok := stack.Pop(); ok {
		panic("pop on empty stack")
	}
	for _, v := range []int{1, 2, 3} {
		stack.Push(v)
	}
	if v, ok := stack.Peek(); !ok || v != 3 || stack.Len() != 3 {
		panic("peek")
	}
	for _, want := range []int{3, 2, 1} {
		if got, ok := stack.Pop(); !ok || got != want {
			panic(fmt.Sprintf("pop = %d %v, want %d", got, ok, want))
		}
	}
	if stack.Len() != 0 {
		panic("stack should be empty")
	}
	zero := 0
	if intOrDefault(nil, 7) != 7 || intOrDefault(&zero, 7) != 0 {
		panic("intOrDefault")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="ptr1" q="What happens when you dereference a nil pointer?" options="The program panics at run time|It returns the zero value|The compiler rejects it" answer="0" explain="A nil pointer points to nothing. Reading or writing through it triggers a runtime panic, unless a recover handles it." >}}

**Further reading**

- [A Tour of Go: Pointers](https://go.dev/tour/moretypes/1)
- [Go FAQ: When are function parameters passed by value](https://go.dev/doc/faq#pass_by_value)
- [Go Blog: Using Go's escape analysis](https://go.dev/doc/gc-guide)
