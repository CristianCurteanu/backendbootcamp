---
title: "Building and Deploying Go Programs"
linkTitle: "Building and Deploying Go Programs"
description: "Build small static Go binaries, embed the version with ldflags, cross-compile for other systems, inspect build info, and package them in a minimal Docker image."
weight: 6
---

{{< part "concept" "One file to deploy" >}}

`go build` produces **one executable** that contains your code, your dependencies and the Go runtime. There is no interpreter or `node_modules` to install on the server, which makes deployment simple: copy the file and run it.

Useful building blocks:
- **Cross-compilation** is built in: `GOOS=linux GOARCH=arm64 go build` produces a Linux ARM binary on any machine. No other toolchain is needed as long as the program does not use cgo.
- **Static binaries**: `CGO_ENABLED=0` removes the dependency on the system C library, so the binary runs on a minimal image such as `scratch` or `distroless`. (The `net` and `os/user` packages use cgo by default on some platforms. With `CGO_ENABLED=0` they use pure Go implementations.)
- **Linker flags** (`-ldflags`): `-X main.version=1.2.3` sets a string variable at build time, and `-s -w` strips the symbol table and debug information to shrink the file.
- **`-trimpath`** removes local file system paths from the binary for **reproducible builds** and to avoid leaking your directory layout.
- **Build information** is embedded automatically (Go 1.18 and later): module path, Go version, dependencies, VCS revision. Read it with `go version -m binary` or `debug.ReadBuildInfo()`.
- **Build tags and `go:embed`** select files and include assets (see the embed lesson).

A multi-stage image compiles in a full Go image and copies only the binary into a minimal one.

```mermaid
flowchart LR
  A["Source and go.mod"] --> B["Stage 1: golang image, go build"] --> C["Static binary"] --> D["Stage 2: distroless image"] --> E["Small, non-root image to deploy"]
```

{{< part "code" "Build, stamp a version, cross-compile and inspect" >}}

```bash {output=auto}
set -e
mkdir shipit && cd shipit
go mod init example.com/shipit > /dev/null 2>&1

cat > main.go <<'GO'
package main

import (
	"fmt"
	"runtime"
	"runtime/debug"
)

// version is set at build time with -ldflags "-X main.version=...".
var version = "dev"

func main() {
	fmt.Println("version:", version)
	fmt.Println("platform:", runtime.GOOS+"/"+runtime.GOARCH)
	if info, ok := debug.ReadBuildInfo(); ok {
		fmt.Println("module:", info.Main.Path)
		fmt.Println("has Go version info:", info.GoVersion != "")
	}
}
GO

echo "--- plain run (version stays the default)"
go run .

echo "--- build with a version stamped in"
go build -trimpath -ldflags "-s -w -X main.version=1.4.2" -o shipit .
./shipit

echo "--- the binary is a single self-contained file"
test -x shipit && echo "shipit is executable"

echo "--- cross-compile for other systems"
GOOS=linux GOARCH=arm64 CGO_ENABLED=0 go build -o shipit-linux-arm64 .
GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -o shipit-windows-amd64.exe .
GOOS=darwin GOARCH=arm64 CGO_ENABLED=0 go build -o shipit-darwin-arm64 .
ls shipit-* | sort

echo "--- what the binary says about its own build"
go version -m shipit | grep -E 'path|build.*(-trimpath|CGO_ENABLED|-ldflags)' | sed 's/go1\.[0-9.]*/goX/' | sed 's/-ldflags=.*/-ldflags=.../'

echo "--- stripped binaries are smaller"
go build -o shipit-full .
if [ "$(wc -c < shipit)" -lt "$(wc -c < shipit-full)" ]; then echo "stripped build is smaller: yes"; fi
```

```text {filename="Output"}
--- plain run (version stays the default)
version: dev
platform: linux/amd64
module: example.com/shipit
has Go version info: true
--- build with a version stamped in
version: 1.4.2
platform: linux/amd64
module: example.com/shipit
has Go version info: true
--- the binary is a single self-contained file
shipit is executable
--- cross-compile for other systems
shipit-darwin-arm64
shipit-linux-arm64
shipit-windows-amd64.exe
--- what the binary says about its own build
	path	example.com/shipit
	build	-trimpath=true
	build	CGO_ENABLED=1
--- stripped binaries are smaller
stripped build is smaller: yes
```

Read the results:
- A plain `go run` keeps the default `dev`, and the stamped build prints `1.4.2` without any change to the source.
- Three binaries for three operating systems were produced on one machine, in a few lines. `GOOS` and `GOARCH` select the target.
- `go version -m` shows the module path and the settings used to build the binary, which is how you identify what is running in production. The stripped binary (`-s -w`) is smaller, at the cost of less detailed stack traces for debuggers. Runtime panics still print readable traces, because they use a separate table.

{{< part "ops" "Shipping Go in production" >}}

- **Stamp every build** with the version and the commit. Go records the VCS revision automatically when building inside a git checkout (`vcs.revision` in build info). Show both on a `/version` endpoint and in the startup log line.
- **Build in CI from a clean checkout,** with `-trimpath` and a pinned Go version (`toolchain` line in `go.mod`), and keep `go.sum` committed. `go mod verify` checks the downloaded dependencies against `go.sum`.
- **Run `go vet`, tests with `-race`, and a vulnerability scan** (`govulncheck ./...`) before releasing. `govulncheck` reports only vulnerabilities in code paths your program actually calls.
- **Use a small final image.** A multi-stage Dockerfile compiles in a full Go image and copies only the binary into a minimal one, so the final image has no compiler, shell or package manager to attack. A typical file (illustrative, not built here):

```text
FROM golang:1.25 AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags "-s -w -X main.version=${VERSION}" -o /out/app .

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/app /app
USER nonroot
ENTRYPOINT ["/app"]
```

- **Copying `go.mod` and `go.sum` first** lets Docker cache the dependency download, so a code change does not download everything again.
- **Run as a non-root user,** with a read-only root file system where possible, and no secrets baked into the image. Pass configuration through the environment, as in the configuration lesson.
- **Include CA certificates and time zone data** if the image has none: HTTPS calls need the certificates, and `time.LoadLocation` needs zoneinfo. Distroless static images include both. For `scratch`, copy them in, or import `time/tzdata` to embed the zone data.
- **Handle `SIGTERM`** (the shutdown lesson), so rolling deployments do not drop requests, and expose health endpoints for liveness and readiness.
- **Keep binaries reproducible and verifiable.** Sign release artifacts and publish checksums (the hashing lesson shows how to compute them).

{{< part "impact" "What you can do now" >}}

- Build static binaries, stamp them with a version, and cross-compile for other systems.
- Inspect what a binary contains with `go version -m` and `debug.ReadBuildInfo`.
- Package a service in a minimal, non-root container image, and list the checks that belong in a release pipeline.

{{< callout type="exercise" title="Exercise: A version command" >}}
Write a `main` package whose `run(args []string, out io.Writer) int` handles `version` by printing `app <version> (<commit>)`, where `version` is a package variable (default `dev`) and `commit` is read from `debug.ReadBuildInfo()` (the `vcs.revision` setting, shortened to 7 characters, or `unknown` when it is absent). For any other command it prints `usage: app version` and returns `2`. Make the commit lookup a function parameter so tests can control it. Test the stamped version, a long revision being shortened, the `unknown` case, and the usage path.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"bytes"
	"fmt"
	"io"
	"runtime/debug"
	"testing"
)

var version = "dev"

func commitFromBuildInfo() string {
	info, ok := debug.ReadBuildInfo()
	if !ok {
		return "unknown"
	}
	for _, setting := range info.Settings {
		if setting.Key == "vcs.revision" && setting.Value != "" {
			return setting.Value
		}
	}
	return "unknown"
}

func run(args []string, out io.Writer, commit func() string) int {
	if len(args) == 1 && args[0] == "version" {
		revision := commit()
		if len(revision) > 7 {
			revision = revision[:7]
		}
		fmt.Fprintf(out, "app %s (%s)\n", version, revision)
		return 0
	}
	fmt.Fprintln(out, "usage: app version")
	return 2
}

func TestRun(t *testing.T) {
	version = "1.2.3"
	defer func() { version = "dev" }()

	tests := []struct {
		name   string
		args   []string
		commit string
		want   string
		code   int
	}{
		{"long revision is shortened", []string{"version"}, "0123456789abcdef", "app 1.2.3 (0123456)\n", 0},
		{"short revision is kept", []string{"version"}, "abc", "app 1.2.3 (abc)\n", 0},
		{"unknown commit", []string{"version"}, "unknown", "app 1.2.3 (unknown)\n", 0},
		{"no command", nil, "", "usage: app version\n", 2},
		{"other command", []string{"deploy"}, "", "usage: app version\n", 2},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			var out bytes.Buffer
			code := run(tt.args, &out, func() string { return tt.commit })
			if code != tt.code || out.String() != tt.want {
				t.Errorf("got %d %q, want %d %q", code, out.String(), tt.code, tt.want)
			}
		})
	}
}

func TestCommitFromBuildInfoDoesNotPanic(t *testing.T) {
	if got := commitFromBuildInfo(); got == "" {
		t.Error("commit must never be empty")
	}
}
```

</details>

{{< quiz id="build1" q="What does the linker flag -X main.version=1.4.2 do?" options="It sets the string variable main.version at link time, without editing the source|It changes the Go language version|It adds a dependency named main" answer="0" explain="The linker overwrites the initial value of the named package-level string variable. It is the standard way to stamp versions into binaries." >}}

**Further reading**

- [Command go: Compile packages and dependencies](https://pkg.go.dev/cmd/go#hdr-Compile_packages_and_dependencies)
- [Package runtime/debug: ReadBuildInfo](https://pkg.go.dev/runtime/debug#ReadBuildInfo)
- [Go Blog: Using Go Modules](https://go.dev/blog/using-go-modules)
