---
title: "Modules and Packages"
linkTitle: "Modules and Packages"
description: "Organize Go code into packages inside a module, control visibility with capital letters, and use internal packages to keep implementation details private."
weight: 3
---

{{< part "concept" "Packages and modules" >}}

Go code is organized at two levels:
- A **package** is a folder of `.go` files that start with the same `package name` line. It is the unit of **compilation and reuse**. You import a package by its **import path**, and you use it by its **name**, as in `strings.ToUpper`.
- A **module** is a tree of packages with a `go.mod` file at the root. The module path in that file is the **prefix of every import path** inside it. It is also the unit of **versioning and distribution**.

Visibility has **no keywords** (`public` or `private`). It is decided by the **first letter** of a name:
- **Capital letter** (`WithTax`, `Tax`): **exported**, visible to other packages.
- **Lower-case letter** (`roundDown`): **unexported**, visible only inside its own package.

Two more rules shape a project:
- A folder named **`internal`** is special. Packages under it can be imported only by code **inside the parent of `internal`**. It is how you keep implementation details private, and the compiler enforces it.
- **Import cycles are not allowed.** If package `a` imports `b`, then `b` cannot import `a`, directly or indirectly. This forces a clear dependency direction.

A common layout for a service is a `main.go` (or `cmd/NAME/main.go`) that wires things together, plus packages named for what they do (`pricing`, `storage`, `httpapi`), not for what they are (`utils`, `models`).

A module holds packages, go.mod names the module and its dependencies, and imports use the module path.

```mermaid
flowchart TD
  M["Module example.com/app (go.mod)"] --> P1["package main (cmd entry point)"]
  M --> P2["package store (internal code)"]
  M --> DEP["Dependencies listed in go.mod, checked by go.sum"]
  P1 -->|"import example.com/app/store"| P2
```

{{< part "code" "Build a module with two packages" >}}

### Create the module and the pricing package

Start a module, then write a package whose exported names begin with a capital letter and whose lowercase helper stays private.

```bash {output=auto}
set -e
mkdir shop && cd shop
go mod init example.com/shop > /dev/null 2>&1
mkdir -p pricing internal/audit cmd/bad

cat > pricing/pricing.go <<'GO'
// Package pricing calculates prices in cents.
package pricing

// Tax is the sales tax rate in percent. It is exported because it starts with a capital letter.
const Tax = 20

// WithTax returns the gross price for a net price.
func WithTax(net int) int {
	return net + net*Tax/100
}

// roundDown is unexported: only code in package pricing can call it.
func roundDown(cents int) int {
	return cents - cents%10
}

// Display returns the gross price rounded down to 10 cents.
func Display(net int) int {
	return roundDown(WithTax(net))
}
GO

```

### Add an internal package

Code below an internal directory can be imported only from inside the same module.

```bash {cont=true}
cat > internal/audit/audit.go <<'GO'
// Package audit is internal: only code in example.com/shop can import it.
package audit

// Record formats an audit entry.
func Record(message string) string {
	return "audit: " + message
}
GO

```

### Import both packages from main

The main package uses the public API and the internal package, and the run shows the result.

```bash {cont=true}
cat > main.go <<'GO'
package main

import (
	"fmt"

	"example.com/shop/internal/audit"
	"example.com/shop/pricing"
)

func main() {
	fmt.Println("tax rate:", pricing.Tax)
	fmt.Println("gross of 999:", pricing.WithTax(999), "displayed as", pricing.Display(999))
	fmt.Println(audit.Record("price calculated"))
}
GO

echo "--- run"
go run .
echo "--- packages in the module"
go list ./...

```

### Watch the compiler enforce internal

A second program outside the allowed tree tries to import the internal package, and the build fails.

```bash {cont=true}
cat > cmd/bad/main.go <<'GO'
package main

import (
	"fmt"

	"example.com/shop/pricing"
)

func main() {
	fmt.Println(pricing.roundDown(15))
}
GO
echo "--- calling an unexported function from another package"
go build ./cmd/bad 2>&1 | tail -n +2 || true
```

```text {filename="Output"}
--- run
tax rate: 20
gross of 999: 1198 displayed as 1190
audit: price calculated
--- packages in the module
example.com/shop
example.com/shop/internal/audit
example.com/shop/pricing
--- calling an unexported function from another package
cmd/bad/main.go:10:22: name roundDown not exported by package pricing
```

Read the results:
- `pricing.Tax`, `pricing.WithTax` and `pricing.Display` work because they start with a capital letter. The comment above each exported name is its **documentation**, shown by `go doc` and on pkg.go.dev. By convention it starts with the name.
- `Display` can call `roundDown`, because both are in package `pricing`. The compiler rejects the call from `cmd/bad`: the name is not exported.
- `go list ./...` shows every package of the module with its full import path, and `./...` means "this folder and everything below it".
- The internal `audit` package works from the module root. Code in a different module that tries to import it fails to compile with `use of internal package ... not allowed`.

{{< part "ops" "Structuring real projects" >}}

- **Name packages for what they provide.** The package name is part of every call (`pricing.WithTax`), so avoid repetition (`pricing.PricingCalculator`) and vague names (`util`, `common`, `helpers`).
- **Keep the exported surface small.** Everything exported is a promise to other code. Start with unexported names, and export only what callers need.
- **Put application code under `internal/`.** Unless you are publishing a library, you do not want other modules depending on your packages. `internal` makes that a compiler rule instead of a convention.
- **Avoid deep trees and many tiny packages.** A package should be a coherent idea with several files, not one type. Split when the dependency graph asks for it.
- **Do not fight import cycles with global variables.** A cycle means the design is wrong. Move the shared type to a lower package, or define an interface in the package that needs the behavior (a later lesson).
- **Dependencies:** `go get example.com/lib@v1.4.0` adds a requirement, `go mod tidy` removes unused ones, and `go list -m all` lists everything. Review new dependencies, since every one is code that runs in your service.
- **Use `main` packages thin.** Parsing flags and wiring dependencies belongs in `main`. Logic that you want to test belongs in a package that tests can import.
- **Versions above v1 change the module path.** A library at version 2 is imported as `example.com/lib/v2`. This is how Go lets two major versions coexist.

{{< part "impact" "What you can do now" >}}

- Split a program into packages and import them by path.
- Control visibility with capitalization, and hide implementation details with `internal`.
- Read `go.mod`, and use `go list`, `go mod tidy` and `go doc` to inspect a project.

{{< callout type="exercise" title="Exercise: A package with a private helper" >}}
Create a module `example.com/mathx` with a package `mathx` (folder `mathx`) that exports `Clamp(value, low, high int) int` and uses two **unexported** helpers, `larger` and `smaller`. `main.go` must print `Clamp(15, 0, 10)`, `Clamp(-3, 0, 10)` and `Clamp(7, 0, 10)` on separate lines. Verify that the output is `10`, `0` and `7`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```bash {check=true}
set -e
mkdir mathx-project && cd mathx-project
go mod init example.com/mathx > /dev/null 2>&1
mkdir mathx
cat > mathx/mathx.go <<'GO'
// Package mathx has small numeric helpers.
package mathx

func larger(a, b int) int {
	if a > b {
		return a
	}
	return b
}

func smaller(a, b int) int {
	if a < b {
		return a
	}
	return b
}

// Clamp limits value to the range from low to high.
func Clamp(value, low, high int) int {
	return smaller(larger(value, low), high)
}
GO
cat > main.go <<'GO'
package main

import (
	"fmt"

	"example.com/mathx/mathx"
)

func main() {
	fmt.Println(mathx.Clamp(15, 0, 10))
	fmt.Println(mathx.Clamp(-3, 0, 10))
	fmt.Println(mathx.Clamp(7, 0, 10))
}
GO
[ "$(go run . | tr '\n' ' ')" = "10 0 7 " ] || { echo "unexpected output"; exit 1; }
echo "ok"
```

</details>

{{< quiz id="go3" q="How does Go decide whether a name is visible to other packages?" options="By whether its first letter is a capital letter|By a public keyword|By the file it is declared in" answer="0" explain="Names that start with a capital letter are exported. Names that start with a lower-case letter are visible only inside their own package." >}}

**Further reading**

- [How to write Go code](https://go.dev/doc/code)
- [Organizing a Go module](https://go.dev/doc/modules/layout)
- [Go Modules Reference](https://go.dev/ref/mod)
