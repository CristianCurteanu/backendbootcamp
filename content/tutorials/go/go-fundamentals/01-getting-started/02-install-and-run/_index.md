---
title: "Install Go and Run Programs"
linkTitle: "Install Go and Run Programs"
description: "Install the Go toolchain and learn the daily commands, go run, go build, go fmt, go vet and go test, by creating a first module from the command line."
weight: 2
---

{{< part "concept" "One command for everything" >}}

You install Go from **go.dev/dl**, with a package manager, or from your Linux distribution. After installation, one command, **`go`**, does the daily work:
- `go run .` compiles the program in the current folder to a temporary file and runs it.
- `go build` compiles it into an executable that you keep.
- `go fmt ./...` formats all the code with the standard style.
- `go vet ./...` finds suspicious code that compiles, such as a wrong `Printf` format.
- `go test ./...` runs the tests.
- `go mod init NAME` starts a new **module**, and `go mod tidy` fixes its dependency list.
- `go doc fmt.Println` shows the documentation of any symbol, offline.

A Go project is a **module**: a folder tree with a **`go.mod`** file at the root. The file names the module and the minimum Go version. You always work inside a module, even for a tiny program.

The Go **toolchain** is versioned. Since Go 1.21 the `go` line in `go.mod` is a requirement, and the `toolchain` line can make `go` download the matching Go version automatically. Check your version with `go version`.

{{< part "code" "Create, run, build and format a module" >}}

The block below creates a new project in a temporary folder, exactly as you would at the terminal.

```bash {output=auto}
set -e
mkdir hello && cd hello
go mod init example.com/hello
cat > main.go <<'GO'
package main

import "fmt"

func main() {
	fmt.Println("Hello from a module")
}
GO

echo "--- go.mod (the go line shows the version of your toolchain)"
sed 's/^go .*/go <your Go version>/' go.mod

echo "--- go run"
go run .

echo "--- go build"
go build -o hello .
./hello

echo "--- go fmt on badly formatted code"
printf 'package main\nimport "fmt"\nfunc main(){fmt.Println( "x" )}\n' > messy.go
gofmt -l .
go fmt ./... > /dev/null
gofmt -l . | wc -l | tr -d ' '
```

```text {filename="Output"}
--- go.mod (the go line shows the version of your toolchain)
module example.com/hello

go <your Go version>
--- go run
Hello from a module
--- go build
Hello from a module
--- go fmt on badly formatted code
messy.go
0
```

Read the results:
- `go mod init example.com/hello` created `go.mod`. Its `go` line records the Go version that you have installed, which is replaced here by a placeholder so that the output is the same for every reader. The module name is usually a path where the code will live, such as `github.com/you/project`. For code that you never publish, any name works.
- `go run .` compiled and ran the package in the current folder, and `go build -o hello .` kept the executable. The file `hello` runs without Go installed.
- `gofmt -l .` lists files whose formatting differs from the standard. It listed `messy.go`. After `go fmt` rewrote it, the list is empty, so the count is `0`.
- The commands are the same on Linux, macOS and Windows.

This short script shows what to type for an installation check (it prints your version, so it is not run here):

```bash {norun=true}
go version          # for example: go version go1.25.4 linux/amd64
go env GOPATH GOROOT GOOS GOARCH
go help             # list of all subcommands
```

{{< part "ops" "Working with the toolchain" >}}

- **Install one Go version per machine, and let `go.mod` decide the rest.** The `go` and `toolchain` lines mean that a project can ask for Go 1.23 while your default is newer. In CI, install the version that `go.mod` names.
- **Run `go fmt`, `go vet` and `go test` on every change.** Make them part of your editor (save actions) and your CI. Unformatted code is a review distraction, and `vet` catches real bugs.
- **Commit `go.mod` and `go.sum`.** `go.sum` records checksums of dependencies, and builds fail if a download does not match. Do not edit it by hand: use `go mod tidy`.
- **Use `go build -trimpath -ldflags="-s -w"` for release builds** to remove local paths and debug information from the binary. You will see this again in the deployment lesson.
- **Cross-compile with environment variables.** `GOOS=linux GOARCH=amd64 go build` builds for another system. Add `CGO_ENABLED=0` to avoid linking against the C library when you want a fully static binary.
- **`go run` is for development.** In production, run the compiled binary. `go run` compiles on every start and needs the toolchain on the machine.
- **Use `go doc` and pkg.go.dev.** The documentation of every public package, with examples, is one command or one page away.
- **Mind `GOFLAGS` and `GOPROXY` in CI.** Dependencies download through a proxy (`proxy.golang.org` by default). Corporate networks often need their own proxy.

{{< part "impact" "What you can do now" >}}

- Create a module, run it with `go run`, and build an executable with `go build`.
- Use `go fmt`, `go vet`, `go test` and `go doc` as part of every change.
- Explain what `go.mod` and `go.sum` are for.

{{< callout type="exercise" title="Exercise: A project skeleton script" >}}
Write a shell script that creates a module named `example.com/tools`, with a `main.go` that prints `ready`, builds it to a file called `tools`, runs that file, and finally prints the first line of `go.mod`. Run it, and make sure that the output is exactly `ready` followed by `module example.com/tools`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```bash {check=true}
set -e
mkdir tools-project && cd tools-project
go mod init example.com/tools > /dev/null 2>&1
cat > main.go <<'GO'
package main

import "fmt"

func main() {
	fmt.Println("ready")
}
GO
go build -o tools .
out="$(./tools)
$(head -n 1 go.mod)"
[ "$out" = "ready
module example.com/tools" ] || { echo "unexpected: $out"; exit 1; }
echo "$out"
```

</details>

{{< quiz id="go2" q="Which command compiles a program and keeps the executable?" options="go build|go run|go fmt" answer="0" explain="go build writes an executable file. go run compiles to a temporary location and deletes it after the program ends." >}}

**Further reading**

- [Download and install Go](https://go.dev/doc/install)
- [Tutorial: Get started with Go](https://go.dev/doc/tutorial/getting-started)
- [Command go](https://pkg.go.dev/cmd/go)
