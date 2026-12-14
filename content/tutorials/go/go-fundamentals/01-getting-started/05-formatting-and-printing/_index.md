---
title: "Formatting and Printing with fmt"
linkTitle: "Formatting and Printing with fmt"
description: "Print values with the fmt verbs, build strings with Sprintf, control width and precision, customize output with String methods, and read lines with bufio."
weight: 5
---

{{< part "concept" "The fmt package" >}}

`fmt` is the package you will use in almost every program. It has three families of functions:
- **Print to standard output:** `Println` (values separated by spaces, with a newline), `Print`, `Printf` (a **format string** with verbs).
- **Build a string:** `Sprintf`, `Sprint`, `Sprintln`, and **`Errorf`**, which builds an error.
- **Print to any writer:** `Fprintf(w, ...)`, `Fprintln(w, ...)`. `w` can be a file, `os.Stderr`, a network connection or a buffer. This is how you write to standard error, or into an HTTP response.

The format **verbs** are the part to learn:
- `%v` the default format, `%+v` a struct with field names, `%#v` Go syntax, `%T` the type.
- `%d` integer, `%s` string, `%q` quoted string, `%f` float, `%t` bool, `%x` hexadecimal, `%b` binary, `%c` character, `%p` pointer.
- Flags and numbers between `%` and the verb set the **width** and **precision**: `%8.2f` is a float in at least 8 characters with two decimals, `%-10s` pads a string on the right, `%05d` pads an integer with zeros.
- `%%` prints a literal percent sign.

A type controls how it prints by implementing a method **`String() string`**. This is the `fmt.Stringer` interface, and `%v` and `%s` use it automatically.

For input, **`bufio.Scanner`** reads text **line by line** (or word by word) from any reader, and `fmt.Sscanf` parses a string into values.

{{< part "code" "Verbs, widths, Stringer and a line scanner" >}}

```go {output=auto}
package main

import (
	"bufio"
	"fmt"
	"os"
	"strings"
)

type Point struct{ X, Y int }

type Celsius float64

func (c Celsius) String() string {
	return fmt.Sprintf("%.1f°C", float64(c))
}

func main() {
	p := Point{3, 4}
	fmt.Printf("%v | %+v | %#v | %T\n", p, p, p, p)
	fmt.Printf("[%5d] [%-5d] [%05d] [%x] [%b]\n", 42, 42, 42, 255, 5)
	fmt.Printf("[%8.3f] [%-8.2f] [%e]\n", 3.14159, 2.5, 123456.789)
	fmt.Printf("[%s] [%q] [%10s] [%-10s] [%x]\n", "go", "go", "go", "go", "go")
	fmt.Printf("%v %v %v\n", []int{1, 2}, map[string]int{"b": 2, "a": 1}, [2]bool{true, false})
	fmt.Printf("%v | %s | %d%%\n", Celsius(21.5), Celsius(21.5), 50)

	line := fmt.Sprintf("%s has %d items worth %.2f", "cart", 3, 19.989)
	fmt.Println(line, "| length:", len(line))

	fmt.Fprintln(os.Stderr, "this goes to standard error, not standard output")
	fmt.Fprintf(os.Stdout, "written with Fprintf: %v\n", true)

	input := "alpha 3\nbeta 5\n\ngamma x\n"
	scanner := bufio.NewScanner(strings.NewReader(input))
	lineNumber := 0
	for scanner.Scan() {
		lineNumber++
		text := scanner.Text()
		if strings.TrimSpace(text) == "" {
			fmt.Printf("line %d: empty\n", lineNumber)
			continue
		}
		var name string
		var count int
		if _, err := fmt.Sscanf(text, "%s %d", &name, &count); err != nil {
			fmt.Printf("line %d: cannot parse %q: %v\n", lineNumber, text, err)
			continue
		}
		fmt.Printf("line %d: %s x%d\n", lineNumber, name, count)
	}
	if err := scanner.Err(); err != nil {
		fmt.Println("read error:", err)
	}
}
```

```text {filename="Output"}
{3 4} | {X:3 Y:4} | main.Point{X:3, Y:4} | main.Point
[   42] [42   ] [00042] [ff] [101]
[   3.142] [2.50    ] [1.234568e+05]
[go] ["go"] [        go] [go        ] [676f]
[1 2] map[a:1 b:2] [true false]
21.5°C | 21.5°C | 50%
cart has 3 items worth 19.99 | length: 28
written with Fprintf: true
line 1: alpha x3
line 2: beta x5
line 3: empty
line 4: cannot parse "gamma x": expected integer
```

A wrong verb does not stop the program. It prints a marker, and `go vet` reports it before you run:

```go {output=auto vet=false}
package main

import "fmt"

func main() {
	fmt.Printf("%d items\n", "three")
	fmt.Printf("%s and %s\n", "only one")
}
```

```text {filename="Output"}
%!d(string=three) items
only one and %!s(MISSING)
```

Read the results:
- `%+v` and `%#v` show the field names, which makes them useful for logs and debugging, and `%T` shows the type. Maps print with **sorted keys**, so output is repeatable.
- The width flags aligned the numbers and the strings, and `%x` of the string `go` printed its bytes in hexadecimal.
- `Celsius` prints with its own `String` method for both `%v` and `%s`.
- `Fprintln(os.Stderr, ...)` is not part of the output above, because it goes to the other stream. The terminal shows both.
- The scanner returned each line without its newline. `Sscanf` filled the variables, and returned an error for `gamma x`, because `x` is not a number.
- The second block shows `%!d(string=three)` and `%!s(MISSING)`. These markers are the symptom of a wrong format string. `go vet` reports both lines.

{{< part "ops" "Output in services" >}}

- **Write results to standard output and diagnostics to standard error.** Command-line tools that follow this can be used in pipelines. Services that run in containers should log to stdout or stderr, and let the platform collect the logs.
- **Use `Fprintf` with the writer you were given,** not `Printf`. A function that takes an `io.Writer` is testable: the test passes a `bytes.Buffer`.
- **Prefer structured logging over `Printf` in services.** The `log/slog` package (a later lesson) writes key-value or JSON lines that tools can search. Use `fmt` for user-facing output and for building messages.
- **Run `go vet`.** It checks every `Printf`-style call against its arguments at build time, including your own wrappers named `...f`.
- **Do not print secrets.** `%+v` and `%#v` print every field, including passwords and tokens in a config struct. Give such types a `String` method that redacts them.
- **Do not format in a hot loop when you can append.** `strconv.Itoa`, `strings.Builder` and `append` avoid the cost of `Sprintf` where performance matters. Measure first.
- **`Println` always puts spaces between operands, and `Print` does so only when neither operand is a string.** For exact output, use `Printf`.
- **Use `%q` in error messages** for values that come from users. It makes empty strings and trailing spaces visible, as in `cannot parse ""` and `cannot parse "x "`.

{{< part "impact" "What you can do now" >}}

- Format numbers, strings and structs with the fmt verbs, widths and precision.
- Write to standard output, standard error or any writer, and build strings with `Sprintf`.
- Customize printing with a `String` method, and read lines with `bufio.Scanner`.

{{< callout type="exercise" title="Exercise: A receipt line" >}}
Write `formatLine(name string, quantity int, price float64) string` that returns the name left-aligned in 10 characters, the quantity right-aligned in 3, and the price right-aligned in 8 with two decimals, so `formatLine("Coffee", 2, 3.5)` is `"Coffee      2    3.50"`. Then write `parseLine(line string) (name string, quantity int, err error)` using `fmt.Sscanf` with the format `"%s %d"`. Check that `"tea 4"` parses to name `tea` and quantity `4`, and that `"tea four"` returns an error.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"fmt"
)

func formatLine(name string, quantity int, price float64) string {
	return fmt.Sprintf("%-10s%3d%8.2f", name, quantity, price)
}

func parseLine(line string) (name string, quantity int, err error) {
	_, err = fmt.Sscanf(line, "%s %d", &name, &quantity)
	return name, quantity, err
}

func main() {
	if got, want := formatLine("Coffee", 2, 3.5), "Coffee      2    3.50"; got != want {
		panic(fmt.Sprintf("formatLine = %q, want %q", got, want))
	}
	name, quantity, err := parseLine("tea 4")
	if err != nil || name != "tea" || quantity != 4 {
		panic(fmt.Sprintf("parseLine(tea 4) = %q %d %v", name, quantity, err))
	}
	if _, _, err := parseLine("tea four"); err == nil {
		panic("parseLine(tea four) should fail")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="go5" q="Which function writes formatted text to any io.Writer, such as os.Stderr?" options="fmt.Fprintf|fmt.Sprintf|fmt.Errorf" answer="0" explain="Fprintf takes a writer as its first argument. Sprintf returns a string, and Errorf returns an error." >}}

**Further reading**

- [Package fmt](https://pkg.go.dev/fmt)
- [Package bufio](https://pkg.go.dev/bufio)
- [A Tour of Go: Stringers](https://go.dev/tour/methods/17)
