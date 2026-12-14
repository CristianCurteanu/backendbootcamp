---
title: "Benchmarks and Fuzzing"
linkTitle: "Benchmarks and Fuzzing"
description: "Measure performance with testing.B and -benchmem, find bugs with fuzz tests that generate inputs, and keep the failing inputs as regression tests."
weight: 2
---

{{< part "concept" "Measure, then let the computer find the bugs" >}}

Two more kinds of tests ship with `go test`.

**Benchmarks** are functions `func BenchmarkXxx(b *testing.B)` that run the code in a loop, `for i := 0; i < b.N; i++ { ... }`. The framework picks `b.N` so that the measurement lasts about a second, and reports **nanoseconds per operation**. With **`-benchmem`** it also reports **bytes and allocations per operation**, which is often the more important number. (Go 1.24 adds `for b.Loop() { ... }`, which is the better form where available.) Run them with `go test -bench=. -run='^$'`, where the second flag skips the regular tests.

**Fuzz tests** are functions `func FuzzXxx(f *testing.F)`. You give a few **seed inputs** with `f.Add(...)` and a function that checks a **property** that must hold for **any** input: "decoding what I encoded returns the original", "this never panics", "the output is valid UTF-8". The fuzzer (`go test -fuzz=FuzzXxx`) mutates the seeds, guided by code coverage, to find inputs that break the property. A failing input is **saved** in `testdata/fuzz/FuzzXxx/`, and from then on a plain `go test` re-runs it as a **regression test**.

{{< part "code" "Benchmark two approaches, and fuzz a buggy function" >}}

### Benchmark two ways to join strings

A benchmark runs the code b.N times, so the two versions can be compared by time and allocations.

```bash {output=auto}
set -e
mkdir bench && cd bench
go mod init example.com/bench > /dev/null 2>&1
cat > join.go <<'GO'
package bench

import "strings"

func JoinConcat(parts []string) string {
	result := ""
	for _, p := range parts {
		result += p + ","
	}
	return result
}

func JoinBuilder(parts []string) string {
	var b strings.Builder
	for _, p := range parts {
		b.WriteString(p)
		b.WriteByte(',')
	}
	return b.String()
}
GO
cat > join_test.go <<'GO'
package bench

import (
	"strconv"
	"testing"
)

var parts = func() []string {
	p := make([]string, 500)
	for i := range p {
		p[i] = strconv.Itoa(i)
	}
	return p
}()

func BenchmarkJoinConcat(b *testing.B) {
	for i := 0; i < b.N; i++ {
		JoinConcat(parts)
	}
}

func BenchmarkJoinBuilder(b *testing.B) {
	for i := 0; i < b.N; i++ {
		JoinBuilder(parts)
	}
}
GO
go test -bench=. -benchmem -run='^$' -count=1 > bench.txt
echo "benchmarks reported:"
grep -o '^Benchmark[A-Za-z]*' bench.txt
awk '/^BenchmarkJoinConcat/ {c=$3; ca=$7} /^BenchmarkJoinBuilder/ {b=$3; ba=$7}
     END {print "builder is faster:", (b < c) ? "true" : "false"; print "builder allocates less:", (ba < ca) ? "true" : "false"}' bench.txt

```

### Fuzz a function that has a bug

A fuzz test feeds generated input to a property and finds a failing case you did not think of.

```bash {cont=true}
cd .. && mkdir fuzzing && cd fuzzing
go mod init example.com/fuzzing > /dev/null 2>&1
cat > reverse.go <<'GO'
package fuzzing

// Reverse reverses a string. It has a bug: it reverses bytes, not characters.
func Reverse(s string) string {
	b := []byte(s)
	for i, j := 0, len(b)-1; i < j; i, j = i+1, j-1 {
		b[i], b[j] = b[j], b[i]
	}
	return string(b)
}
GO
cat > reverse_test.go <<'GO'
package fuzzing

import (
	"testing"
	"unicode/utf8"
)

func FuzzReverse(f *testing.F) {
	f.Add("hello")
	f.Fuzz(func(t *testing.T, s string) {
		reversed := Reverse(s)
		if utf8.ValidString(s) && !utf8.ValidString(reversed) {
			t.Errorf("Reverse(%q) = %q is not valid UTF-8", s, reversed)
		}
	})
}
GO
echo "--- fuzz the buggy version"
go test -fuzz=FuzzReverse -fuzztime=5s -parallel=4 > fuzz.txt 2>&1 || true
grep -c -- '--- FAIL: FuzzReverse' fuzz.txt | sed 's/^[1-9].*/the fuzzer found a failing input/'
ls testdata/fuzz/FuzzReverse | wc -l | sed 's/^[1-9].*/the failing input was saved as a regression test/'
go test > /dev/null 2>&1 || echo "a plain go test now fails, using the saved input"

```

### Fix the bug and fuzz again

Reversing runes instead of bytes fixes the failure, and the saved failing input becomes a regression test.

```bash {cont=true}
echo "--- fix: reverse runes, not bytes"
cat > reverse.go <<'GO'
package fuzzing

// Reverse reverses a string by characters (runes).
func Reverse(s string) string {
	r := []rune(s)
	for i, j := 0, len(r)-1; i < j; i, j = i+1, j-1 {
		r[i], r[j] = r[j], r[i]
	}
	return string(r)
}
GO
go test > /dev/null 2>&1 && echo "the saved input now passes"
go test -fuzz=FuzzReverse -fuzztime=3s -parallel=4 > fuzz2.txt 2>&1 && echo "3 more seconds of fuzzing found nothing" || { echo "fuzzing reported a problem:"; tail -8 fuzz2.txt; }
```

```text {filename="Output"}
benchmarks reported:
BenchmarkJoinConcat
BenchmarkJoinBuilder
builder is faster: true
builder allocates less: true
--- fuzz the buggy version
the fuzzer found a failing input
the failing input was saved as a regression test
a plain go test now fails, using the saved input
--- fix: reverse runes, not bytes
the saved input now passes
3 more seconds of fuzzing found nothing
```

Read the results:
- Both benchmarks ran. The `strings.Builder` version was **faster** and made **fewer allocations**, because `result += ...` copies the whole string on every iteration.
- The fuzz test, with one seed, found a failing input within seconds: any text with a multi-byte character breaks when its bytes are reversed. The fuzzer minimized it and saved it under `testdata/fuzz`.
- With the bug present, a plain `go test` fails, because it re-runs saved inputs. After the fix to reverse **runes**, the saved input passes and more fuzzing finds nothing.
- The numbers of a benchmark depend on the machine, so the example prints comparisons and not times.

{{< part "ops" "Performance and robustness in practice" >}}

- **Benchmark with realistic input.** A benchmark on three elements says little about a loop over 100,000. Use `b.ResetTimer()` after setup, and avoid letting the compiler remove the work (store the result in a package variable).
- **Run benchmarks several times and compare with `benchstat`.** One run is noise. `go test -bench=. -count=10` plus the `benchstat` tool (`golang.org/x/perf`) tells you whether a change is a real difference.
- **Look at allocations first.** In Go services, time often goes to the garbage collector. `-benchmem` and `go test -bench -memprofile` show which lines allocate.
- **Do not optimize before measuring.** Write the clear code, benchmark, profile (the tools lesson), then change the part that dominates. Many "optimizations" change nothing.
- **Fuzz anything that parses untrusted input:** decoders, parsers, validators, protocol handlers, template or query engines. Fuzzing finds panics, infinite loops and invariants that break.
- **State properties, not examples.** "Round trip returns the original", "output is valid", "never panics", "sorted output is a permutation of the input" are properties a fuzzer can check.
- **Commit the `testdata/fuzz` files.** They are regression tests, small and valuable. Run `go test -fuzz` in a scheduled CI job for longer than a normal build allows.
- **Limit fuzz run time and memory.** `-fuzztime=30s` or a count like `-fuzztime=100000x`. Fuzzing uses all cores by default.

{{< part "impact" "What you can do now" >}}

- Write benchmarks, run them with `-benchmem`, and compare two implementations fairly.
- Write a fuzz test that states a property, and use the saved failing input as a regression test.
- Choose when to benchmark, profile and fuzz, instead of guessing.

{{< callout type="exercise" title="Exercise: Fuzz a parser for properties" >}}
Write `Clamp(value, low, high int) int` that returns `low` when `value < low`, `high` when `value > high`, and `value` otherwise, and **swaps** `low` and `high` if they are in the wrong order. Add `FuzzClamp` with a few seeds that checks two properties for any input: the result is always between `min(low, high)` and `max(low, high)`, and clamping the result again does not change it. Also include a `BenchmarkClamp`. `go test` runs the seeds of the fuzz test, so it works as a unit test.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import "testing"

func Clamp(value, low, high int) int {
	if low > high {
		low, high = high, low
	}
	return min(max(value, low), high)
}

func FuzzClamp(f *testing.F) {
	f.Add(5, 0, 10)
	f.Add(-5, 0, 10)
	f.Add(50, 0, 10)
	f.Add(5, 10, 0)
	f.Fuzz(func(t *testing.T, value, low, high int) {
		got := Clamp(value, low, high)
		lo, hi := min(low, high), max(low, high)
		if got < lo || got > hi {
			t.Errorf("Clamp(%d, %d, %d) = %d, outside [%d, %d]", value, low, high, got, lo, hi)
		}
		if again := Clamp(got, low, high); again != got {
			t.Errorf("Clamp is not idempotent: %d then %d", got, again)
		}
	})
}

func BenchmarkClamp(b *testing.B) {
	for i := 0; i < b.N; i++ {
		Clamp(i, 10, 1000)
	}
}
```

</details>

{{< quiz id="fuzz1" q="What happens to an input that makes a fuzz test fail?" options="It is saved under testdata/fuzz and re-run by plain go test|It is discarded after the run|It is sent to the Go team" answer="0" explain="The fuzzer writes the failing input to a file in testdata/fuzz. From then on go test runs it as a regression test, so the bug cannot come back unnoticed." >}}

**Further reading**

- [Go Tutorial: Getting started with fuzzing](https://go.dev/doc/tutorial/fuzz)
- [Go Blog: Profiling Go Programs](https://go.dev/blog/pprof)
- [Package testing: Benchmarks](https://pkg.go.dev/testing#hdr-Benchmarks)
