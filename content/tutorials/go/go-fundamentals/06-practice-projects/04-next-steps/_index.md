---
title: "Next Steps"
linkTitle: "Next Steps"
description: "Plan what to learn after Go Fundamentals: project layout, quality gates, a tested module template, and a study order that respects prerequisites."
weight: 4
---

{{< part "concept" "Why the next steps matter" >}}

You can now write Go programs. You know the language, interfaces and errors, generics, goroutines and context, and you have built a command-line tool, an HTTP API and a concurrent batch job. The distance that remains is between a program that works and a service that **keeps working**: one that others can change safely, that builds the same way on every machine, and that you can understand when it misbehaves at night.

Four things turn a program into a project:
- **Structure.** A `cmd/` folder for each executable, packages under `internal/` for the code, a README, and a `.gitignore`.
- **Repeatability.** A pinned Go version in `go.mod`, committed `go.sum`, and one command to test and one to build.
- **Quality gates.** `gofmt`, `go vet`, tests with the race detector, and a linter on every change, in CI.
- **Understanding of the standard library and the runtime.** How `io` and `net/http` really work, how time and JSON behave, what the scheduler and garbage collector do. The next tutorial, **Go Standard Library and Services**, covers this.

A good approach is to **build, then deepen**: pick a small service that matters to you (a bookmark API, a webhook receiver, a status page), build it end to end, and study each topic when the project forces you to.

Where to go on this site:
- **Go Standard Library and Services**: `io`, files, JSON, time, `net/http`, `log/slog`, security, profiling and deployment.
- **Computer Science Fundamentals**, **Operating Systems** and **Network and Web Protocols**: what is under every runtime.
- **Node.js** and **Python**: the same backend ideas in other languages, which sharpens what is Go-specific.

{{< part "code" "A project template with tests, tested" >}}

The script creates a small, well-structured module in a temporary folder and runs its checks like a CI job.

### Create the internal package

A pricing package under internal holds the business rule.

```bash {output=auto}
set -e
mkdir shopcalc && cd shopcalc
go mod init example.com/shopcalc > /dev/null 2>&1
mkdir -p cmd/shopcalc internal/pricing

cat > internal/pricing/pricing.go <<'GO'
// Package pricing calculates order totals.
package pricing

import "errors"

var ErrNegativeRate = errors.New("tax rate must not be negative")

// Total returns the sum of prices in cents with tax added, rounded to the nearest cent.
func Total(pricesCents []int, taxPercent float64) (int, error) {
	if taxPercent < 0 {
		return 0, ErrNegativeRate
	}
	sum := 0
	for _, p := range pricesCents {
		sum += p
	}
	return int(float64(sum)*(1+taxPercent/100) + 0.5), nil
}
GO

```

### Test it with a table

Table-driven tests cover normal totals and the error case.

```bash {cont=true}
cat > internal/pricing/pricing_test.go <<'GO'
package pricing

import (
	"errors"
	"testing"
)

func TestTotal(t *testing.T) {
	tests := []struct {
		name   string
		prices []int
		tax    float64
		want   int
	}{
		{"adds tax", []int{1000, 500}, 20, 1800},
		{"empty basket", nil, 20, 0},
		{"no tax", []int{199}, 0, 199},
		{"rounds to the nearest cent", []int{333}, 10, 366},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			got, err := Total(tt.prices, tt.tax)
			if err != nil || got != tt.want {
				t.Errorf("Total(%v, %v) = %d, %v; want %d", tt.prices, tt.tax, got, err, tt.want)
			}
		})
	}
	if _, err := Total([]int{1}, -1); !errors.Is(err, ErrNegativeRate) {
		t.Errorf("a negative rate should return ErrNegativeRate, got %v", err)
	}
}
GO

```

### Add the command and a gitignore

The command imports the internal package, and a .gitignore keeps build output out of version control.

```bash {cont=true}
cat > cmd/shopcalc/main.go <<'GO'
package main

import (
	"fmt"
	"os"

	"example.com/shopcalc/internal/pricing"
)

func main() {
	total, err := pricing.Total([]int{1000, 500}, 20)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	fmt.Printf("total: %d.%02d\n", total/100, total%100)
}
GO

cat > .gitignore <<'TXT'
/bin/
*.test
*.out
TXT
printf '# shopcalc\n\nRun `go test ./...` and `go run ./cmd/shopcalc`.\n' > README.md

```

### Inspect the layout

The finished tree shows where each file lives.

```bash {cont=true}
echo "--- layout"
find . -type f -not -name go.mod | sort | sed 's|^\./||'
echo "--- CI checks"
[ -z "$(gofmt -l .)" ] && echo "gofmt: ok"
go vet ./... && echo "go vet: ok"
go test -race -count=1 ./... | sed -E 's/[[:space:]]+[0-9.]+s$//'
echo "--- run"
go run ./cmd/shopcalc
```

```text {filename="Output"}
--- layout
.gitignore
README.md
cmd/shopcalc/main.go
internal/pricing/pricing.go
internal/pricing/pricing_test.go
--- CI checks
gofmt: ok
go vet: ok
?   	example.com/shopcalc/cmd/shopcalc	[no test files]
ok  	example.com/shopcalc/internal/pricing
--- run
total: 18.00
```

The layout has what a Go project needs: a `cmd/` folder with one `main` package per executable, an `internal/` folder whose packages other modules cannot import, tests next to the code, a `.gitignore` and a README. Add `git init`, a linter such as `golangci-lint`, a `Dockerfile` (the deployment lesson of the next tutorial), and a CI workflow that runs the checks above, and you have the base of a professional project.

Now a small tool for your own plan. Topics have prerequisites, and a valid study order is the same problem that `go build` solves for packages: which one can be built first?

```go {output=auto}
package main

import (
	"fmt"
	"slices"
)

// readyTopics returns the topics that are not done and whose prerequisites are all done.
func readyTopics(plan map[string][]string, done map[string]bool) []string {
	var ready []string
	for topic, needs := range plan {
		if done[topic] {
			continue
		}
		ok := true
		for _, need := range needs {
			if !done[need] {
				ok = false
			}
		}
		if ok {
			ready = append(ready, topic)
		}
	}
	slices.Sort(ready)
	return ready
}

func main() {
	plan := map[string][]string{
		"io":         {},
		"json":       {"io"},
		"time":       {},
		"http":       {"io", "json"},
		"slog":       {},
		"production": {"http", "slog", "time"},
	}
	done := map[string]bool{}
	for round := 1; ; round++ {
		ready := readyTopics(plan, done)
		if len(ready) == 0 {
			break
		}
		fmt.Printf("round %d, can be studied in any order: %v\n", round, ready)
		for _, topic := range ready {
			done[topic] = true
		}
	}
	fmt.Println("topics covered:", len(done), "of", len(plan))
}
```

```text {filename="Output"}
round 1, can be studied in any order: [io slog time]
round 2, can be studied in any order: [json]
round 3, can be studied in any order: [http]
round 4, can be studied in any order: [production]
topics covered: 6 of 6
```

Read the results:
- Each round lists the topics that are **ready**, because everything they depend on is finished. Topics in the same round are independent, so you can reorder them. A topic never appears before its prerequisites.
- If the plan contained a **cycle** (two topics that need each other), the loop would stop with topics left over. That is how dependency resolvers detect cycles.

{{< part "ops" "A checklist for your first real service" >}}

- **Pin and automate.** One Go version in `go.mod`, the same in CI and the container. One command each for tests, lint and build.
- **Configuration from the environment,** validated at startup, with the program refusing to start on bad values. Never commit secrets.
- **Structured logs** to standard output, with a request ID in every line.
- **Health and readiness endpoints,** and a graceful shutdown that respects the platform's grace period.
- **Timeouts everywhere:** on the server, on every client call, and on every database query.
- **Tests at three levels:** unit tests with fakes, handler tests with `httptest`, and a few integration tests behind a build tag.
- **Metrics and profiling** you can reach in production, such as `net/http/pprof` on an internal port.
- **Read other people's Go.** The standard library is the best teacher: `strings`, `bufio`, `net/http` and `sort` show the idioms of the language.

{{< part "impact" "What you can do now" >}}

- Set up a Go module with `cmd/` and `internal/`, tests, and the checks that a CI job runs.
- Plan a study order from prerequisites, and pick a project that will force you to learn the next topics.
- Move on to Go Standard Library and Services with a clear map of what comes next.

{{< callout type="exercise" title="Exercise: Plan your own path" >}}
Extend `readyTopics` into `StudyOrder(plan map[string][]string) ([][]string, error)`, which returns the topics grouped into rounds (each round sorted), and returns an error that contains `cycle` when the plan has a circular dependency or a topic needs an unknown topic (use `unknown` in that message). Test a normal plan, a cycle and an unknown prerequisite.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"fmt"
	"slices"
	"strings"
)

func StudyOrder(plan map[string][]string) ([][]string, error) {
	for topic, needs := range plan {
		for _, need := range needs {
			if _, ok := plan[need]; !ok {
				return nil, fmt.Errorf("topic %q needs unknown topic %q", topic, need)
			}
		}
	}
	done := map[string]bool{}
	var rounds [][]string
	for len(done) < len(plan) {
		var ready []string
		for topic, needs := range plan {
			if done[topic] {
				continue
			}
			if slices.IndexFunc(needs, func(need string) bool { return !done[need] }) == -1 {
				ready = append(ready, topic)
			}
		}
		if len(ready) == 0 {
			return nil, fmt.Errorf("the plan has a cycle among the remaining topics")
		}
		slices.Sort(ready)
		for _, topic := range ready {
			done[topic] = true
		}
		rounds = append(rounds, ready)
	}
	return rounds, nil
}

func main() {
	rounds, err := StudyOrder(map[string][]string{"a": nil, "b": {"a"}, "c": {"a"}, "d": {"b", "c"}})
	if err != nil || len(rounds) != 3 || !slices.Equal(rounds[1], []string{"b", "c"}) || !slices.Equal(rounds[2], []string{"d"}) {
		panic(fmt.Sprint("normal plan: ", rounds, err))
	}
	if _, err := StudyOrder(map[string][]string{"x": {"y"}, "y": {"x"}}); err == nil || !strings.Contains(err.Error(), "cycle") {
		panic(fmt.Sprint("cycle: ", err))
	}
	if _, err := StudyOrder(map[string][]string{"x": {"missing"}}); err == nil || !strings.Contains(err.Error(), "unknown") {
		panic(fmt.Sprint("unknown topic: ", err))
	}
	if rounds, err := StudyOrder(nil); err != nil || len(rounds) != 0 {
		panic("empty plan")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="proj4" q="What does the internal folder do in a Go module?" options="Packages under it can be imported only by code inside its parent folder|It hides the files from go build|It marks tests that run only in CI" answer="0" explain="The Go tool enforces that internal packages are importable only from the tree rooted at the parent of internal, which keeps implementation details private." >}}

**Further reading**

- [Go documentation: Learn](https://go.dev/learn/)
- [Organizing a Go module](https://go.dev/doc/modules/layout)
- [Effective Go](https://go.dev/doc/effective_go)
