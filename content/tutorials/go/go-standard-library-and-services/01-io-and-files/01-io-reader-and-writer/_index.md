---
title: "io.Reader and io.Writer"
linkTitle: "io.Reader and io.Writer"
description: "Learn the two interfaces behind Go I/O, compose readers and writers with Copy, TeeReader, MultiWriter, LimitReader and Pipe, and write your own."
weight: 1
---

{{< part "concept" "Two interfaces that connect everything" >}}

Almost all input and output in Go is built on two one-method interfaces from the `io` package:

```text
type Reader interface { Read(p []byte) (n int, err error) }
type Writer interface { Write(p []byte) (n int, err error) }
```

Files, network connections, HTTP request and response bodies, compressors, hash functions, buffers and strings all implement them. A function that accepts an `io.Reader` works with all of them, and tests can pass a string.

The **`Read` contract** has details that cause real bugs:
- `Read` fills **up to** `len(p)` bytes and returns how many it wrote in `n`. It may return **fewer** than asked, even when more data will come.
- It returns `io.EOF` as the error when the data has ended. It may return `n > 0` **together with** an error (including `io.EOF`), so process the `n` bytes **before** looking at the error.
- A `Reader` returns `0, nil` only in rare cases. Callers should not treat it as the end.

You rarely call `Read` yourself. You use the helpers that implement the loop correctly:
- **`io.Copy(dst, src)`** streams from a reader to a writer in small chunks, without loading everything.
- **`io.ReadAll(r)`** reads to the end into memory. Use it only for data you trust to be small.
- **`io.LimitReader(r, n)`** stops after `n` bytes. **`io.TeeReader(r, w)`** copies what is read to a writer. **`io.MultiWriter(a, b)`** writes to several writers. **`io.MultiReader`** concatenates readers. **`io.Pipe()`** connects a writer to a reader in memory, between goroutines.

Readers and writers compose like pipes, so the same code works for files, network connections and memory.

```mermaid
flowchart LR
  S["Source: file, socket, string"] -->|"io.Reader"| T["Wrappers: LimitReader, gzip, TeeReader"] -->|"io.Copy"| D["Destination: io.Writer (file, HTTP response)"]
```

{{< part "code" "Compose readers and writers" >}}

### Wrap a reader and a writer

Two small types add behavior to anything that reads or writes: one changes the bytes, one counts them.

```go {output=auto}
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"strings"
)

// upperReader wraps a reader and upper-cases the bytes that pass through.
type upperReader struct{ r io.Reader }

func (u upperReader) Read(p []byte) (int, error) {
	n, err := u.r.Read(p)
	copy(p[:n], bytes.ToUpper(p[:n]))
	return n, err // n bytes are valid even when err is io.EOF
}

// countingWriter counts the bytes written through it.
type countingWriter struct {
	w io.Writer
	n int
}

func (c *countingWriter) Write(p []byte) (int, error) {
	n, err := c.w.Write(p)
	c.n += n
	return n, err
}

```

### Compose readers and writers

Limit, copy, hash, join and pipe data by connecting readers and writers, without reading it all into memory.

```go {cont=true}
func main() {
	var out bytes.Buffer
	n, err := io.Copy(&out, upperReader{strings.NewReader("stream me, please")})
	fmt.Println(out.String(), "|", n, "bytes copied |", err)

	data, _ := io.ReadAll(io.LimitReader(strings.NewReader("0123456789"), 4))
	fmt.Printf("LimitReader kept %q\n", data)

	var copyOfInput bytes.Buffer
	tee := io.TeeReader(strings.NewReader("tee copies what passes"), &copyOfInput)
	io.Copy(io.Discard, tee)
	fmt.Printf("TeeReader saw %q\n", copyOfInput.String())

	hash := sha256.New()
	var stored bytes.Buffer
	counter := &countingWriter{w: &stored}
	multi := io.MultiWriter(hash, counter)
	io.Copy(multi, strings.NewReader("abc"))
	fmt.Println("one pass, three results:", stored.String(), counter.n, hex.EncodeToString(hash.Sum(nil))[:16])

	joined := io.MultiReader(strings.NewReader("part one, "), strings.NewReader("part two"))
	all, _ := io.ReadAll(joined)
	fmt.Printf("MultiReader: %q\n", all)

	pr, pw := io.Pipe()
	go func() {
		defer pw.Close()
		for i := 1; i <= 3; i++ {
			fmt.Fprintf(pw, "line %d\n", i)
		}
	}()
	piped, _ := io.ReadAll(pr)
	fmt.Printf("Pipe delivered %q\n", piped)

```

### Read in chunks, and short reads

This continues inside the function above. Read may return fewer bytes than asked, and io.ReadFull and the error values describe what happened.

```go {cont=true}
	buffer := make([]byte, 4)
	reader := strings.NewReader("abcdef")
	for {
		n, err := reader.Read(buffer)
		fmt.Printf("read %d %q err=%v; ", n, buffer[:n], err)
		if err == io.EOF {
			break
		}
	}
	fmt.Println()

	short := make([]byte, 8)
	n2, err := io.ReadFull(strings.NewReader("abc"), short)
	fmt.Println("ReadFull on short input:", n2, err)
}
```

```text {filename="Output"}
STREAM ME, PLEASE | 17 bytes copied | <nil>
LimitReader kept "0123"
TeeReader saw "tee copies what passes"
one pass, three results: abc 3 ba7816bf8f01cfea
MultiReader: "part one, part two"
Pipe delivered "line 1\nline 2\nline 3\n"
read 4 "abcd" err=<nil>; read 2 "ef" err=<nil>; read 0 "" err=EOF; 
ReadFull on short input: 3 unexpected EOF
```

Read the results:
- `upperReader` and `countingWriter` are 6 lines each, and work with `io.Copy` and `MultiWriter`, because they satisfy the interfaces. Neither knows where the data comes from or goes to.
- `LimitReader` cut the stream at four bytes. This is the standard defense against **unbounded input**.
- The `MultiWriter` fed the hash, the counter and the buffer in **one pass** over the input. A `TeeReader` does the same on the read side.
- `Pipe` connected a goroutine that writes to the main code that reads. It is synchronous, with no buffer.
- The manual loop shows the contract: reads of 4, then 2 bytes, then `0` with `io.EOF`. `ReadFull` reports `io.ErrUnexpectedEOF` when the data ends early.

{{< part "ops" "Using io in services" >}}

- **Stream, do not load.** `io.Copy` from a request to a file or from a file to a response uses a small, constant amount of memory. `io.ReadAll` on a request body lets one client use gigabytes.
- **Always limit untrusted input.** `http.MaxBytesReader` for HTTP bodies, `io.LimitReader` elsewhere. Decide the limit from the largest legitimate message.
- **Close what you open, and check the error for writers.** `defer r.Close()` is right for readers. For files you wrote, a `Close` error can mean data was not saved.
- **Keep the byte-count semantics straight.** `Write` must return a non-nil error when `n < len(p)`. A `Writer` must not modify or retain the slice `p`.
- **Accept `io.Reader` and `io.Writer` in your own APIs.** `func Render(w io.Writer, data Page) error` can write to a file, an HTTP response or a test buffer. A function that returns `string` or `[]byte` forces a copy.
- **Check `errors.Is(err, io.EOF)` rather than `err == io.EOF`** when readers may wrap errors, and treat `io.ErrUnexpectedEOF` as corruption.
- **Do not forget the second half of a `TeeReader`.** Data is copied only as it is read. If you stop reading early, the copy is incomplete.
- **Pipes need both sides.** If the reader stops, call `pr.CloseWithError(err)` so that the writer goroutine does not block forever.

{{< part "impact" "What you can do now" >}}

- Explain the `Read` and `Write` contracts, including `n > 0` with an error.
- Compose streams with `Copy`, `TeeReader`, `MultiWriter`, `LimitReader` and `Pipe`.
- Write adapters that wrap a reader or writer, and design APIs around the two interfaces.

{{< callout type="exercise" title="Exercise: A safe bounded reader" >}}
Write `ReadAtMost(r io.Reader, limit int64) ([]byte, error)` that returns the data when the input has at most `limit` bytes, and returns an error that satisfies `errors.Is(err, ErrTooLarge)` when it has **more** than `limit` bytes. It must read at most `limit+1` bytes from the source, and never buffer more than that. Test inputs below, equal to and above the limit, and an input that fails midway with a custom error.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"errors"
	"fmt"
	"io"
	"strings"
	"testing"
	"testing/iotest"
)

var ErrTooLarge = errors.New("input is too large")

func ReadAtMost(r io.Reader, limit int64) ([]byte, error) {
	data, err := io.ReadAll(io.LimitReader(r, limit+1)) // one extra byte shows that there is more
	if err != nil {
		return nil, fmt.Errorf("read: %w", err)
	}
	if int64(len(data)) > limit {
		return nil, fmt.Errorf("more than %d bytes: %w", limit, ErrTooLarge)
	}
	return data, nil
}

func TestReadAtMost(t *testing.T) {
	tests := []struct {
		name    string
		input   string
		limit   int64
		wantErr error
	}{
		{"below", "abc", 5, nil},
		{"equal", "abcde", 5, nil},
		{"above", "abcdef", 5, ErrTooLarge},
		{"empty", "", 0, nil},
		{"one byte over zero", "x", 0, ErrTooLarge},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			data, err := ReadAtMost(strings.NewReader(tt.input), tt.limit)
			if !errors.Is(err, tt.wantErr) {
				t.Fatalf("error = %v, want %v", err, tt.wantErr)
			}
			if tt.wantErr == nil && string(data) != tt.input {
				t.Errorf("data = %q, want %q", data, tt.input)
			}
		})
	}
}

func TestReadAtMostSourceError(t *testing.T) {
	boom := errors.New("disk failure")
	_, err := ReadAtMost(iotest.ErrReader(boom), 10)
	if !errors.Is(err, boom) {
		t.Errorf("error = %v, want it to wrap %v", err, boom)
	}
}

func TestReadAtMostReadsLittleFromHugeInput(t *testing.T) {
	var consumed int64
	endless := readerFunc(func(p []byte) (int, error) {
		consumed += int64(len(p))
		return len(p), nil // an endless stream of zero bytes
	})
	if _, err := ReadAtMost(endless, 100); !errors.Is(err, ErrTooLarge) {
		t.Fatalf("error = %v", err)
	}
	if consumed > 4096 {
		t.Errorf("consumed %d bytes from an endless source", consumed)
	}
}

type readerFunc func([]byte) (int, error)

func (f readerFunc) Read(p []byte) (int, error) { return f(p) }
```

</details>

{{< quiz id="io1" q="What can a Read call return at the end of the data?" options="n greater than 0 together with io.EOF|Only io.EOF with n equal to 0|Never an error" answer="0" explain="A reader may return the last bytes and io.EOF in the same call. Code must handle the n bytes first, and then check the error." >}}

**Further reading**

- [Package io](https://pkg.go.dev/io)
- [Go Blog: Go Slices, usage and internals](https://go.dev/blog/slices-intro)
- [Go Proverbs: The bigger the interface, the weaker the abstraction](https://go-proverbs.github.io/)
