---
title: "Errors"
linkTitle: "Errors"
description: "Handle failures as values: wrap and inspect errors with errors.Is, errors.As and errors.Join, design sentinel and custom errors, and pick where to handle them."
weight: 3
---

{{< part "concept" "Errors are values" >}}

Go has no exceptions for ordinary failures. A function that can fail returns an **`error`** as its **last result**, and the caller checks it:

```text
value, err := doSomething()
if err != nil {
    return fmt.Errorf("doing something: %w", err)
}
```

`error` is a tiny interface: `Error() string`. Because errors are values, you can create them, compare them, wrap them, store them and decide what to do. The tools:
- **`errors.New("text")`** and **`fmt.Errorf("...")`** create errors.
- **Wrapping** with `%w`, as in `fmt.Errorf("load config: %w", err)`, adds context and keeps the original error inside. The result has an `Unwrap` method, and wrapping can be repeated to form a **chain**.
- **`errors.Is(err, target)`** asks "is `target` anywhere in the chain?". Use it with **sentinel errors**: package-level values such as `io.EOF` or `os.ErrNotExist`.
- **`errors.As(err, &target)`** finds an error **of a given type** in the chain and gives you its fields. Use it with **custom error types**.
- **`errors.Join(a, b)`** combines several errors into one that matches `Is` and `As` for each of them.

Errors are values: return them, wrap them with context, and inspect the chain with errors.Is and errors.As.

```mermaid
flowchart LR
  A["os.Open fails: ErrNotExist"] -->|"fmt.Errorf with %w"| B["load config: ..."] -->|"fmt.Errorf with %w"| C["start server: ..."]
  C --> Q1{"errors.Is(err, ErrNotExist)?"}
  Q1 -->|"yes, found down the chain"| H["Handle: create default file"]
```

{{< part "code" "Create, wrap, inspect and join" >}}

### Sentinel and custom error types

A sentinel value is compared with errors.Is, and a custom type carries detail and is read with errors.As.

```go {output=auto}
package main

import (
	"errors"
	"fmt"
	"io/fs"
	"os"
	"strconv"
)

var ErrNotFound = errors.New("not found")

type ValidationError struct {
	Field  string
	Reason string
}

func (e *ValidationError) Error() string {
	return e.Field + ": " + e.Reason
}

```

### Functions that return and wrap errors

Each function reports failure as a value, and wrapping with %w adds context without losing the cause.

```go {cont=true}
func findUser(id int) (string, error) {
	if id != 1 {
		return "", fmt.Errorf("find user %d: %w", id, ErrNotFound)
	}
	return "ada", nil
}

func validateAge(text string) (int, error) {
	age, err := strconv.Atoi(text)
	if err != nil {
		return 0, &ValidationError{Field: "age", Reason: "not a number"}
	}
	if age < 0 || age > 150 {
		return 0, &ValidationError{Field: "age", Reason: fmt.Sprintf("%d is out of range", age)}
	}
	return age, nil
}

func loadSettings(path string) error {
	_, err := os.ReadFile(path)
	if err != nil {
		return fmt.Errorf("load settings: %w", err)
	}
	return nil
}

```

### Inspect the error chain

Check the chain with errors.Is and errors.As, join several errors, and see why %v breaks the chain.

```go {cont=true}
func main() {
	_, err := findUser(7)
	fmt.Println("message:", err)
	fmt.Println("errors.Is finds the sentinel through the wrapping:", errors.Is(err, ErrNotFound))
	fmt.Println("unwrapped once:", errors.Unwrap(err) == ErrNotFound)
	fmt.Println("comparing with == fails on a wrapped error:", err == ErrNotFound)

	_, err = validateAge("200")
	var validation *ValidationError
	if errors.As(err, &validation) {
		fmt.Printf("errors.As got the field %q and the reason %q\n", validation.Field, validation.Reason)
	}

	err = loadSettings("/definitely/not/here.yaml")
	fmt.Println("os error is also a chain:", errors.Is(err, fs.ErrNotExist))
	var pathError *fs.PathError
	if errors.As(err, &pathError) {
		fmt.Println("operation:", pathError.Op, "| path:", pathError.Path)
	}

	_, err = strconv.Atoi("12x")
	var numError *strconv.NumError
	fmt.Println("strconv error type found:", errors.As(err, &numError), "| inner:", numError.Err)

	joined := errors.Join(ErrNotFound, &ValidationError{"name", "required"}, nil)
	fmt.Println("joined message:")
	fmt.Println(joined)
	fmt.Println("joined matches Is:", errors.Is(joined, ErrNotFound), "| matches As:", errors.As(joined, &validation))

	wrappedWithV := fmt.Errorf("context: %v", ErrNotFound)
	fmt.Println("wrapping with the v verb hides the original error:", errors.Is(wrappedWithV, ErrNotFound))
}
```

```text {filename="Output"}
message: find user 7: not found
errors.Is finds the sentinel through the wrapping: true
unwrapped once: true
comparing with == fails on a wrapped error: false
errors.As got the field "age" and the reason "200 is out of range"
os error is also a chain: true
operation: open | path: /definitely/not/here.yaml
strconv error type found: true | inner: invalid syntax
joined message:
not found
name: required
joined matches Is: true | matches As: true
wrapping with the v verb hides the original error: false
```

Read the results:
- The message reads like a sentence chain: `find user 7: not found`. Each layer adds context, with no stack trace needed.
- `errors.Is` looked through the chain and found the sentinel. A plain `==` would fail, because the error is a wrapper.
- `errors.As` filled `validation` with the first error of that type in the chain, so the caller can read its fields and decide (for example, return HTTP 400).
- Errors from the standard library work the same way: `os.ReadFile` returned a `*fs.PathError` that wraps `fs.ErrNotExist`, and `strconv.Atoi` returned a `*strconv.NumError`.
- `errors.Join` skipped the `nil` and put each error on its own line. `Is` and `As` search all of them.
- Using `%v` instead of `%w` kept the text but **lost the chain**, so `Is` is false.

{{< part "ops" "Error handling in services" >}}

- **Handle each error once.** Either **return** it (usually wrapped with context) or **handle** it (log it, convert it to a response, retry). Logging and returning the same error produces duplicate log lines at every layer.
- **Add context that the caller does not have.** `"load config: open /etc/app.yaml: no such file or directory"` tells the story. `"error"` or `"failed"` does not. Do not repeat the word "failed" in every layer.
- **Wrap with `%w` when callers may need to check the cause,** and with `%v` when you deliberately want to hide the cause, so that callers do not depend on it. The cause becomes part of your API when you wrap it.
- **Use sentinels for conditions callers act on** (`ErrNotFound`, `ErrConflict`) and custom types for errors that carry data (`ValidationError`). Export them from the package, and document them.
- **Map errors to responses at the edge.** In an HTTP handler, `errors.Is(err, ErrNotFound)` becomes 404 and `errors.As(err, &validation)` becomes 400. Everything else becomes 500 with a generic message, and the details go to the log, not to the client.
- **Never compare error strings.** `err.Error() == "not found"` breaks when the wording changes. Use `Is` and `As`.
- **Do not ignore errors with `_`** unless you can say why. For deferred `Close` on a read-only file it is acceptable. For writes it is not.
- **Do not return both a useful value and an error unless documented.** The convention is: if `err != nil`, the other results are not valid (with rare, documented exceptions such as `io.Reader`, which may return data with an error).
- **Collect errors from independent work with `errors.Join`,** for example when closing several resources, so one failure does not hide the others.

{{< part "impact" "What you can do now" >}}

- Return and check errors, and add context by wrapping with `%w`.
- Use `errors.Is`, `errors.As` and `errors.Join` with sentinels and custom types.
- Decide where to handle an error, and translate errors at the boundary of a service.

{{< callout type="exercise" title="Exercise: A validation error type" >}}
Write `ErrOutOfRange` (a sentinel) and `ValidationError{Field, Reason string}` with an `Unwrap() error` method that returns `ErrOutOfRange` when the reason is a range problem. Write `parseAge(text string) (int, error)` that returns a `*ValidationError` wrapped with the context `"parse age"` (using `%w`) for non-numbers and for ages outside 0 to 150. Check that `errors.As` finds the type, that `errors.Is(err, ErrOutOfRange)` is true only for out-of-range input, and that the full message includes the context.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"errors"
	"fmt"
	"strconv"
)

var ErrOutOfRange = errors.New("value out of range")

type ValidationError struct {
	Field        string
	Reason       string
	rangeProblem bool
}

func (e *ValidationError) Error() string { return e.Field + ": " + e.Reason }

func (e *ValidationError) Unwrap() error {
	if e.rangeProblem {
		return ErrOutOfRange
	}
	return nil
}

func parseAge(text string) (int, error) {
	age, err := strconv.Atoi(text)
	if err != nil {
		return 0, fmt.Errorf("parse age: %w", &ValidationError{Field: "age", Reason: "not a number"})
	}
	if age < 0 || age > 150 {
		return 0, fmt.Errorf("parse age: %w", &ValidationError{Field: "age", Reason: fmt.Sprintf("%d is not between 0 and 150", age), rangeProblem: true})
	}
	return age, nil
}

func main() {
	if age, err := parseAge("42"); err != nil || age != 42 {
		panic(fmt.Sprint("valid: ", age, err))
	}

	_, err := parseAge("abc")
	var validation *ValidationError
	if !errors.As(err, &validation) || validation.Reason != "not a number" {
		panic("As should find the validation error for text")
	}
	if errors.Is(err, ErrOutOfRange) {
		panic("text input is not a range problem")
	}

	_, err = parseAge("200")
	if !errors.As(err, &validation) || !errors.Is(err, ErrOutOfRange) {
		panic("200 should be out of range")
	}
	if err.Error() != "parse age: age: 200 is not between 0 and 150" {
		panic("message: " + err.Error())
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="err1" q="Which function checks whether a sentinel error appears anywhere in a wrapped error chain?" options="errors.Is|errors.New|The == operator" answer="0" explain="errors.Is walks the chain of wrapped errors and compares each one with the target. The == operator only compares the outermost error." >}}

**Further reading**

- [Go Blog: Working with Errors in Go 1.13](https://go.dev/blog/go1.13-errors)
- [Go Blog: Error handling and Go](https://go.dev/blog/error-handling-and-go)
- [Package errors](https://pkg.go.dev/errors)
