---
title: "What Is Go?"
linkTitle: "What Is Go?"
description: "Learn what makes Go a good fit for backend services: a compiled, statically typed language with garbage collection, one binary and built-in concurrency."
weight: 1
---

{{< part "concept" "A small language for large programs" >}}

**Go** (also called Golang) is a programming language created at Google and released as open source in 2009. It was designed for the problems of **large backend systems**: many engineers working on one codebase, many network requests handled at once, and servers that must start fast and run for months.

Go makes a set of choices that you will meet in every lesson:
- **Compiled.** You turn source code into a **native executable** with `go build`. There is no interpreter or virtual machine to install on the server.
- **Statically typed.** Every value has a type that the compiler checks **before** the program runs. A whole class of mistakes becomes a compile error.
- **Garbage collected.** You allocate memory freely, and the runtime frees what is no longer reachable. You do not call `free`.
- **Simple.** The language has a small number of keywords and features. There are no classes, no inheritance and no exceptions. Code written by different people looks alike, because the `gofmt` tool formats it in one way.
- **Concurrent by design.** **Goroutines** (very light threads) and **channels** are part of the language, not a library.
- **One binary.** A Go program builds into **one file** that contains the runtime and all its dependencies. Copy it to a server and run it.

Programs are organized in **packages**. The special package **`main`** with a function **`main()`** is the entry point of an executable. Everything else is a library.

The go tool compiles your packages into one static executable that carries the Go runtime.

```mermaid
flowchart LR
  A["main.go and other packages"] --> B["go build: compile and link"] --> C["One executable (code + Go runtime)"] --> D["Runs on the target OS, no interpreter needed"]
```

{{< part "code" "Your first Go programs" >}}

```go {output=auto}
package main

import (
	"fmt"
	"runtime"
)

// add returns the sum of two integers.
func add(a, b int) int {
	return a + b
}

func main() {
	fmt.Println("Hello, Go!")
	fmt.Println("2 + 3 =", add(2, 3))
	fmt.Println("goroutines running right now:", runtime.NumGoroutine())
	fmt.Println("the compiler targeted a known platform:", runtime.GOOS != "" && runtime.GOARCH != "")
}
```

```text {filename="Output"}
Hello, Go!
2 + 3 = 5
goroutines running right now: 1
the compiler targeted a known platform: true
```

Go reports many mistakes **at compile time**. An unused import or an unused variable is an error, not a warning:

```go {expect=error}
package main

import (
	"fmt"
	"os"
)

func main() {
	count := 3
	fmt.Println("hello")
}
```

```text {filename="Output"}
./main.go:5:2: "os" imported and not used
./main.go:9:2: declared and not used: count
```

Types are checked too. Passing a string where an integer is expected never reaches a running program:

```go {expect=error}
package main

import "fmt"

func add(a, b int) int {
	return a + b
}

func main() {
	fmt.Println(add(1, "2"))
}
```

```text {filename="Output"}
./main.go:10:21: cannot use "2" (untyped string constant) as int value in argument to add
```

Read the results:
- `package main` and `func main()` make this an executable. `import` lists the packages that the file uses, and `fmt` is the standard package for formatted output.
- `add(a, b int)` declares **two parameters of type `int`**, and the return type comes after the parameter list.
- The program runs with **one goroutine**: the one that runs `main`.
- The first failing program reports **two** problems and builds nothing. The line numbers and columns are exact, so you can go straight to the line.
- The second program fails because `"2"` is a string and `add` accepts only integers.

{{< part "ops" "Why teams choose Go for services" >}}

- **Deployment is a file copy.** `go build` produces one executable. A container image can contain only that file, and it can be a few megabytes. There is no runtime to install and no dependency to resolve on the server.
- **Cross-compilation is built in.** On a Linux laptop, `GOOS=windows GOARCH=arm64 go build` produces a Windows ARM binary. You do not need a build machine for each platform.
- **Startup is fast.** A Go service typically starts in milliseconds. That matters for autoscaling and for command-line tools.
- **Concurrency is cheap.** A server can run tens of thousands of goroutines. The usual model is **one goroutine per request**, written as simple sequential code.
- **The toolchain is part of the language.** Formatting (`go fmt`), static checks (`go vet`), tests (`go test`), benchmarks, a race detector, profilers and dependency management all ship with `go`. Teams spend little time choosing tools.
- **The standard library is large.** An HTTP server, a JSON encoder, cryptography, templates, a test framework and a structured logger are all included. Many services need very few third-party packages.
- **Compatibility is a promise.** Go 1 programs keep compiling with new releases. You can upgrade the toolchain with little risk.
- **What Go is less suited for:** programs that need very low and fully predictable latency (the garbage collector pauses are short but not zero), or heavy numeric and machine-learning work, where Python, C++ or Rust libraries dominate.
- **Where Go is used:** Docker, Kubernetes, Terraform, Prometheus, Caddy and many cloud services are written in Go, so reading Go is also useful for operating them.

{{< part "impact" "What you can do now" >}}

- Explain the main properties of Go: compiled, statically typed, garbage collected, concurrent and shipped as one binary.
- Read a small Go program, and explain `package main`, `import` and `func main`.
- Understand why Go rejects unused imports, unused variables and type mismatches at compile time.

{{< callout type="exercise" title="Exercise: A greeting function" >}}
Write `greeting(name string) string`. It returns `"Hello, <name>!"`, and returns `"Hello, world!"` when the name is empty or contains only spaces. In `main`, check three cases and print `ok` when they all pass. The `strings` package has what you need.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"fmt"
	"strings"
)

func greeting(name string) string {
	name = strings.TrimSpace(name)
	if name == "" {
		return "Hello, world!"
	}
	return "Hello, " + name + "!"
}

func main() {
	cases := []struct{ input, want string }{
		{"Ada", "Hello, Ada!"},
		{"", "Hello, world!"},
		{"   ", "Hello, world!"},
		{" Grace ", "Hello, Grace!"},
	}
	for _, c := range cases {
		if got := greeting(c.input); got != c.want {
			panic(fmt.Sprintf("greeting(%q) = %q, want %q", c.input, got, c.want))
		}
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="go1" q="What does go build produce for a main package?" options="A single native executable|A bytecode file for a virtual machine|A folder of source files" answer="0" explain="go build compiles the program and all its dependencies into one native executable, which you can copy to a server and run." >}}

**Further reading**

- [The Go Programming Language: Documentation](https://go.dev/doc/)
- [Effective Go](https://go.dev/doc/effective_go)
- [Go FAQ: Why does Go exist](https://go.dev/doc/faq#creating_a_new_language)
