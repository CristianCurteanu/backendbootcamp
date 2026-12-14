---
title: "The Built-in Tools"
linkTitle: "The Built-in Tools"
description: "Use gofmt, go vet, coverage, build tags, the race detector, go doc and profiling from the Go toolchain to keep code consistent and find problems early."
weight: 4
---

{{< part "concept" "A toolchain that does the checking" >}}

Much of what other languages get from separate tools comes with `go`:
- **`gofmt` / `go fmt`**: one canonical format. `gofmt -d` shows a diff, `gofmt -l` lists unformatted files, `gofmt -w` rewrites them. No style debates.
- **`go vet`**: static analysis that finds likely bugs that compile: a wrong `Printf` verb, copying a lock, an unreachable code, a misused struct tag, a lost `cancel` function.
- **`go test -race`**: the race detector. **`go test -cover`**: statement coverage. **`-coverprofile`** plus `go tool cover -func` or `-html` show which lines run.
- **Build tags**: a comment such as `//go:build integration` at the top of a file includes it **only** when you pass `-tags integration`. This is how slow or external tests are kept out of the default run.
- **`go doc`**: documentation in the terminal. **`go list`**: information about packages and modules. **`go env`**: the build environment.
- **`go tool pprof`**: the **profiler**. Tests, benchmarks and running servers can write CPU and memory profiles, and `pprof` shows where the time and memory go.
- **Third-party linters** go further. `staticcheck` and `golangci-lint` are widely used in CI. They are separate installs, so this lesson only mentions them.

{{< part "code" "Format, vet, cover, tag, and read the docs" >}}

### Start with badly formatted code

A file with wrong formatting and a wrong printf verb gives the tools something to find.

```bash {output=auto}
set -e
mkdir tools && cd tools
go mod init example.com/tools > /dev/null 2>&1

cat > calc.go <<'GO'
package tools

import "fmt"

func Add(a,b int) int{return a+b}

func Describe(n int) string { return fmt.Sprintf("%s", n) }
GO

```

### Format and vet

gofmt -d shows the formatting changes, and go vet reports the wrong verb.

```bash {cont=true}
echo "--- gofmt -d shows what would change"
gofmt -d calc.go | grep '^[-+]func'

echo "--- go vet finds the wrong verb in Describe"
go vet ./... 2>&1 | grep 'calc.go'

```

### Fix the code and add tests

After formatting and fixing, a test file covers the functions, including one that is never called.

```bash {cont=true}
echo "--- fix the code, format it, add a test"
cat > calc.go <<'GO'
package tools

import "fmt"

func Add(a, b int) int { return a + b }

func Describe(n int) string { return fmt.Sprintf("%d", n) }

func Unused(n int) int {
	if n > 0 {
		return n
	}
	return -n
}
GO
cat > calc_test.go <<'GO'
package tools

import "testing"

func TestAdd(t *testing.T) {
	if Add(1, 2) != 3 {
		t.Fatal("Add is wrong")
	}
}

func TestDescribe(t *testing.T) {
	if Describe(7) != "7" {
		t.Fatal("Describe is wrong")
	}
}
GO
gofmt -l . | wc -l | sed 's/^0$/gofmt: nothing left to format/'
go vet ./... && echo "go vet: clean"
go test -coverprofile=cover.out ./... | grep -o 'coverage: [0-9.]*%'
go tool cover -func=cover.out | awk '{print $2, $3}' | sed 's/^[^ ]*calc.go:[0-9]*://'

```

### Build tags and documentation

A build tag keeps slow tests out of the default run, and go doc prints the documentation.

```bash {cont=true}
echo "--- build tags"
cat > integration_test.go <<'GO'
//go:build integration

package tools

import "testing"

func TestIntegration(t *testing.T) {}
GO
echo "tests without the tag: $(go test -v ./... | grep -c '^--- PASS')"
echo "tests with -tags integration: $(go test -v -tags integration ./... | grep -c '^--- PASS')"

echo "--- go doc"
go doc strings.Cut | grep '^func'
go list ./...
```

```text {filename="Output"}
--- gofmt -d shows what would change
-func Add(a,b int) int{return a+b}
+func Add(a, b int) int { return a + b }
--- go vet finds the wrong verb in Describe
./calc.go:7:51: fmt.Sprintf format %s has arg n of wrong type int
--- fix the code, format it, add a test
gofmt: nothing left to format
go vet: clean
coverage: 40.0%
Add 100.0%
Describe 100.0%
Unused 0.0%
(statements) 40.0%
--- build tags
tests without the tag: 2
tests with -tags integration: 3
--- go doc
func Cut(s, sep string) (before, after string, found bool)
example.com/tools
```

Profiling is not shown running here, because its output is a large table of timings that differs on every machine. This is the workflow, as a script to read (and the output to look for):

```bash {norun=true}
# 1. record a CPU and a memory profile while a benchmark runs
go test -bench=. -run='^$' -cpuprofile cpu.out -memprofile mem.out

# 2. open the profile in the terminal: the top functions by CPU time
go tool pprof -top cpu.out

# 3. or open an interactive web view with a flame graph
go tool pprof -http=:8081 cpu.out

# 4. in a running service that imports net/http/pprof, take a 30 second profile
go tool pprof http://localhost:6060/debug/pprof/profile?seconds=30
```

Read the results:
- `gofmt -d` showed the changes it would make as a diff. `go fmt` applies them, and `gofmt -l` is the CI check: an empty list means the code is formatted.
- `go vet` caught `Sprintf("%s", n)` with an integer, which compiles and prints garbage (`%!s(int=7)`).
- The coverage report shows each function with its percentage. `Unused` is not tested, so its coverage is below 100.
- The file with `//go:build integration` ran only when the tag was given: the count went from two tests to three.
- `go doc` printed the signature of `strings.Cut`, and `go list ./...` listed the packages.

{{< part "ops" "Tooling in a team" >}}

- **Run the same checks in CI that you run locally:** `gofmt -l` (fail if non-empty), `go vet ./...`, `go test -race -cover ./...`, and a linter such as `staticcheck` or `golangci-lint`. Pin the tool versions.
- **Format on save.** Most editors run `gofmt` or `goimports` automatically. `goimports` also adds and removes imports.
- **Use build tags to separate test levels.** `//go:build integration` for tests that need a database or network, run in their own CI job. Keep the default `go test ./...` fast and hermetic.
- **Look at coverage per function, not only the total,** and use `-html` to see untested branches. Treat a drop in coverage as a prompt for a question, not an automatic failure.
- **Profile before you optimize, and profile production.** Importing `net/http/pprof` (on an internal port) lets you take CPU, heap, goroutine and mutex profiles of a live service. The goroutine profile is the quickest way to find leaks.
- **Learn `go build -gcflags=-m`** to see which values escape to the heap, and `go build -race` for race-enabled binaries in staging.
- **Pin the toolchain.** The `go` and `toolchain` lines in `go.mod`, with the same Go version in CI, local development and the container build, remove "works on my machine" differences.
- **Generate code with `go generate`** (a `//go:generate` comment) for repetitive code such as mocks, string methods of enums (`stringer`) or embedded assets, and commit the generated files, or generate them in CI consistently.

{{< part "impact" "What you can do now" >}}

- Format, vet, test with the race detector, and measure coverage from the command line.
- Separate test levels with build tags, and read documentation with `go doc`.
- Describe the profiling workflow, and know which checks belong in CI.

{{< callout type="exercise" title="Exercise: A CI check script" >}}
Write a shell script that creates a module, writes a function `Double(n int) int` with a test, and then runs the four CI checks in order: `gofmt -l` (it must print nothing), `go vet ./...`, `go test -race ./...`, and `go test -cover` followed by a check that the coverage line contains `100.0%`. It must print `all checks passed` when everything succeeds and stop at the first failure.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```bash {check=true}
set -e
mkdir ci && cd ci
go mod init example.com/ci > /dev/null 2>&1
cat > double.go <<'GO'
package ci

// Double returns twice n.
func Double(n int) int { return n * 2 }
GO
cat > double_test.go <<'GO'
package ci

import "testing"

func TestDouble(t *testing.T) {
	if Double(21) != 42 {
		t.Fatal("Double(21) should be 42")
	}
}
GO
[ -z "$(gofmt -l .)" ] || { echo "gofmt: unformatted files"; exit 1; }
go vet ./...
go test -race ./... > /dev/null
go test -cover ./... | grep -q '100.0%' || { echo "coverage is below 100%"; exit 1; }
echo "all checks passed"
```

</details>

{{< quiz id="tool1" q="What does a //go:build integration comment at the top of a file do?" options="The file is compiled only when you pass -tags integration|It marks the file as slow|It runs the file first" answer="0" explain="A build constraint includes or excludes the file from the build. Tests behind a tag stay out of the default go test run." >}}

**Further reading**

- [Go Blog: Profiling Go Programs](https://go.dev/blog/pprof)
- [Go Blog: Code coverage for Go integration tests](https://go.dev/blog/integration-test-coverage)
- [Command go: Build constraints](https://pkg.go.dev/cmd/go#hdr-Build_constraints)
