---
title: "Testing Basics"
linkTitle: "Testing Basics"
description: "Write tests with the testing package and go test: table-driven tests, subtests, helpers, temporary files, error checks and example tests."
weight: 1
---

{{< part "concept" "Tests are ordinary Go code" >}}

Go ships a test framework in the standard library, and `go test` runs it. The rules are short:
- Tests live in files that end in **`_test.go`**, next to the code they test, in the same package (or in `package name_test` for tests that use only the public API).
- A test is a function **`func TestXxx(t *testing.T)`**. The name must start with `Test` followed by a capital letter.
- You report problems through **`t`**: `t.Errorf` records a failure and **continues**, `t.Fatalf` records it and **stops the test**, and `t.Log` adds information that is shown on failure (or with `go test -v`).
- There are no assertion functions. You write `if got != want { t.Errorf(...) }`. The failure message should say **what was called, what was returned and what was expected**.

The idiomatic shape is the **table-driven test**: a slice of cases (name, input, expected output) and one loop. Each case runs as a **subtest** with `t.Run(name, ...)`, so it can be selected and reported by name: `go test -run TestSlugify/unicode`.

Helpers and resources:
- **`t.Helper()`** in a helper function makes failures point to the caller's line.
- **`t.TempDir()`** gives a fresh directory that is removed after the test. **`t.Setenv`** sets an environment variable and restores it. **`t.Cleanup(f)`** registers a function that runs when the test ends.
- **`t.Parallel()`** lets tests run at the same time. It also makes the order of the results vary, so the example below leaves it out.
- **Example functions** (`func ExampleSlugify()`) with an `// Output:` comment are **run and compared** by `go test`, and appear in the generated documentation.

A table-driven test runs one function over many cases, each as a named subtest.

```mermaid
flowchart LR
  T["Table of cases: name, input, want"] --> L["for each case: t.Run(name)"] --> C["Call the code"] --> Q{"got equals want?"}
  Q -->|no| F["t.Errorf names the case"]
  Q -->|yes| P["Subtest passes"]
```

{{< part "code" "A table-driven test with subtests, helpers and an example" >}}

### The code under test

Three small functions to test: a slug maker, a size parser and a line counter.

```go {gotest=true output=auto}
package main

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"unicode"
)

var ErrInvalidSize = errors.New("invalid size")

// Slugify turns a title into a URL-friendly string.
func Slugify(s string) string {
	var b strings.Builder
	pendingDash := false
	for _, r := range strings.ToLower(s) {
		switch {
		case unicode.IsLetter(r) || unicode.IsDigit(r):
			if pendingDash && b.Len() > 0 {
				b.WriteByte('-')
			}
			pendingDash = false
			b.WriteRune(r)
		default:
			pendingDash = true
		}
	}
	return b.String()
}

```

### Parse sizes and count lines

ParseSize turns text such as 10KB into a number of bytes or an error, and CountLines reads a file, so the tests can use the file system.

```go {cont=true}
// ParseSize converts text such as "10KB" to a number of bytes.
func ParseSize(text string) (int, error) {
	text = strings.ToUpper(strings.TrimSpace(text))
	units := []struct {
		suffix string
		factor int
	}{{"KB", 1024}, {"MB", 1024 * 1024}, {"B", 1}}
	for _, unit := range units {
		if number, found := strings.CutSuffix(text, unit.suffix); found {
			n, err := strconv.Atoi(strings.TrimSpace(number))
			if err != nil || n < 0 {
				return 0, fmt.Errorf("parse %q: %w", text, ErrInvalidSize)
			}
			return n * unit.factor, nil
		}
	}
	return 0, fmt.Errorf("parse %q: %w", text, ErrInvalidSize)
}

// CountLines returns the number of lines in a file.
func CountLines(path string) (int, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return 0, err
	}
	return strings.Count(string(data), "\n"), nil
}

```

### Table-driven tests for Slugify

One test function runs many named cases as subtests.

```go {cont=true}
func TestSlugify(t *testing.T) {
	tests := []struct {
		name  string
		input string
		want  string
	}{
		{"simple", "Hello World", "hello-world"},
		{"punctuation", "Hello, World!", "hello-world"},
		{"extra spaces", "  Go   1.25 ", "go-1-25"},
		{"unicode", "Ünïcode Text", "ünïcode-text"},
		{"empty", "", ""},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			if got := Slugify(tt.input); got != tt.want {
				t.Errorf("Slugify(%q) = %q, want %q", tt.input, got, tt.want)
			}
		})
	}
}

func assertSize(t *testing.T, text string, want int) {
	t.Helper() // failures are reported at the caller's line
	got, err := ParseSize(text)
	if err != nil {
		t.Fatalf("ParseSize(%q) returned an error: %v", text, err)
	}
	if got != want {
		t.Errorf("ParseSize(%q) = %d, want %d", text, got, want)
	}
}

```

### Test sizes, files and the environment

Helpers keep the checks short, t.TempDir gives each test a clean directory, and t.Setenv restores the environment.

```go {cont=true}
func TestParseSizeValues(t *testing.T) {
	assertSize(t, "512B", 512)
	assertSize(t, " 2 kb ", 2048)
	assertSize(t, "1MB", 1048576)
}

func TestParseSizeErrors(t *testing.T) {
	for _, input := range []string{"", "KB", "-5KB", "ten MB", "12"} {
		_, err := ParseSize(input)
		if !errors.Is(err, ErrInvalidSize) {
			t.Errorf("ParseSize(%q) error = %v, want ErrInvalidSize", input, err)
		}
	}
}

func TestCountLines(t *testing.T) {
	dir := t.TempDir() // removed automatically
	path := filepath.Join(dir, "data.txt")
	if err := os.WriteFile(path, []byte("one\ntwo\nthree\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	got, err := CountLines(path)
	if err != nil || got != 3 {
		t.Fatalf("CountLines = %d, %v; want 3, nil", got, err)
	}
	if _, err := CountLines(filepath.Join(dir, "missing.txt")); !errors.Is(err, os.ErrNotExist) {
		t.Errorf("missing file error = %v, want os.ErrNotExist", err)
	}
}

func TestEnvironment(t *testing.T) {
	t.Setenv("APP_MODE", "test")
	if os.Getenv("APP_MODE") != "test" {
		t.Error("environment variable not set")
	}
}

```

### An executable example

An Example function is documentation and a test at once, because its output is verified.

```go {cont=true}
func ExampleSlugify() {
	fmt.Println(Slugify("Go: A Tour"))
	// Output: go-a-tour
}
```

```text {filename="Output"}
--- PASS: TestSlugify
    --- PASS: TestSlugify/simple
    --- PASS: TestSlugify/punctuation
    --- PASS: TestSlugify/extra_spaces
    --- PASS: TestSlugify/unicode
    --- PASS: TestSlugify/empty
--- PASS: TestParseSizeValues
--- PASS: TestParseSizeErrors
--- PASS: TestCountLines
--- PASS: TestEnvironment
--- PASS: ExampleSlugify
ok  	lesson
```

A failing test explains itself. `Errorf` continues, `Fatalf` stops:

```go {gotest=true expect=error}
package main

import "testing"

func Add(a, b int) int { return a + b }

func TestAdd(t *testing.T) {
	got := Add(2, 2)
	if got != 5 {
		t.Errorf("Add(2, 2) = %d, want %d", got, 5)
	}
	t.Log("Errorf lets the test continue")
	if got != 5 {
		t.Fatalf("Fatalf stops the test here")
	}
	t.Log("this line is never reached")
}
```

```text {filename="Output"}
    lesson_test.go:10: Add(2, 2) = 4, want 5
    lesson_test.go:12: Errorf lets the test continue
    lesson_test.go:14: Fatalf stops the test here
--- FAIL: TestAdd
```

Read the results:
- `TestSlugify` ran **five subtests** with their own names. `-run TestSlugify/unicode` would run only one.
- The table made adding a case a one-line change. Every message shows the input, the actual and the expected value.
- `assertSize` is a helper, so a failure is attributed to the line that called it, and not to a line inside the helper.
- `t.TempDir()` provided the directory, and the test needed no cleanup code. `errors.Is(err, os.ErrNotExist)` checked the type of failure, not its text.
- The example ran `Slugify` and compared the printed text with the `// Output:` comment.
- In the failing run, the log lines appear between the failure messages, and the second `Log` never printed.

{{< part "ops" "Tests in a real project" >}}

- **Test behavior, not implementation.** A test that breaks when you rename a private function protects nothing. Test through the public API of the package.
- **Name failures well.** `got ... want ...` with the input is the convention. A bare `t.Fatal("failed")` forces the next person to debug the test first.
- **Keep tests fast and independent.** No shared global state, no ordering between tests, no sleeps. Use `t.Parallel()` for slow independent tests, and always run with `-race` in CI.
- **Use `go test -run`, `-v`, `-count=1` and `-short`.** `-count=1` disables the cache of results, `-short` lets tests skip slow cases with `testing.Short()`.
- **Do not use `os.Exit` or `log.Fatal` in code under test.** They end the whole test binary. Return errors and let the test decide.
- **Prefer the standard library to assertion frameworks.** Libraries such as `testify` are popular, and they work, but plain `if` checks and `cmp.Diff` from `go-cmp` for big structs keep the dependency list short.
- **Golden files for large outputs.** Store the expected output in `testdata/` (a folder that the Go tool ignores) and compare. Provide a flag to update them.
- **Coverage is a tool, not a goal.** `go test -cover` shows what the tests never touch. 100 percent coverage with weak assertions is worth less than 80 percent with sharp ones.

{{< part "impact" "What you can do now" >}}

- Write table-driven tests with subtests, helpers, temporary directories and example functions.
- Read failure reports, and choose between `Errorf` and `Fatalf`.
- Run selected tests, with the race detector, and keep tests fast and independent.

{{< callout type="exercise" title="Exercise: Test a function that you write first" >}}
Write `Median(values []float64) (float64, error)` that returns the median (the mean of the two middle values for an even count), and an error for an empty slice. It must **not modify** the input slice. Then write a table-driven test with subtests for odd, even, unsorted, single-value and empty inputs, and one test that checks the input is unchanged.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"errors"
	"slices"
	"testing"
)

var ErrEmpty = errors.New("no values")

func Median(values []float64) (float64, error) {
	if len(values) == 0 {
		return 0, ErrEmpty
	}
	sorted := slices.Clone(values) // do not modify the caller's slice
	slices.Sort(sorted)
	middle := len(sorted) / 2
	if len(sorted)%2 == 1 {
		return sorted[middle], nil
	}
	return (sorted[middle-1] + sorted[middle]) / 2, nil
}

func TestMedian(t *testing.T) {
	tests := []struct {
		name   string
		values []float64
		want   float64
	}{
		{"single", []float64{4}, 4},
		{"odd", []float64{3, 1, 2}, 2},
		{"even", []float64{4, 1, 3, 2}, 2.5},
		{"unsorted with duplicates", []float64{5, 5, 1, 9, 5}, 5},
		{"negative", []float64{-3, -1}, -2},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			got, err := Median(tt.values)
			if err != nil || got != tt.want {
				t.Errorf("Median(%v) = %v, %v; want %v, nil", tt.values, got, err, tt.want)
			}
		})
	}
}

func TestMedianEmpty(t *testing.T) {
	if _, err := Median(nil); !errors.Is(err, ErrEmpty) {
		t.Errorf("Median(nil) error = %v, want ErrEmpty", err)
	}
}

func TestMedianDoesNotModifyInput(t *testing.T) {
	input := []float64{3, 1, 2}
	if _, err := Median(input); err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(input, []float64{3, 1, 2}) {
		t.Errorf("input was modified: %v", input)
	}
}
```

</details>

{{< quiz id="test1" q="What is the difference between t.Errorf and t.Fatalf?" options="Errorf records a failure and continues, Fatalf records it and stops the test|Errorf prints to the log, Fatalf fails the whole package|There is no difference" answer="0" explain="Errorf marks the test failed but lets it keep running, so later checks also report. Fatalf marks it failed and ends the test at once." >}}

**Further reading**

- [Package testing](https://pkg.go.dev/testing)
- [Go Wiki: TableDrivenTests](https://go.dev/wiki/TableDrivenTests)
- [Go Blog: Using Subtests and Sub-benchmarks](https://go.dev/blog/subtests)
