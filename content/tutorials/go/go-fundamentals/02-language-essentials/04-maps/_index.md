---
title: "Maps"
linkTitle: "Maps"
description: "Store key-value data in maps: create them, read with the comma-ok idiom, delete, iterate in a stable order, use sets and counters, and avoid the nil-map panic."
weight: 4
---

{{< part "concept" "A hash table built into the language" >}}

A **map** associates **keys** with **values**: `map[string]int` maps strings to integers. It is Go's hash table, and lookups, inserts and deletes take **constant time on average**.
- **Create** a map with a literal, `map[string]int{"a": 1}`, or with `make(map[string]int)`. A `nil` map can be read (every lookup returns the zero value), but **writing to a nil map panics**.
- **Read** with `m[key]`. A missing key returns the **zero value** of the value type, which cannot tell "missing" from "stored zero". The **comma-ok form**, `value, ok := m[key]`, can.
- **Delete** with `delete(m, key)`. Deleting a missing key does nothing.
- The key type must be **comparable** with `==`: numbers, strings, booleans, pointers, arrays and structs of those. Slices, maps and functions cannot be keys.
- **Iteration order is random** on purpose, and changes from run to run. If you need an order, **sort the keys**.
- A map is a **reference**: copying the variable, or passing it to a function, shares the same data.

A **set** is a `map[T]struct{}` (the empty struct takes no space) or `map[T]bool`. A **counter** is a `map[T]int`, which works because a missing key reads as `0`.

A map hashes the key to find a bucket, so lookups take constant time on average and iteration order is not defined.

```mermaid
flowchart LR
  K["key"] --> H["hash function"] --> B["bucket"] --> V["value"]
  B -.->|"missing key"| Z["zero value and ok=false"]
```

{{< part "code" "Counting, grouping, sets and sorted output" >}}

### Create, read and delete

A map from fruit to stock shows lookups with the comma-ok form, deletion, and sorted iteration.

```go {output=auto}
package main

import (
	"fmt"
	"maps"
	"slices"
	"strings"
)

func main() {
	stock := map[string]int{"apple": 5, "pear": 0}
	stock["plum"] = 12
	fmt.Println("len:", len(stock), "| apple:", stock["apple"], "| missing key reads as", stock["kiwi"])

	if count, ok := stock["pear"]; ok {
		fmt.Println("pear is in the map with count", count)
	}
	if _, ok := stock["kiwi"]; !ok {
		fmt.Println("kiwi is not in the map")
	}
	delete(stock, "pear")
	delete(stock, "does-not-exist")

	keys := slices.Sorted(maps.Keys(stock))
	fmt.Println("sorted keys:", keys, "| printed map is also sorted by fmt:", stock)

```

### Counting and grouping

This continues inside the function above. Maps are the natural tool for counting words, grouping values, and building sets.

```go {cont=true}
	text := "the cat and the hat and the bat"
	counts := map[string]int{}
	for _, word := range strings.Fields(text) {
		counts[word]++
	}
	for _, word := range slices.Sorted(maps.Keys(counts)) {
		fmt.Printf("%s=%d ", word, counts[word])
	}
	fmt.Println()

	groups := map[int][]string{}
	for _, word := range strings.Fields(text) {
		groups[len(word)] = append(groups[len(word)], word)
	}
	fmt.Println("grouped by length, 3 letters:", groups[3])

	seen := map[string]struct{}{}
	var duplicates []string
	for _, word := range strings.Fields(text) {
		if _, ok := seen[word]; ok {
			duplicates = append(duplicates, word)
		}
		seen[word] = struct{}{}
	}
	fmt.Println("repeated words:", duplicates, "| distinct:", len(seen))

```

### Struct keys, copies and nil maps

This continues inside the function above. Comparable structs can be keys, assigning a map copies only the reference, and a nil map can be read but not written.

```go {cont=true}
	type point struct{ x, y int }
	visited := map[point]bool{{1, 2}: true}
	fmt.Println("struct key:", visited[point{1, 2}], visited[point{2, 1}])

	original := map[string]int{"a": 1}
	alias := original
	alias["a"] = 100
	clone := maps.Clone(original)
	clone["a"] = -1
	fmt.Println("alias shares data:", original["a"], "| clone does not:", original["a"], clone["a"])

	var nothing map[string]int
	fmt.Println("reading a nil map is fine:", nothing["x"], len(nothing))
}
```

```text {filename="Output"}
len: 3 | apple: 5 | missing key reads as 0
pear is in the map with count 0
kiwi is not in the map
sorted keys: [apple plum] | printed map is also sorted by fmt: map[apple:5 plum:12]
and=2 bat=1 cat=1 hat=1 the=3 
grouped by length, 3 letters: [the cat and the hat and the bat]
repeated words: [the and the] | distinct: 5
struct key: true false
alias shares data: 100 | clone does not: 100 -1
reading a nil map is fine: 0 0
```

Writing to a nil map is a runtime panic:

```go {expect=error}
package main

import "fmt"

func main() {
	var scores map[string]int
	scores["ada"] = 1
	fmt.Println(scores)
}
```

```text {filename="Output"}
panic: assignment to entry in nil map
```

And a slice cannot be a key:

```go {expect=error}
package main

import "fmt"

func main() {
	groups := map[[]int]string{}
	fmt.Println(groups)
}
```

```text {filename="Output"}
./main.go:6:16: invalid map key type []int
```

Read the results:
- `stock["kiwi"]` returned `0` for a missing key. Only the comma-ok form told us that the key is absent, and that `pear` is present with the value `0`.
- `fmt` prints maps with **sorted keys**, so printed output is stable, but a `for range` is not. We sorted the keys with `slices.Sorted(maps.Keys(...))` (Go 1.23) before looping.
- `counts[word]++` works for a new word because the missing value is `0`. `groups[n] = append(groups[n], ...)` works because the missing value is a nil slice, and `append` accepts it.
- `alias` is the **same map**, and `maps.Clone` makes an independent copy.
- Both compile-time and run-time rules showed up: the nil-map write failed at run time, and the invalid key type failed at compile time.

{{< part "ops" "Maps in services" >}}

- **Always initialize before writing.** A struct with a map field has a nil map until you `make` it, so create it in a constructor. Reading is safe, writing panics.
- **Maps are not safe for concurrent use.** One goroutine writing while another reads or writes causes a **fatal error** (`concurrent map writes`) that cannot be recovered and kills the process. Protect a shared map with a `sync.RWMutex`, or give each goroutine its own map. The concurrency module covers this.
- **Do not depend on iteration order.** Tests that compare the output of a `range` over a map fail randomly. Sort the keys, or compare as sets.
- **Maps never shrink their memory.** A map that once held millions of entries keeps its buckets after you delete them. Create a new map if you need to release the memory of a big cache.
- **Use the comma-ok form** whenever the zero value is a valid stored value (`0`, `""`, `false`).
- **Pre-size large maps.** `make(map[string]int, expected)` avoids repeated growth when you know how many entries to expect.
- **Map keys: use small comparable types.** Strings and integers are fast. A struct key with a few fields works and is often clearer than building a string key by concatenation.
- **A map is not a cache.** It has no size limit and no expiry. Unbounded maps keyed by user input (such as per-client counters) are a classic memory leak, and an attack surface. Add limits or use a cache library.

{{< part "impact" "What you can do now" >}}

- Create maps, read with comma-ok, delete, and iterate in a deterministic order.
- Build counters, groupings and sets with maps.
- Avoid nil-map writes and unprotected concurrent access.

{{< callout type="exercise" title="Exercise: The most frequent words" >}}
Write `topWords(text string, n int) []string`. It lowercases the text, splits it with `strings.Fields`, strips the punctuation `.,!?;:` from both ends of each word (`strings.Trim`), counts the words, and returns the `n` most frequent. Words with the same count are ordered **alphabetically**. Use `slices.SortFunc` with `cmp.Compare`. Return fewer words when there are not enough, and an empty result for `n <= 0`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"cmp"
	"fmt"
	"slices"
	"strings"
)

func topWords(text string, n int) []string {
	if n <= 0 {
		return nil
	}
	counts := map[string]int{}
	for _, word := range strings.Fields(strings.ToLower(text)) {
		word = strings.Trim(word, ".,!?;:")
		if word != "" {
			counts[word]++
		}
	}
	words := make([]string, 0, len(counts))
	for word := range counts {
		words = append(words, word)
	}
	slices.SortFunc(words, func(a, b string) int {
		if byCount := cmp.Compare(counts[b], counts[a]); byCount != 0 {
			return byCount // higher counts first
		}
		return cmp.Compare(a, b)
	})
	if len(words) > n {
		words = words[:n]
	}
	return words
}

func main() {
	text := "The cat sat. The dog sat! A cat, a dog, the end."
	if got := topWords(text, 3); !slices.Equal(got, []string{"the", "a", "cat"}) {
		panic(fmt.Sprint("top 3 = ", got))
	}
	if got := topWords("one two", 5); !slices.Equal(got, []string{"one", "two"}) {
		panic(fmt.Sprint("short text = ", got))
	}
	if len(topWords("anything", 0)) != 0 || len(topWords("", 3)) != 0 {
		panic("empty cases")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="map1" q="What does reading a missing key from a map return?" options="The zero value of the value type|An error|It panics" answer="0" explain="A lookup of a missing key returns the zero value. Use the comma-ok form to tell a missing key from a stored zero value." >}}

**Further reading**

- [Go Blog: Go maps in action](https://go.dev/blog/maps)
- [Package maps](https://pkg.go.dev/maps)
- [Go Spec: Map types](https://go.dev/ref/spec#Map_types)
