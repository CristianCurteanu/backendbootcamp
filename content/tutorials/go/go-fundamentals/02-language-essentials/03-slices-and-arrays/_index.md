---
title: "Slices and Arrays"
linkTitle: "Slices and Arrays"
description: "Work with Go's main list type, the slice: length and capacity, append, shared backing arrays, copy, nil and empty slices, and the slices package."
weight: 3
---

{{< part "concept" "An array is a value, a slice is a window" >}}

An **array** has a **fixed length that is part of its type**: `[3]int` and `[4]int` are different types. Arrays are values, so assigning or passing one **copies** it. They are rare in application code.

A **slice**, written `[]int`, is what you use for lists. A slice value is a small **header** with three fields: a **pointer** to an element of an underlying array, a **length** (`len`, the elements you can see) and a **capacity** (`cap`, the elements available from the pointer to the end of the array).

Consequences:
- Slicing, `s[1:3]`, **does not copy**. It makes a new header that points into the **same array**. Writing through one slice changes the other.
- **`append(s, x)`** adds an element. If there is spare capacity, it writes into the existing array. If not, it **allocates a bigger array**, copies the elements and returns a slice that points to the new array. Always use the result: `s = append(s, x)`.
- **`make([]int, length, capacity)`** creates a slice. `copy(dst, src)` copies elements into an independent slice.
- A **nil slice** (`var s []int`) and an **empty slice** (`[]int{}`) both have length 0, and `append`, `range` and `len` work on both. They differ only when compared with `nil` and when encoded as JSON (`null` and `[]`).

The standard package **`slices`** (Go 1.21) provides `Sort`, `Contains`, `Index`, `Reverse`, `Max`, `Insert`, `Delete`, `Equal`, `BinarySearch` and more.

A slice is a small header that points into a backing array, so slices can share memory.

```mermaid
flowchart LR
  S1["slice a: ptr, len 3, cap 5"] --> ARR["Backing array: 1 2 3 4 5"]
  S2["slice b = a[1:3]: ptr, len 2, cap 4"] --> ARR
```

{{< part "code" "Length, capacity, sharing and the slices package" >}}

```go {output=auto}
package main

import (
	"fmt"
	"slices"
)

func main() {
	var s []int
	fmt.Println("nil slice:", s == nil, len(s), cap(s))
	for i := 1; i <= 5; i++ {
		s = append(s, i*10)
		fmt.Printf("len=%d cap=%d | ", len(s), cap(s))
	}
	fmt.Println()

	a := []int{1, 2, 3, 4, 5}
	b := a[1:3]
	fmt.Println("b:", b, "len", len(b), "cap", cap(b))
	b[0] = 99
	fmt.Println("writing through b changed a:", a)
	b = append(b, 100)
	fmt.Println("append reused the spare capacity and overwrote a[3]:", a)

	c := a[1:3:3] // the third index limits the capacity
	c = append(c, 7)
	fmt.Println("with a capped capacity, append copies; a is unchanged:", a, "| c:", c)

	original := []int{1, 2, 3}
	independent := make([]int, len(original))
	copy(independent, original)
	independent[0] = -1
	fmt.Println("copy is independent:", original, independent)

	grid := make([][]string, 2)
	for row := range grid {
		grid[row] = []string{"-", "-"}
	}
	grid[1][0] = "x"
	fmt.Println("2D slice:", grid)

	numbers := []int{5, 2, 8, 1}
	slices.Sort(numbers)
	index, found := slices.BinarySearch(numbers, 5)
	fmt.Println("sorted:", numbers, "| found 5:", found, "at", index)
	fmt.Println("contains 8:", slices.Contains(numbers, 8), "| max:", slices.Max(numbers))
	numbers = slices.Delete(numbers, 1, 3)
	fmt.Println("after deleting indexes 1 and 2:", numbers)
	numbers = slices.Insert(numbers, 1, 3, 4)
	slices.Reverse(numbers)
	fmt.Println("after insert and reverse:", numbers)

	array := [3]int{1, 2, 3}
	arrayCopy := array
	arrayCopy[0] = 100
	fmt.Println("arrays are copied:", array, arrayCopy)
}
```

```text {filename="Output"}
nil slice: true 0 0
len=1 cap=4 | len=2 cap=4 | len=3 cap=4 | len=4 cap=4 | len=5 cap=8 | 
b: [2 3] len 2 cap 4
writing through b changed a: [1 99 3 4 5]
append reused the spare capacity and overwrote a[3]: [1 99 3 100 5]
with a capped capacity, append copies; a is unchanged: [1 99 3 100 5] | c: [99 3 7]
copy is independent: [1 2 3] [-1 2 3]
2D slice: [[- -] [x -]]
sorted: [1 2 5 8] | found 5: true at 2
contains 8: true | max: 8
after deleting indexes 1 and 2: [1 8]
after insert and reverse: [8 4 3 1]
arrays are copied: [1 2 3] [100 2 3]
```

Indexing past the length is a **runtime panic**, not undefined behavior:

```go {expect=error}
package main

import "fmt"

func main() {
	items := []int{1, 2, 3}
	index := 5
	fmt.Println(items[index])
}
```

```text {filename="Output"}
panic: runtime error: index out of range [5] with length 3
```

Read the results:
- The capacity grows in **steps**, not by one: with Go 1.25 the first append reserved room for four elements, and the fifth element moved the data to a new array with room for eight. The exact numbers are an implementation detail that differs between Go versions, so never depend on them. Rely only on `cap(s) >= len(s)`.
- `b` shares the array of `a`. Writing `b[0]` changed `a[1]`, and appending to `b` used the spare capacity and **overwrote `a[3]`**. This is the most common slice surprise.
- Capping the capacity with `a[1:3:3]` forces `append` to copy, so `a` stays unchanged.
- `copy` makes independent data. `slices.Delete` and `slices.Insert` return the changed slice, so assign the result.
- Arrays are copied on assignment, and slices are not.

{{< part "ops" "Slices in services" >}}

- **Pre-allocate when you know the size.** `make([]Item, 0, len(input))` avoids repeated growth and copying. It is one of the cheapest speedups.
- **Do not keep a small slice of a huge array alive.** `data[:10]` keeps the whole array in memory. Copy what you need (`slices.Clone`) when you hold on to a small piece of large data, such as a header taken from a big buffer.
- **Clip or copy before you hand a slice to other code** that may append to it. Returning `items[:n:n]` or a copy prevents the shared-array bug between two owners.
- **Clear references when you remove elements.** Deleting from the middle of a slice of **pointers** leaves the old pointers in the unused tail, which keeps the objects alive. `slices.Delete` clears the removed tail in Go 1.22 and later.
- **Return empty results as nil or empty consistently.** JSON encodes `nil` as `null` and an empty slice as `[]`. API clients usually expect `[]`, so initialize with `[]Item{}` when it matters.
- **Never mutate a slice while other goroutines read it.** Slices are not safe for concurrent writes. The concurrency module shows how to protect shared data.
- **Check bounds on external input.** `items[i]` with `i` from a request panics when it is out of range. A panic in an HTTP handler is recovered by the server and logs a stack trace, but it is still a bug.
- **Use `slices.SortFunc` and `slices.IndexFunc` with comparison functions** instead of writing loops. They are clear, and the standard library is well tested.

{{< part "impact" "What you can do now" >}}

- Explain length, capacity and the shared backing array of a slice.
- Use `append`, `copy`, `make`, three-index slices and the `slices` package correctly.
- Avoid the aliasing and memory-retention pitfalls of slices.

{{< callout type="exercise" title="Exercise: Unique values and safe chunks" >}}
Write `unique(items []string) []string` that removes duplicates and **keeps the first occurrence order** (use `slices.Contains`), and `chunk(items []int, size int) [][]int` that splits a slice into groups of at most `size` elements. The chunks must **not share spare capacity**: appending to one chunk must not change the next one. `chunk` returns an empty result when `size` is zero or less. Check both, including the append case.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"fmt"
	"slices"
)

func unique(items []string) []string {
	result := make([]string, 0, len(items))
	for _, item := range items {
		if !slices.Contains(result, item) {
			result = append(result, item)
		}
	}
	return result
}

func chunk(items []int, size int) [][]int {
	if size <= 0 {
		return nil
	}
	var groups [][]int
	for start := 0; start < len(items); start += size {
		end := min(start+size, len(items))
		groups = append(groups, items[start:end:end]) // the capped capacity prevents overwriting the next chunk
	}
	return groups
}

func main() {
	if got := unique([]string{"b", "a", "b", "c", "a"}); !slices.Equal(got, []string{"b", "a", "c"}) {
		panic(fmt.Sprint("unique = ", got))
	}
	if len(unique(nil)) != 0 {
		panic("unique(nil) should be empty")
	}
	groups := chunk([]int{1, 2, 3, 4, 5}, 2)
	if len(groups) != 3 || !slices.Equal(groups[2], []int{5}) {
		panic(fmt.Sprint("chunk = ", groups))
	}
	groups[0] = append(groups[0], 99)
	if !slices.Equal(groups[1], []int{3, 4}) {
		panic(fmt.Sprint("append changed the next chunk: ", groups))
	}
	if len(chunk([]int{1}, 0)) != 0 {
		panic("size 0 should give no chunks")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="sl1" q="What happens when you write b := a[1:3] for a slice a?" options="b points into the same underlying array as a|b is an independent copy|b becomes an array" answer="0" explain="Slicing creates a new slice header over the same array. Writes through b are visible through a, until an append exceeds the capacity and allocates a new array." >}}

**Further reading**

- [Go Blog: Go Slices, usage and internals](https://go.dev/blog/slices-intro)
- [Go Blog: Arrays, slices (and strings): The mechanics of append](https://go.dev/blog/slices)
- [Package slices](https://pkg.go.dev/slices)
