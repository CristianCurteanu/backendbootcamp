---
title: "bufio and Text Processing"
linkTitle: "bufio and Text Processing"
description: "Process text streams efficiently with bufio.Scanner and bufio.Reader, write custom split functions, buffer output with bufio.Writer, and handle long lines."
weight: 3
---

{{< part "concept" "Buffering and splitting" >}}

Reading a file byte by byte, or writing each small piece to a socket, makes a system call every time, which is slow. The **`bufio`** package wraps a reader or writer with a **buffer** and adds convenient methods.
- **`bufio.Scanner`** splits input into **tokens**: lines by default (`ScanLines`), or words (`ScanWords`), runes or bytes. You loop with `for scanner.Scan()`, read `scanner.Text()` or `scanner.Bytes()`, and check **`scanner.Err()`** at the end. A custom **split function** can split on any rule, such as commas or a record format.
- The scanner's token limit is **64 KB** by default. A longer line stops the scan with `bufio.ErrTooLong`. Raise it with `scanner.Buffer(buf, max)`.
- **`bufio.Reader`** adds `ReadString(delim)`, `ReadBytes`, `ReadRune` and `Peek`. Use it when a line can be arbitrarily long, or when you need to look ahead.
- **`bufio.Writer`** collects small writes and sends them in big chunks. You **must call `Flush`** at the end. Data that is still in the buffer is lost if you forget.
- `fmt.Fscan`, `fmt.Fscanf` and `fmt.Fprintf` work with any reader and writer.

A buffered reader reads big chunks from the source and hands out lines or tokens, which saves system calls.

```mermaid
flowchart LR
  F["File or socket"] -->|"large reads (4 KB)"| B["bufio buffer"] -->|"Scan: one line at a time"| L["Your loop"]
```

{{< part "code" "Lines, words, custom splits, long lines and a buffered writer" >}}

### A custom split function

A SplitFunc tells a Scanner how to cut the input into tokens.

```go {output=auto}
package main

import (
	"bufio"
	"bytes"
	"errors"
	"fmt"
	"io"
	"slices"
	"strings"
)

// splitCommas is a bufio.SplitFunc that returns the comma-separated fields.
func splitCommas(data []byte, atEOF bool) (advance int, token []byte, err error) {
	if i := bytes.IndexByte(data, ','); i >= 0 {
		return i + 1, bytes.TrimSpace(data[:i]), nil
	}
	if atEOF && len(data) > 0 {
		return len(data), bytes.TrimSpace(data), nil // the last field has no comma after it
	}
	return 0, nil, nil // request more data
}

```

### Scan lines, words and fields

The Scanner reads lines, words, or tokens from any reader.

```go {cont=true}
func main() {
	text := "alpha beta\n\ngamma\ndelta epsilon zeta\n"

	lines := bufio.NewScanner(strings.NewReader(text))
	var linesRead []string
	for lines.Scan() {
		linesRead = append(linesRead, lines.Text())
	}
	fmt.Printf("lines: %q\n", linesRead)

	words := bufio.NewScanner(strings.NewReader(text))
	words.Split(bufio.ScanWords)
	count := 0
	for words.Scan() {
		count++
	}
	fmt.Println("words:", count)

	fields := bufio.NewScanner(strings.NewReader("red, green ,blue,  , yellow"))
	fields.Split(splitCommas)
	var colors []string
	for fields.Scan() {
		colors = append(colors, fields.Text())
	}
	fmt.Printf("custom split: %q\n", colors)

```

### Long lines and the Reader

This continues inside the function above. The Scanner has a line length limit, and a Reader handles longer lines and single runes.

```go {cont=true}
	long := strings.Repeat("x", 70*1024)
	small := bufio.NewScanner(strings.NewReader("short\n" + long + "\n"))
	for small.Scan() {
	}
	fmt.Println("default limit:", small.Err(), "| is ErrTooLong:", errors.Is(small.Err(), bufio.ErrTooLong))

	big := bufio.NewScanner(strings.NewReader("short\n" + long + "\n"))
	big.Buffer(make([]byte, 0, 64*1024), 1024*1024)
	longest := 0
	for big.Scan() {
		longest = max(longest, len(big.Bytes()))
	}
	fmt.Println("with a 1 MiB limit the longest line is", longest, "bytes, error:", big.Err())

	reader := bufio.NewReader(strings.NewReader("first line\nsecond line without a newline"))
	for {
		line, err := reader.ReadString('\n')
		fmt.Printf("ReadString: %q err=%v\n", line, err)
		if err == io.EOF {
			break
		}
	}
	peeker := bufio.NewReader(strings.NewReader("#comment"))
	first, _ := peeker.Peek(1)
	fmt.Printf("Peek sees %q without consuming it\n", first)

```

### Buffered writers and a word count

This continues inside the function above. A Writer batches small writes, and a small program counts word frequencies.

```go {cont=true}
	var destination bytes.Buffer
	writer := bufio.NewWriter(&destination)
	fmt.Fprint(writer, "buffered text")
	fmt.Printf("before Flush the destination has %d bytes\n", destination.Len())
	writer.Flush()
	fmt.Printf("after Flush it has %d bytes\n", destination.Len())

	freq := map[string]int{}
	counter := bufio.NewScanner(strings.NewReader("the cat the dog the end"))
	counter.Split(bufio.ScanWords)
	for counter.Scan() {
		freq[counter.Text()]++
	}
	keys := make([]string, 0, len(freq))
	for k := range freq {
		keys = append(keys, k)
	}
	slices.Sort(keys)
	for _, k := range keys {
		fmt.Printf("%s=%d ", k, freq[k])
	}
	fmt.Println()
}
```

```text {filename="Output"}
lines: ["alpha beta" "" "gamma" "delta epsilon zeta"]
words: 6
custom split: ["red" "green" "blue" "yellow"]
default limit: bufio.Scanner: token too long | is ErrTooLong: true
with a 1 MiB limit the longest line is 71680 bytes, error: <nil>
ReadString: "first line\n" err=<nil>
ReadString: "second line without a newline" err=EOF
Peek sees "#" without consuming it
before Flush the destination has 0 bytes
after Flush it has 13 bytes
cat=1 dog=1 end=1 the=3 
```

Read the results:
- The default scanner returned four lines, including an empty one. `ScanWords` ignored the blank line and counted six words.
- The custom split function trimmed the spaces, handled the final field that has no comma after it, and dropped the field that contained only spaces: `bytes.TrimSpace` returned a `nil` token, which the scanner skips. A split function returns how many bytes it consumed (`advance`), the token and an error, and asks for more data with `0, nil, nil`.
- A line of 70 KB failed the default scanner with `bufio.Scanner: token too long`, and succeeded with a larger limit. **Always check `Err()`**, or you silently stop reading.
- `ReadString` returns the text **and** the error together. At the end it returned the final line without a newline and `io.EOF`.
- `bufio.Writer` held the text until `Flush`. Before the flush, the destination was empty.

{{< part "ops" "Text I/O in production" >}}

- **Check `scanner.Err()` every time.** A loop that ends silently because of a long line or a read error hides data loss.
- **Set the buffer limit on purpose.** A limit of 1 MiB per line for trusted logs is fine. For untrusted input choose a small limit, so that one line cannot use all the memory. For unbounded lines use `bufio.Reader` and your own limit.
- **`Scanner.Bytes()` is valid only until the next `Scan`.** Copy it (`slices.Clone`) if you keep it, or use `Text()`, which allocates a string.
- **Always `Flush` a `bufio.Writer`, and check its error.** Use `defer`, but also check the returned error for important output. Writing to `os.Stdout` through a `bufio.Writer` is much faster for large output, and the flush must happen before `os.Exit`.
- **Do not buffer interactive output.** A prompt that waits for the user must be flushed (or not buffered), or the user sees nothing.
- **Windows line endings.** `ScanLines` removes `\r\n` and `\n`. A bare `ReadString('\n')` keeps the `\r`, so trim it.
- **Large inputs: stream.** `Scanner` over a file uses constant memory. `os.ReadFile` plus `strings.Split` uses memory proportional to the file.
- **Parse with the standard tools first.** `strings.Cut`, `Fields` and `strconv` are faster and clearer than regular expressions for simple formats.

{{< part "impact" "What you can do now" >}}

- Read text by lines, words or custom tokens with `bufio.Scanner`, and raise its limit safely.
- Use `bufio.Reader` for long lines and look-ahead, and `bufio.Writer` with `Flush`.
- Write a custom split function, and avoid the silent-failure traps of scanners.

{{< callout type="exercise" title="Exercise: Parse a key-value config" >}}
Write `ParseConfig(r io.Reader) (map[string]string, error)` for lines such as `name = demo`. Ignore blank lines and lines that start with `#`. Trim spaces around keys and values. A line without `=`, or with an empty key, returns an error that mentions the **line number**. A repeated key returns an error too. Test valid input, comments, errors with line numbers, duplicates and a very long line.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"bufio"
	"fmt"
	"io"
	"maps"
	"strings"
	"testing"
)

func ParseConfig(r io.Reader) (map[string]string, error) {
	config := map[string]string{}
	scanner := bufio.NewScanner(r)
	for lineNumber := 1; scanner.Scan(); lineNumber++ {
		line := strings.TrimSpace(scanner.Text())
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		key, value, found := strings.Cut(line, "=")
		key = strings.TrimSpace(key)
		if !found || key == "" {
			return nil, fmt.Errorf("line %d: expected key = value, got %q", lineNumber, line)
		}
		if _, exists := config[key]; exists {
			return nil, fmt.Errorf("line %d: duplicate key %q", lineNumber, key)
		}
		config[key] = strings.TrimSpace(value)
	}
	if err := scanner.Err(); err != nil {
		return nil, fmt.Errorf("reading config: %w", err)
	}
	return config, nil
}

func TestParseConfig(t *testing.T) {
	input := "# server\nname = demo\n\nport=8080\n  path = a=b  \n"
	got, err := ParseConfig(strings.NewReader(input))
	want := map[string]string{"name": "demo", "port": "8080", "path": "a=b"}
	if err != nil || !maps.Equal(got, want) {
		t.Fatalf("ParseConfig = %v, %v; want %v", got, err, want)
	}
}

func TestParseConfigErrors(t *testing.T) {
	tests := []struct {
		name, input, wantInError string
	}{
		{"no equals sign", "a=1\nbroken line\n", "line 2"},
		{"empty key", "=value\n", "line 1"},
		{"duplicate", "a=1\nb=2\na=3\n", "line 3"},
		{"line too long", "x=" + strings.Repeat("y", 70*1024) + "\n", "token too long"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			_, err := ParseConfig(strings.NewReader(tt.input))
			if err == nil || !strings.Contains(err.Error(), tt.wantInError) {
				t.Errorf("error = %v, want it to mention %q", err, tt.wantInError)
			}
		})
	}
}
```

</details>

{{< quiz id="buf1" q="What must you do after the last write to a bufio.Writer?" options="Call Flush, or buffered data may never reach the destination|Close the underlying file twice|Nothing, it writes immediately" answer="0" explain="A bufio.Writer keeps data in memory until the buffer is full or Flush is called. Forgetting Flush loses the tail of the output." >}}

**Further reading**

- [Package bufio](https://pkg.go.dev/bufio)
- [Package text/tabwriter](https://pkg.go.dev/text/tabwriter)
- [Go Blog: Strings, bytes, runes and characters](https://go.dev/blog/strings)
