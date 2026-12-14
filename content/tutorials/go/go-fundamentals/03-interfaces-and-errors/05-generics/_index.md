---
title: "Generics"
linkTitle: "Generics"
description: "Write type-safe reusable code with type parameters and constraints: generic functions and types, comparable, cmp.Ordered, and when not to use generics."
weight: 5
---

{{< part "concept" "One function, many types" >}}

Before Go 1.18, a function that worked for several types needed an `any` argument and type assertions, or a copy per type. **Generics** let you write the code once, with a **type parameter** in square brackets: `func Map[T, U any](items []T, f func(T) U) []U`.
- A **type parameter** has a **constraint**: the set of types it accepts. `any` accepts every type. **`comparable`** accepts types that support `==` (needed for map keys). **`cmp.Ordered`** accepts types with `<` and `>`: numbers and strings.
- You can write your own constraint as an interface with a **type set**: `type Number interface { ~int | ~int64 | ~float64 }`. The `~` includes types whose underlying type is `int`, such as `type Celsius int`.
- The compiler usually **infers** the type arguments from the call: `Map(names, strings.ToUpper)`.
- You can also write **generic types**: `type Stack[T any] struct { items []T }`. Methods use the type parameters of the receiver, but a method **cannot declare its own** type parameters.
- Generics are **checked at compile time**, so a wrong type is a compile error, not a runtime panic.

Use generics for **containers** and **algorithms** that do not depend on the element type: slices, maps, sets, caches, `Map` and `Filter`. Do not use them when an interface already expresses the behavior, or when you only have one type today.

{{< part "code" "Functions, constraints and generic containers" >}}

### A numeric constraint and generic functions

Type parameters let one function work for many types, and a constraint says which operations are allowed.

```go {output=auto}
package main

import (
	"cmp"
	"fmt"
	"slices"
	"strings"
)

type Number interface {
	~int | ~int64 | ~float64
}

func Sum[T Number](values []T) T {
	var total T
	for _, v := range values {
		total += v
	}
	return total
}

func Map[T, U any](items []T, f func(T) U) []U {
	result := make([]U, 0, len(items))
	for _, item := range items {
		result = append(result, f(item))
	}
	return result
}

func Filter[T any](items []T, keep func(T) bool) []T {
	var result []T
	for _, item := range items {
		if keep(item) {
			result = append(result, item)
		}
	}
	return result
}

func Reduce[T, A any](items []T, initial A, f func(A, T) A) A {
	accumulator := initial
	for _, item := range items {
		accumulator = f(accumulator, item)
	}
	return accumulator
}

```

### Ordered values and map keys

The cmp.Ordered constraint allows comparison, and comparable allows use as a map key.

```go {cont=true}
func MaxOf[T cmp.Ordered](first T, rest ...T) T {
	best := first
	for _, v := range rest {
		if v > best {
			best = v
		}
	}
	return best
}

func Keys[K comparable, V any](m map[K]V) []K {
	keys := make([]K, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	return keys
}

```

### A generic stack, and the main function

A generic type holds values of any one type, and main calls everything with inferred type arguments.

```go {cont=true}
// Stack is a generic container.
type Stack[T any] struct{ items []T }

func (s *Stack[T]) Push(item T) { s.items = append(s.items, item) }

func (s *Stack[T]) Pop() (T, bool) {
	var zero T
	if len(s.items) == 0 {
		return zero, false
	}
	last := s.items[len(s.items)-1]
	s.items = s.items[:len(s.items)-1]
	return last, true
}

type Celsius float64

func main() {
	fmt.Println(Sum([]int{1, 2, 3}), Sum([]float64{1.5, 2.5}), Sum([]Celsius{20, 1.5}))

	names := []string{"ada", "grace", "linus"}
	fmt.Println(Map(names, strings.ToUpper), Map(names, func(s string) int { return len(s) }))
	fmt.Println(Filter([]int{1, 2, 3, 4, 5, 6}, func(n int) bool { return n%2 == 0 }))
	fmt.Println(Reduce([]int{1, 2, 3, 4}, "", func(acc string, n int) string { return acc + fmt.Sprint(n) }))

	fmt.Println(MaxOf(3, 9, 4), MaxOf("pear", "apple"), MaxOf(2.5))
	keys := Keys(map[string]int{"b": 1, "a": 2})
	slices.Sort(keys)
	fmt.Println(keys)

	var numbers Stack[int]
	numbers.Push(1)
	numbers.Push(2)
	top, _ := numbers.Pop()
	fmt.Println("popped:", top)
	var empty Stack[string]
	value, ok := empty.Pop()
	fmt.Printf("empty pop: %q %v\n", value, ok)
}
```

```text {filename="Output"}
6 4 21.5
[ADA GRACE LINUS] [3 5 5]
[2 4 6]
1234
9 pear 2.5
[a b]
popped: 2
empty pop: "" false
```

The compiler enforces the constraint:

```go {expect=error}
package main

import "fmt"

type Number interface {
	~int | ~float64
}

func Sum[T Number](values []T) T {
	var total T
	for _, v := range values {
		total += v
	}
	return total
}

func main() {
	fmt.Println(Sum([]string{"a", "b"}))
}
```

```text {filename="Output"}
./main.go:18:17: string does not satisfy Number (string missing in ~int | ~float64)
```

Read the results:
- `Sum` worked for `int`, `float64` and the named type `Celsius`, because of the `~` in the constraint. The compiler inferred `T` each time.
- `Map` has two type parameters, so it converted strings to upper case and strings to integers with the same code.
- `MaxOf` accepts numbers and strings through `cmp.Ordered`, and the call with one argument works because the rest are variadic.
- `Stack[T]` is a real type for each element type. The pop on an empty stack returned the zero value and `false`.
- The compile error says that `string` is not in the type set of `Number`. The mistake is caught before the program runs.

{{< part "ops" "Using generics well" >}}

- **Start with concrete code, then generalize.** Write the function for `int`, and make it generic when a second type needs it. Generics designed in advance often get the wrong abstraction.
- **Prefer the standard library.** `slices`, `maps` and `cmp` already have `Sort`, `Contains`, `Index`, `Keys`, `Clone` and `Compare`. Do not write your own `Map` and `Filter` unless a loop is clearly less readable.
- **Use interfaces for behavior and generics for data structure.** If the body of the function calls a method on its argument, an interface is usually simpler. If the body stores or moves values without caring what they are, use a type parameter.
- **Do not constrain more than you need.** `T any` with a comparison function is more flexible than `T cmp.Ordered` when callers sort by their own rule.
- **A generic `Stack[T]` is not free to design.** Zero values (`var zero T`), comparisons and copies behave per type. Test with several types, including pointers and structs.
- **Method type parameters do not exist.** `func (s *Stack[T]) Map[U any](...)` is a compile error. Use a top-level generic function: `Map(stack, f)`.
- **Compile times and binary size grow a little** with many instantiations of large generic code. It is rarely a concern.
- **Readability counts.** A signature with four type parameters and nested constraints is hard to read. If the type signature needs a comment, consider simpler code.

{{< part "impact" "What you can do now" >}}

- Write generic functions and types with the right constraint.
- Use `comparable`, `cmp.Ordered` and your own type-set constraints.
- Decide when generics help, and when a plain interface or a concrete type is better.

{{< callout type="exercise" title="Exercise: A generic cache" >}}
Write `Cache[K comparable, V any]` with `NewCache[K, V](capacity int)`, `Set(key K, value V)`, `Get(key K) (V, bool)` and `Len() int`. It keeps at most `capacity` entries, and when it is full, `Set` of a new key **evicts the oldest inserted key** (first in, first out). Setting an existing key updates the value without changing its position. Also write `FirstWhere[T any](items []T, match func(T) bool) (T, bool)`. Check eviction, updates and both generic functions with different types.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import "fmt"

type Cache[K comparable, V any] struct {
	capacity int
	values   map[K]V
	order    []K
}

func NewCache[K comparable, V any](capacity int) *Cache[K, V] {
	return &Cache[K, V]{capacity: capacity, values: make(map[K]V)}
}

func (c *Cache[K, V]) Set(key K, value V) {
	if _, exists := c.values[key]; exists {
		c.values[key] = value
		return
	}
	if c.capacity <= 0 {
		return
	}
	if len(c.values) >= c.capacity {
		oldest := c.order[0]
		c.order = c.order[1:]
		delete(c.values, oldest)
	}
	c.values[key] = value
	c.order = append(c.order, key)
}

func (c *Cache[K, V]) Get(key K) (V, bool) {
	value, ok := c.values[key]
	return value, ok
}

func (c *Cache[K, V]) Len() int { return len(c.values) }

func FirstWhere[T any](items []T, match func(T) bool) (T, bool) {
	for _, item := range items {
		if match(item) {
			return item, true
		}
	}
	var zero T
	return zero, false
}

func main() {
	cache := NewCache[string, int](2)
	cache.Set("a", 1)
	cache.Set("b", 2)
	cache.Set("a", 10) // update, not a new entry
	cache.Set("c", 3)  // evicts "a", the oldest inserted key
	if _, ok := cache.Get("a"); ok {
		panic("a should have been evicted")
	}
	if v, ok := cache.Get("b"); !ok || v != 2 {
		panic("b should remain")
	}
	if v, ok := cache.Get("c"); !ok || v != 3 || cache.Len() != 2 {
		panic("c should be present and the size should be 2")
	}

	type point struct{ x, y int }
	points := NewCache[point, string](1)
	points.Set(point{1, 2}, "first")
	if v, _ := points.Get(point{1, 2}); v != "first" {
		panic("struct keys work")
	}

	if v, ok := FirstWhere([]int{1, 4, 6}, func(n int) bool { return n%2 == 0 }); !ok || v != 4 {
		panic("FirstWhere ints")
	}
	if v, ok := FirstWhere([]string{"x"}, func(s string) bool { return s == "y" }); ok || v != "" {
		panic("FirstWhere missing")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="gen1" q="What does the ~ in ~int" options="~float64 mean in a constraint?|It also accepts named types whose underlying type is int or float64|It excludes int and float64|It allows pointers to numbers" answer="0" explain="The tilde means all types with that underlying type, so a named type such as type Celsius float64 satisfies the constraint." >}}

**Further reading**

- [Go Tutorial: Getting started with generics](https://go.dev/doc/tutorial/generics)
- [Go Blog: An Introduction To Generics](https://go.dev/blog/intro-generics)
- [Go Blog: When To Use Generics](https://go.dev/blog/when-generics)
