---
title: "Project: A Concurrent File Processor"
linkTitle: "Project: A Concurrent File Processor"
description: "Build a tool that walks a directory and counts lines, words and bytes in many files with a bounded worker pool, per-file errors and cancellation."
weight: 3
---

{{< part "concept" "What we are building" >}}

**wordstat** walks a directory tree, finds text files by extension, and counts **lines, words and bytes** in each. It is a stand-in for any batch job that processes many independent files: indexing, checksums, validation, format conversion.

The problem has the structure where concurrency helps: many **independent** units of work, each dominated by **I/O**. A single goroutine waits for the disk and does nothing else. A **bounded worker pool** keeps several files in progress. The design follows the rules from the concurrency module:
- **Bound the concurrency.** A fixed number of workers (a flag, default the number of CPUs), not one goroutine per file.
- **Results keep the input order.** Each worker writes the result into its **own index** of a slice. Output is sorted by path, and does not depend on which worker finished first.
- **One bad file must not stop the run.** Errors are stored per file, reported at the end, and reflected in the exit code.
- **Cancellation works.** The pool takes a `context.Context` and stops starting new files when it ends. `main` cancels it on `Ctrl+C`.
- **Walk first, then process.** Listing files is fast. The slow part is reading them. This also makes the work list testable.

Files are fed to a pool of workers, each counts words, and the partial counts are merged into one total.

```mermaid
flowchart LR
  F["File list"] --> J(("jobs")) --> W["N workers: read and count"] --> R(("results")) --> M["Merge counts"] --> O["Sorted report"]
```

{{< part "code" "The module, its tests, and a run" >}}

### Describe the result and find files

FileStats holds one file's numbers, and FindFiles walks a tree for files with the wanted extensions.

```bash {output=auto}
set -e
mkdir wordstat && cd wordstat
go mod init example.com/wordstat > /dev/null 2>&1

cat > wordstat.go <<'GO'
package main

import (
	"bufio"
	"context"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"sync"
	"text/tabwriter"
)

// FileStats is the result for one file.
type FileStats struct {
	Path  string
	Lines int
	Words int
	Bytes int
	Err   error
}

// FindFiles returns the files below root that have one of the extensions, sorted.
func FindFiles(root string, extensions []string) ([]string, error) {
	var paths []string
	err := filepath.WalkDir(root, func(path string, entry fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if entry.IsDir() {
			return nil
		}
		if slices.Contains(extensions, filepath.Ext(path)) {
			paths = append(paths, path)
		}
		return nil
	})
	slices.Sort(paths)
	return paths, err
}

```

### Count one file

CountFile reads a file once and counts its lines, words and bytes.

```bash {cont=true}
// CountFile reads one file and counts its lines, words and bytes.
func CountFile(path string) FileStats {
	stats := FileStats{Path: path}
	file, err := os.Open(path)
	if err != nil {
		stats.Err = err
		return stats
	}
	defer file.Close()

	reader := bufio.NewReader(file)
	for {
		line, err := reader.ReadString('\n')
		stats.Bytes += len(line)
		stats.Words += len(strings.Fields(line))
		if strings.HasSuffix(line, "\n") {
			stats.Lines++
		} else if line != "" {
			stats.Lines++ // a last line without a newline
		}
		if err == io.EOF {
			return stats
		}
		if err != nil {
			stats.Err = err
			return stats
		}
	}
}

```

### Process files with a bounded worker pool

Process runs at most a fixed number of goroutines and keeps the results in input order.

```bash {cont=true}
// Process counts all files with at most workers goroutines. The result has one entry per path,
// in the order of paths. Files that were not started before ctx ended get ctx.Err().
func Process(ctx context.Context, paths []string, workers int) []FileStats {
	workers = max(1, min(workers, len(paths)))
	results := make([]FileStats, len(paths))
	indexes := make(chan int)
	var wg sync.WaitGroup
	for range workers {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := range indexes {
				results[i] = CountFile(paths[i]) // each goroutine writes only its own index
			}
		}()
	}
feed:
	for i := range paths {
		select {
		case indexes <- i:
		case <-ctx.Done():
			for j := i; j < len(paths); j++ {
				results[j] = FileStats{Path: paths[j], Err: ctx.Err()}
			}
			break feed
		}
	}
	close(indexes)
	wg.Wait()
	return results
}

```

### Report the results

Report writes a table and returns the number of failed files.

```bash {cont=true}
// Report writes the table and returns the number of failed files.
func Report(w io.Writer, root string, results []FileStats) int {
	tw := tabwriter.NewWriter(w, 0, 0, 2, ' ', tabwriter.AlignRight)
	fmt.Fprintln(tw, "FILE\tLINES\tWORDS\tBYTES\t")
	var total FileStats
	failed := 0
	for _, r := range results {
		name, _ := filepath.Rel(root, r.Path)
		if r.Err != nil {
			failed++
			continue
		}
		fmt.Fprintf(tw, "%s\t%d\t%d\t%d\t\n", filepath.ToSlash(name), r.Lines, r.Words, r.Bytes)
		total.Lines += r.Lines
		total.Words += r.Words
		total.Bytes += r.Bytes
	}
	fmt.Fprintf(tw, "TOTAL\t%d\t%d\t%d\t\n", total.Lines, total.Words, total.Bytes)
	tw.Flush()
	for _, r := range results {
		if r.Err != nil {
			name, _ := filepath.Rel(root, r.Path)
			fmt.Fprintf(w, "error: %s: %v\n", filepath.ToSlash(name), r.Err)
		}
	}
	return failed
}
GO

```

### Wire the flags and signals in main

main parses the flags, finds the files, handles Ctrl+C through a context, and prints the report.

```bash {cont=true}
cat > main.go <<'GO'
package main

import (
	"context"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"runtime"
	"strings"
)

func main() {
	workers := flag.Int("workers", runtime.NumCPU(), "number of files processed at the same time")
	extensions := flag.String("ext", ".txt,.md", "comma-separated file extensions")
	flag.Parse()
	if flag.NArg() != 1 || *workers < 1 {
		fmt.Fprintln(os.Stderr, "usage: wordstat [-workers N] [-ext .txt,.md] DIR")
		os.Exit(2)
	}
	root := flag.Arg(0)

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()

	paths, err := FindFiles(root, strings.Split(*extensions, ","))
	if err != nil {
		fmt.Fprintln(os.Stderr, "wordstat:", err)
		os.Exit(1)
	}
	results := Process(ctx, paths, *workers)
	if Report(os.Stdout, root, results) > 0 {
		os.Exit(1)
	}
}
GO

```

### Test counting and finding files

Helpers build a file tree in a temporary directory, and the first tests use it.

```bash {cont=true}
cat > wordstat_test.go <<'GO'
package main

import (
	"context"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
)

func writeTree(t *testing.T, files map[string]string) string {
	t.Helper()
	root := t.TempDir()
	for name, content := range files {
		path := filepath.Join(root, name)
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	return root
}

func TestCountFile(t *testing.T) {
	root := writeTree(t, map[string]string{
		"a.txt":     "one two\nthree\n",
		"nolast.md": "alpha beta gamma",
		"empty.txt": "",
	})
	tests := []struct {
		name                string
		lines, words, bytes int
	}{{"a.txt", 2, 3, 14}, {"nolast.md", 1, 3, 16}, {"empty.txt", 0, 0, 0}}
	for _, tt := range tests {
		got := CountFile(filepath.Join(root, tt.name))
		if got.Err != nil || got.Lines != tt.lines || got.Words != tt.words || got.Bytes != tt.bytes {
			t.Errorf("CountFile(%s) = %+v, want %d lines, %d words, %d bytes", tt.name, got, tt.lines, tt.words, tt.bytes)
		}
	}
	if CountFile(filepath.Join(root, "missing.txt")).Err == nil {
		t.Error("a missing file must report an error")
	}
}

```

### Test finding files

A second test checks that FindFiles filters by extension and returns sorted paths.

```bash {cont=true}
func TestFindFiles(t *testing.T) {
	root := writeTree(t, map[string]string{"b.txt": "", "sub/a.md": "", "sub/skip.go": "", "sub/deep/c.txt": ""})
	paths, err := FindFiles(root, []string{".txt", ".md"})
	if err != nil {
		t.Fatal(err)
	}
	var relative []string
	for _, p := range paths {
		rel, _ := filepath.Rel(root, p)
		relative = append(relative, filepath.ToSlash(rel))
	}
	if !slices.Equal(relative, []string{"b.txt", "sub/a.md", "sub/deep/c.txt"}) {
		t.Errorf("paths = %v", relative)
	}
}

```

### Test the worker pool

The pool gives the same answer for any worker count, handles cancellation, and handles an empty input.

```bash {cont=true}
func TestProcessIsDeterministicForAnyWorkerCount(t *testing.T) {
	files := map[string]string{}
	for i := 0; i < 40; i++ {
		files[filepath.Join("d", strings.Repeat("x", i%3), "f"+string(rune('a'+i%26))+string(rune('a'+i/26))+".txt")] = strings.Repeat("word ", i) + "\n"
	}
	root := writeTree(t, files)
	paths, _ := FindFiles(root, []string{".txt"})
	want := Process(context.Background(), paths, 1)
	for _, workers := range []int{2, 8, 100} {
		got := Process(context.Background(), paths, workers)
		if !slices.EqualFunc(got, want, func(a, b FileStats) bool {
			return a.Path == b.Path && a.Lines == b.Lines && a.Words == b.Words && a.Bytes == b.Bytes
		}) {
			t.Fatalf("results with %d workers differ from the sequential run", workers)
		}
	}
}

func TestProcessCanceled(t *testing.T) {
	root := writeTree(t, map[string]string{"a.txt": "x\n", "b.txt": "y\n"})
	paths, _ := FindFiles(root, []string{".txt"})
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	for _, result := range Process(ctx, paths, 2) {
		if result.Err == nil && result.Lines == 0 {
			t.Errorf("%s: neither counted nor marked as canceled", result.Path)
		}
	}
}

func TestProcessEmpty(t *testing.T) {
	if got := Process(context.Background(), nil, 4); len(got) != 0 {
		t.Errorf("no files should give no results, got %d", len(got))
	}
}
GO

```

### Run it on a directory of files

Create sample files and run the finished tool.

```bash {cont=true}
gofmt -l . | sed 's/^/unformatted: /'
go vet ./...
echo "--- go test -race"
go test -race -count=1 ./... | sed -E 's/[[:space:]]+[0-9.]+s$//'

echo "--- a directory to process"
mkdir -p data/notes data/archive
printf 'the quick brown fox\njumps over\nthe lazy dog\n' > data/story.txt
printf '# Title\n\nSome words here and there.\n' > data/notes/readme.md
printf 'no newline at the end' > data/notes/tail.txt
printf 'ignored: not a text extension\n' > data/archive/old.log
ln -s /no/such/target data/broken.txt
go build -o wordstat .
./wordstat -workers 4 data || echo "exit code: $?"
echo "--- only markdown"
./wordstat -ext .md data
```

```text {filename="Output"}
--- go test -race
ok  	example.com/wordstat
--- a directory to process
             FILE  LINES  WORDS  BYTES
  notes/readme.md      3      7     36
   notes/tail.txt      1      5     21
        story.txt      3      9     44
            TOTAL      7     21    101
error: broken.txt: open data/broken.txt: no such file or directory
exit code: 1
--- only markdown
             FILE  LINES  WORDS  BYTES
  notes/readme.md      3      7     36
            TOTAL      3      7     36
```

Read the results:
- `Process` takes the number of workers as a parameter, and the test proves that **1, 2, 8 and 100 workers give the same results**. The output does not depend on scheduling, because each result goes to its own slot.
- The dangling symlink `broken.txt` was found by the walk and failed to open. Its error was printed **after** the table, the other files were still counted, and the exit code was `1`.
- A last line without a newline counts as a line, and the tests pin down these edge cases: an empty file, no trailing newline and a missing file.
- A canceled context marks the files that were not started, instead of leaving silent zero results.
- The run used the race detector and `go vet`, and the files that the tool ignored (`old.log`) never appeared.

{{< part "ops" "Batch jobs in production" >}}

- **Pick the worker count from the bottleneck.** For file reading on a local SSD, a few workers saturate the disk. For network storage or APIs, more workers hide latency up to the limit of the service. Start with `runtime.NumCPU()` and measure.
- **Never ignore per-item errors, and never let one stop the batch** unless the job requires all-or-nothing. Report them, set the exit code, and make the output machine-readable if scripts consume it.
- **Make the job resumable.** For long runs, write progress and results as you go, and skip what was done on restart. Idempotent steps make retries safe.
- **Limit memory per worker.** `ReadString` on a file with a gigantic line holds the whole line. For untrusted files, read in bounded chunks with `bufio.Scanner` and a maximum size, or `io.LimitReader`.
- **Walk carefully.** `filepath.WalkDir` does not follow symlinks, which prevents loops. Decide what to do with special files (devices, sockets), and with files that change during the walk.
- **Report totals, and keep detailed logs separate.** A summary for people, a structured log (`log/slog`) for machines.
- **Handle `Ctrl+C` and `SIGTERM`.** `signal.NotifyContext` turns a signal into a canceled context, and the pool stops cleanly. A job that ignores the signal is killed in the middle of a write.
- **Test with many sizes of input and worker counts.** The race detector, and a test that compares a parallel run with a sequential run, catch most concurrency mistakes in this kind of tool.

{{< part "impact" "What you can do now" >}}

- Walk a directory tree, process files with a bounded worker pool and collect results in a stable order.
- Report per-file errors without stopping the run, and wire a signal to context cancellation.
- Test concurrent code for determinism with the race detector.

{{< callout type="exercise" title="Exercise: Add a checksum column" >}}
Write `Checksum(path string) (string, error)` that returns the SHA-256 of a file as a hex string, reading the file as a **stream** (not with `os.ReadFile`). Then write `ChecksumAll(ctx context.Context, paths []string, workers int) ([]string, []error)` with the same index-slot idea: the two returned slices are aligned with `paths`, and a canceled context marks the remaining paths with its error. Test with known hashes (`"abc"` is `ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad`), an empty file (`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`) and a missing file.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true race=true}
package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"io"
	"os"
	"path/filepath"
	"sync"
	"testing"
)

func Checksum(path string) (string, error) {
	file, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer file.Close()
	hash := sha256.New()
	if _, err := io.Copy(hash, file); err != nil { // streams the file in small chunks
		return "", err
	}
	return hex.EncodeToString(hash.Sum(nil)), nil
}

func ChecksumAll(ctx context.Context, paths []string, workers int) ([]string, []error) {
	sums := make([]string, len(paths))
	errs := make([]error, len(paths))
	workers = max(1, min(workers, len(paths)))
	jobs := make(chan int)
	var wg sync.WaitGroup
	for range workers {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := range jobs {
				sums[i], errs[i] = Checksum(paths[i])
			}
		}()
	}
	for i := range paths {
		select {
		case jobs <- i:
		case <-ctx.Done():
			for j := i; j < len(paths); j++ {
				errs[j] = ctx.Err()
			}
			close(jobs)
			wg.Wait()
			return sums, errs
		}
	}
	close(jobs)
	wg.Wait()
	return sums, errs
}

func TestChecksumAll(t *testing.T) {
	dir := t.TempDir()
	abc := filepath.Join(dir, "abc.txt")
	empty := filepath.Join(dir, "empty.txt")
	missing := filepath.Join(dir, "missing.txt")
	os.WriteFile(abc, []byte("abc"), 0o600)
	os.WriteFile(empty, nil, 0o600)

	sums, errs := ChecksumAll(context.Background(), []string{abc, empty, missing}, 2)
	if sums[0] != "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad" || errs[0] != nil {
		t.Errorf("abc: %q, %v", sums[0], errs[0])
	}
	if sums[1] != "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855" || errs[1] != nil {
		t.Errorf("empty: %q, %v", sums[1], errs[1])
	}
	if errs[2] == nil || sums[2] != "" {
		t.Errorf("missing: %q, %v", sums[2], errs[2])
	}

	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	sums, errs = ChecksumAll(ctx, []string{abc, empty}, 1)
	for i := range sums {
		if sums[i] == "" && errs[i] == nil {
			t.Errorf("path %d: neither a checksum nor an error after cancellation", i)
		}
	}
}
```

</details>

{{< quiz id="proj3" q="Why does each worker write its result to its own index of a shared slice?" options="Different indexes do not conflict, so there is no data race, and the order stays the same|Slices are faster than channels|The race detector requires it" answer="0" explain="Writes to different elements of a slice are independent, so they need no lock. The index also keeps the result in input order whatever the finishing order." >}}

**Further reading**

- [Package io/fs: WalkDir](https://pkg.go.dev/io/fs#WalkDir)
- [Package path/filepath](https://pkg.go.dev/path/filepath)
- [Go Blog: Go Concurrency Patterns: Pipelines and cancellation](https://go.dev/blog/pipelines)
