---
title: "Project: A Log Analyzer"
linkTitle: "Project: A Log Analyzer"
description: "Build and test a Go command-line tool that reads web server logs and reports levels, status classes, top paths and latency percentiles."
weight: 1
---

{{< part "concept" "What we are building" >}}

**logstat** reads a web server log, one request per line, and prints a summary:

```text
2025-01-15T10:00:01Z INFO GET /api/users 200 12ms
2025-01-15T10:00:02Z ERROR POST /api/orders 500 480ms
```

It counts entries by **level** and by **status class** (`2xx`, `4xx`...), lists the **most requested paths**, and reports **latency percentiles**. It skips malformed lines instead of stopping, and it can filter by status. This small tool uses almost everything from the first four modules: strings and parsing, maps and sorting, errors and wrapping, interfaces (`io.Reader`, `io.Writer`), the `flag` package, and tests.

The design decision that matters most: **`main` does almost nothing.** It calls `run(args, stdin, stdout, stderr) int` and exits with the result. Everything the program touches from the outside (arguments, input, both output streams) is **passed in**, so the tests call `run` with a `strings.Reader` and `bytes.Buffer`s, and check the exit code and the text. There is no need to start a process in tests.

The exit codes follow the Unix convention: `0` success, `1` a runtime failure (a file that cannot be read), `2` wrong usage (a bad flag).

{{< part "code" "The module, its tests, and a run" >}}

### Create the module and the entry point

A tiny main only calls run and exits with its result, so everything else can be tested.

```bash {output=auto}
set -e
mkdir logstat && cd logstat
go mod init example.com/logstat > /dev/null 2>&1

cat > main.go <<'GO'
package main

import "os"

func main() {
	os.Exit(run(os.Args[1:], os.Stdin, os.Stdout, os.Stderr))
}
GO

```

### Parse one log line

The Entry type and ParseLine turn a line of text into a value, or into a clear error.

```bash {cont=true}
cat > logstat.go <<'GO'
package main

import (
	"bufio"
	"cmp"
	"errors"
	"flag"
	"fmt"
	"io"
	"maps"
	"math"
	"os"
	"slices"
	"strconv"
	"strings"
	"text/tabwriter"
	"time"
)

// Entry is one parsed log line.
type Entry struct {
	Time     time.Time
	Level    string
	Method   string
	Path     string
	Status   int
	Duration time.Duration
}

var ErrMalformed = errors.New("malformed line")

// ParseLine parses "2025-01-15T10:00:01Z INFO GET /api/users 200 12ms".
func ParseLine(line string) (Entry, error) {
	fields := strings.Fields(line)
	if len(fields) != 6 {
		return Entry{}, fmt.Errorf("%w: want 6 fields, got %d", ErrMalformed, len(fields))
	}
	at, err := time.Parse(time.RFC3339, fields[0])
	if err != nil {
		return Entry{}, fmt.Errorf("%w: time %q", ErrMalformed, fields[0])
	}
	status, err := strconv.Atoi(fields[4])
	if err != nil || status < 100 || status > 599 {
		return Entry{}, fmt.Errorf("%w: status %q", ErrMalformed, fields[4])
	}
	duration, err := time.ParseDuration(fields[5])
	if err != nil || duration < 0 {
		return Entry{}, fmt.Errorf("%w: duration %q", ErrMalformed, fields[5])
	}
	return Entry{at, strings.ToUpper(fields[1]), fields[2], fields[3], status, duration}, nil
}

```

### Aggregate the entries

Analyze reads every line, counts the malformed ones, and gathers the statistics.

```bash {cont=true}
// Report holds the aggregates.
type Report struct {
	Total     int
	Skipped   int
	ByLevel   map[string]int
	ByClass   map[string]int
	ByPath    map[string]int
	Durations []time.Duration
}

// Analyze reads every line from r. Malformed lines are counted and skipped.
func Analyze(r io.Reader, minStatus int) (*Report, error) {
	report := &Report{ByLevel: map[string]int{}, ByClass: map[string]int{}, ByPath: map[string]int{}}
	scanner := bufio.NewScanner(r)
	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		entry, err := ParseLine(line)
		if err != nil {
			report.Skipped++
			continue
		}
		if entry.Status < minStatus {
			continue
		}
		report.Total++
		report.ByLevel[entry.Level]++
		report.ByClass[fmt.Sprintf("%dxx", entry.Status/100)]++
		report.ByPath[entry.Path]++
		report.Durations = append(report.Durations, entry.Duration)
	}
	return report, scanner.Err()
}

```

### Percentiles and ranked counts

Percentile reads a value from sorted durations, and topCounts ranks the most frequent keys with ties broken by name.

```bash {cont=true}
// Percentile returns the nearest-rank percentile of sorted durations.
func Percentile(sorted []time.Duration, p float64) time.Duration {
	if len(sorted) == 0 {
		return 0
	}
	rank := int(math.Ceil(p / 100 * float64(len(sorted))))
	return sorted[max(rank, 1)-1]
}

type countedKey struct {
	Key   string
	Count int
}

// topCounts returns the n largest counts, ties broken by key.
func topCounts(counts map[string]int, n int) []countedKey {
	items := make([]countedKey, 0, len(counts))
	for key, count := range counts {
		items = append(items, countedKey{key, count})
	}
	slices.SortFunc(items, func(a, b countedKey) int {
		return cmp.Or(cmp.Compare(b.Count, a.Count), cmp.Compare(a.Key, b.Key))
	})
	return items[:min(n, len(items))]
}

```

### Print the report

Helpers sort the counts and write the report to any writer.

```bash {cont=true}
func writeCounts(w io.Writer, title string, items []countedKey) {
	tw := tabwriter.NewWriter(w, 0, 0, 2, ' ', 0)
	fmt.Fprintf(tw, "%s\tCOUNT\n", title)
	for _, item := range items {
		fmt.Fprintf(tw, "%s\t%d\n", item.Key, item.Count)
	}
	tw.Flush()
	fmt.Fprintln(w)
}

// Write prints the report.
func (r *Report) Write(w io.Writer, top int) {
	fmt.Fprintf(w, "entries: %d (skipped %d malformed)\n\n", r.Total, r.Skipped)
	if r.Total == 0 {
		return
	}
	sortedKeys := func(m map[string]int) []countedKey {
		keys := slices.Sorted(maps.Keys(m))
		items := make([]countedKey, len(keys))
		for i, key := range keys {
			items[i] = countedKey{key, m[key]}
		}
		return items
	}
	writeCounts(w, "LEVEL", sortedKeys(r.ByLevel))
	writeCounts(w, "STATUS", sortedKeys(r.ByClass))
	writeCounts(w, "TOP PATHS", topCounts(r.ByPath, top))
	durations := slices.Clone(r.Durations)
	slices.Sort(durations)
	fmt.Fprintf(w, "latency: p50=%v p95=%v max=%v\n", Percentile(durations, 50), Percentile(durations, 95), durations[len(durations)-1])
}

```

### Run: flags, input and exit codes

run parses the flags, chooses the input, and returns an exit code instead of calling os.Exit.

```bash {cont=true}
// run is the whole program. It returns the exit code.
func run(args []string, stdin io.Reader, stdout, stderr io.Writer) int {
	flags := flag.NewFlagSet("logstat", flag.ContinueOnError)
	flags.SetOutput(stderr)
	top := flags.Int("top", 3, "number of paths to show")
	minStatus := flags.Int("min-status", 0, "count only entries with at least this status")
	flags.Usage = func() {
		fmt.Fprintln(stderr, "usage: logstat [-top N] [-min-status CODE] [FILE]")
		flags.PrintDefaults()
	}
	if err := flags.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return 0
		}
		return 2
	}
	if *top < 1 || flags.NArg() > 1 {
		flags.Usage()
		return 2
	}
	input := stdin
	if flags.NArg() == 1 {
		file, err := os.Open(flags.Arg(0))
		if err != nil {
			fmt.Fprintf(stderr, "logstat: %v\n", err)
			return 1
		}
		defer file.Close()
		input = file
	}
	report, err := Analyze(input, *minStatus)
	if err != nil {
		fmt.Fprintf(stderr, "logstat: reading input: %v\n", err)
		return 1
	}
	report.Write(stdout, *top)
	return 0
}
GO

```

### Test parsing, analysis and percentiles

Table-driven tests check each part on a small sample.

```bash {cont=true}
cat > logstat_test.go <<'GO'
package main

import (
	"bytes"
	"errors"
	"strings"
	"testing"
	"time"
)

const sample = `# comment lines and blank lines are ignored

2025-01-15T10:00:01Z INFO GET /api/users 200 12ms
2025-01-15T10:00:02Z INFO GET /api/users 200 15ms
2025-01-15T10:00:03Z WARN GET /api/missing 404 3ms
2025-01-15T10:00:04Z ERROR POST /api/orders 500 480ms
this line is garbage
2025-01-15T10:00:05Z info get /health 200 1ms
`

func TestParseLine(t *testing.T) {
	entry, err := ParseLine("2025-01-15T10:00:01Z info GET /a 204 1.5ms")
	if err != nil || entry.Level != "INFO" || entry.Status != 204 || entry.Duration != 1500*time.Microsecond {
		t.Fatalf("ParseLine = %+v, %v", entry, err)
	}
	for _, bad := range []string{"", "too few fields", "yesterday INFO GET /a 200 1ms", "2025-01-15T10:00:01Z INFO GET /a abc 1ms", "2025-01-15T10:00:01Z INFO GET /a 700 1ms", "2025-01-15T10:00:01Z INFO GET /a 200 fast"} {
		if _, err := ParseLine(bad); !errors.Is(err, ErrMalformed) {
			t.Errorf("ParseLine(%q) error = %v, want ErrMalformed", bad, err)
		}
	}
}

```

### Test the analysis and percentiles

The next tests feed Analyze a sample, and check the percentile arithmetic.

```bash {cont=true}
func TestAnalyze(t *testing.T) {
	report, err := Analyze(strings.NewReader(sample), 0)
	if err != nil {
		t.Fatal(err)
	}
	if report.Total != 5 || report.Skipped != 1 {
		t.Errorf("total %d skipped %d, want 5 and 1", report.Total, report.Skipped)
	}
	if report.ByLevel["INFO"] != 3 || report.ByClass["2xx"] != 3 || report.ByPath["/api/users"] != 2 {
		t.Errorf("unexpected aggregates: %+v", report)
	}
	filtered, _ := Analyze(strings.NewReader(sample), 400)
	if filtered.Total != 2 {
		t.Errorf("min-status 400 counted %d entries, want 2", filtered.Total)
	}
}

func TestPercentile(t *testing.T) {
	values := []time.Duration{1, 2, 3, 4, 5, 6, 7, 8, 9, 10}
	if got := Percentile(values, 50); got != 5 {
		t.Errorf("p50 = %v, want 5", got)
	}
	if got := Percentile(values, 95); got != 10 {
		t.Errorf("p95 = %v, want 10", got)
	}
	if Percentile(nil, 50) != 0 {
		t.Error("an empty list has percentile 0")
	}
}

```

### Test the whole program and run it

A test drives run with fake input and output, and then the real binary runs on a sample log.

```bash {cont=true}
func TestRun(t *testing.T) {
	tests := []struct {
		name     string
		args     []string
		wantCode int
		wantOut  string
		wantErr  string
	}{
		{"report", nil, 0, "latency: p50=12ms p95=480ms max=480ms", ""},
		{"only errors", []string{"-min-status", "500"}, 0, "entries: 1 ", ""},
		{"bad flag", []string{"-top", "zero"}, 2, "", "invalid value"},
		{"zero top", []string{"-top", "0"}, 2, "", "usage:"},
		{"too many files", []string{"a", "b"}, 2, "", "usage:"},
		{"missing file", []string{"/no/such/file.log"}, 1, "", "no such file"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			var stdout, stderr bytes.Buffer
			code := run(tt.args, strings.NewReader(sample), &stdout, &stderr)
			if code != tt.wantCode {
				t.Errorf("exit code = %d, want %d (stderr: %s)", code, tt.wantCode, stderr.String())
			}
			if !strings.Contains(stdout.String(), tt.wantOut) {
				t.Errorf("stdout = %q, want it to contain %q", stdout.String(), tt.wantOut)
			}
			if !strings.Contains(stderr.String(), tt.wantErr) {
				t.Errorf("stderr = %q, want it to contain %q", stderr.String(), tt.wantErr)
			}
		})
	}
}
GO

gofmt -l . | sed 's/^/unformatted: /'
go vet ./...
echo "--- go test"
go test -race -count=1 ./... | sed -E 's/[[:space:]]+[0-9.]+s$//'

cat > sample.log <<'LOG'
# access log, January 15
2025-01-15T10:00:01Z INFO GET /api/users 200 12ms
2025-01-15T10:00:02Z INFO GET /api/users 200 15ms
2025-01-15T10:00:03Z INFO GET /api/users/7 200 9ms
2025-01-15T10:00:04Z WARN GET /api/missing 404 3ms
2025-01-15T10:00:05Z ERROR POST /api/orders 500 480ms
2025-01-15T10:00:06Z INFO POST /api/orders 201 95ms
this line is garbage
2025-01-15T10:00:07Z INFO GET /health 200 1ms
2025-01-15T10:00:08Z INFO GET /api/users 200 14ms
2025-01-15T10:00:09Z ERROR GET /api/report 503 2100ms
LOG
go build -o logstat .
echo "--- ./logstat sample.log"
./logstat sample.log
echo "--- ./logstat -top 1 -min-status 400 < sample.log"
./logstat -top 1 -min-status 400 < sample.log
echo "--- errors and exit codes"
./logstat nope.log 2>&1 || echo "exit code: $?"
./logstat -top 0 2>&1 | head -1 || true
./logstat -top 0 > /dev/null 2>&1 || echo "exit code: $?"
```

```text {filename="Output"}
--- go test
ok  	example.com/logstat
--- ./logstat sample.log
entries: 9 (skipped 1 malformed)

LEVEL  COUNT
ERROR  2
INFO   6
WARN   1

STATUS  COUNT
2xx     6
4xx     1
5xx     2

TOP PATHS     COUNT
/api/users    3
/api/orders   2
/api/missing  1

latency: p50=14ms p95=2.1s max=2.1s
--- ./logstat -top 1 -min-status 400 < sample.log
entries: 3 (skipped 1 malformed)

LEVEL  COUNT
ERROR  2
WARN   1

STATUS  COUNT
4xx     1
5xx     2

TOP PATHS     COUNT
/api/missing  1

latency: p50=480ms p95=2.1s max=2.1s
--- errors and exit codes
logstat: open nope.log: no such file or directory
exit code: 1
usage: logstat [-top N] [-min-status CODE] [FILE]
exit code: 2
```

Read the results:
- `ParseLine` returns an error that wraps `ErrMalformed` with the reason, so `Analyze` can count and skip, and the tests use `errors.Is`.
- `Analyze` takes an `io.Reader`: the tests pass a string, the program passes a file or standard input. It does not know the difference.
- The table is sorted: levels and classes alphabetically, paths by count and then name. **Maps have a random order**, so the output sorts before printing, which is what makes it testable and repeatable.
- `run` returns codes. A missing file is `1`, a usage mistake is `2`, and messages go to **stderr**, so the report on stdout can be piped to another program.
- The test file ran with the race detector and passed. `go vet` and `gofmt` found nothing.

{{< part "ops" "What would a production version need" >}}

- **Large inputs.** `bufio.Scanner` reads line by line, so memory does not grow with the file. Its default limit is 64 KB per line. Call `scanner.Buffer` to raise it, and check `scanner.Err()`, as `Analyze` does.
- **Latency percentiles need all the values.** This version keeps every duration in memory. For billions of lines use a histogram or a streaming estimator (t-digest).
- **Parse once, in the right place.** Parsing a time you never use costs CPU. Parse only the fields that the report needs when speed matters, and benchmark first.
- **Compressed and rotated logs.** Accept `.gz` input with `compress/gzip` wrapped around the file, still behind an `io.Reader`.
- **Concurrency is possible and often not worth it.** The work is mostly parsing, and one goroutine usually keeps up with a disk. The next project shows when a worker pool pays off.
- **Stable output is a feature.** Scripts parse your output. Sorting, fixed column names and a documented exit code make the tool a safe building block. Add a `-json` flag when machines are the main reader.
- **Version the binary.** Set a version at build time with `-ldflags "-X main.version=1.2.0"` and print it with `-version`.

{{< part "impact" "What you can do now" >}}

- Structure a command-line tool as a small `main` and a testable `run` function with injected input and output.
- Parse, aggregate and report data with maps, sorting, errors and `text/tabwriter`.
- Use flags, stderr and exit codes the way Unix tools do, and test them.

{{< callout type="exercise" title="Exercise: Add a method filter" >}}
A `-method post` flag for logstat needs a filter that counts only the entries with a given HTTP method, ignoring case. Write that filter as `Analyze(r io.Reader, method string) (int, error)`: it reads lines of the form `GET /path`, skips blank or short lines, counts the lines whose first field matches `method` (case-insensitive), and counts every line when `method` is empty. Write a table-driven test for it. Then list the **three** places of logstat that the real change would touch.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```bash {check=true}
set -e
mkdir logstat-extension && cd logstat-extension
go mod init example.com/ext > /dev/null 2>&1
cat > main.go <<'GO'
package main

import (
	"fmt"
	"io"
	"os"
	"strings"
)

// Analyze counts entries, optionally only for one method.
func Analyze(r io.Reader, method string) (int, error) {
	data, err := io.ReadAll(r)
	if err != nil {
		return 0, err
	}
	count := 0
	for _, line := range strings.Split(strings.TrimSpace(string(data)), "\n") {
		fields := strings.Fields(line)
		if len(fields) < 2 {
			continue
		}
		if method != "" && !strings.EqualFold(fields[0], method) {
			continue
		}
		count++
	}
	return count, nil
}

func main() {
	count, _ := Analyze(os.Stdin, "")
	fmt.Println(count)
}
GO
cat > main_test.go <<'GO'
package main

import (
	"strings"
	"testing"
)

func TestMethodFilter(t *testing.T) {
	input := "GET /a\nPOST /b\npost /c\nGET /d\n"
	tests := []struct {
		method string
		want   int
	}{{"", 4}, {"POST", 2}, {"post", 2}, {"DELETE", 0}}
	for _, tt := range tests {
		got, err := Analyze(strings.NewReader(input), tt.method)
		if err != nil || got != tt.want {
			t.Errorf("Analyze(method %q) = %d, %v; want %d", tt.method, got, err, tt.want)
		}
	}
}
GO
go vet ./... && go test -count=1 ./... > /dev/null && echo "ok: the method filter works"
```

In logstat, the three places are: the **flag definition** in `run` (`flags.String("method", ...)`), the **signature of `Analyze`** (it needs the method to filter by), and the **loop body** in `Analyze` that skips non-matching entries. The test table in `TestRun` gets one more row.

</details>

{{< quiz id="proj1" q="Why does the program have a run function that takes stdin, stdout and stderr as parameters?" options="Tests can call it with fake input and output and check the exit code|It makes the program run faster|The flag package requires it" answer="0" explain="Injecting the streams and arguments keeps main trivial and lets tests run the whole program in memory, without starting a process." >}}

**Further reading**

- [Package flag](https://pkg.go.dev/flag)
- [Package text/tabwriter](https://pkg.go.dev/text/tabwriter)
- [Go Blog: Testable Examples in Go](https://go.dev/blog/examples)
