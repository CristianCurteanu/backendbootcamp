---
title: "io/fs and embed"
linkTitle: "io/fs and embed"
description: "Write code against the fs.FS interface, test it with fstest.MapFS, walk trees with fs.WalkDir, and ship files inside the binary with go:embed."
weight: 4
---

{{< part "concept" "A file system as a value" >}}

Since Go 1.16, the package **`io/fs`** defines **`fs.FS`**, an interface for a **read-only tree of files**: one method, `Open(name string) (fs.File, error)`. Code that takes an `fs.FS` does not care where the files are:
- **`os.DirFS("/some/dir")`** is a directory on disk.
- **`embed.FS`** is a set of files compiled **into the binary** with the `//go:embed` directive.
- **`fstest.MapFS`** is an in-memory tree defined by a map, made for **tests**.
- Others: `zip.Reader`, `http.FS` adapters and third-party storage.

Helpers work on any `fs.FS`: `fs.ReadFile`, `fs.ReadDir`, `fs.Stat`, `fs.Glob`, `fs.Sub` (a subtree), and **`fs.WalkDir`** to visit every file. Paths in `fs.FS` use **forward slashes** and are **unrooted** (no leading `/`, no `..`), on every operating system.

**`//go:embed`** copies files into your executable at build time. You declare a variable: `//go:embed templates/*.html` above `var templates embed.FS`. Typical uses: HTML templates, SQL migrations, static assets, default configuration. The service becomes **one file** again.

{{< part "code" "An fs.FS function tested with a map, and an embedded asset" >}}

### A function over any file system

FindByExtension accepts an fs.FS, so it works for disks, embedded files and test data alike.

```go {output=auto}
package main

import (
	"fmt"
	"io/fs"
	"path"
	"slices"
	"strings"
	"testing/fstest"
)

// FindByExtension returns the paths of all files with the extension, from any file system.
func FindByExtension(fsys fs.FS, ext string) ([]string, error) {
	var found []string
	err := fs.WalkDir(fsys, ".", func(name string, entry fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if !entry.IsDir() && path.Ext(name) == ext {
			found = append(found, name)
		}
		return nil
	})
	return found, err
}

```

### Find, glob and read files

An in-memory file system is built for the demo, then searched, globbed and read.

```go {cont=true}
func main() {
	fsys := fstest.MapFS{
		"README.md":              {Data: []byte("# Project\n")},
		"docs/guide.md":          {Data: []byte("guide")},
		"docs/img/logo.png":      {Data: []byte{0x89, 'P', 'N', 'G'}},
		"templates/page.html":    {Data: []byte("<h1>{{.}}</h1>")},
		"templates/partial.html": {Data: []byte("<p>hi</p>")},
	}

	markdown, _ := FindByExtension(fsys, ".md")
	fmt.Println("markdown files:", markdown)

	html, _ := fs.Glob(fsys, "templates/*.html")
	fmt.Println("glob:", html)

	data, _ := fs.ReadFile(fsys, "docs/guide.md")
	fmt.Printf("ReadFile: %q\n", data)

	subtree, _ := fs.Sub(fsys, "templates")
	entries, _ := fs.ReadDir(subtree, ".")
	var names []string
	for _, entry := range entries {
		names = append(names, entry.Name())
	}
	slices.Sort(names)
	fmt.Println("fs.Sub treats a folder as the root:", names)

```

### Errors and walking

This continues inside the function above. Paths that escape the root are refused, and WalkDir visits every entry.

```go {cont=true}
	_, err := fs.ReadFile(fsys, "../secret")
	fmt.Println("paths that leave the tree are rejected:", err != nil)
	fmt.Println("valid path check:", fs.ValidPath("a/b.txt"), fs.ValidPath("/abs"), fs.ValidPath("a/../b"))

	var sizes []string
	fs.WalkDir(fsys, ".", func(name string, entry fs.DirEntry, err error) error {
		if err == nil && !entry.IsDir() && strings.HasPrefix(name, "docs/") {
			info, _ := entry.Info()
			sizes = append(sizes, fmt.Sprintf("%s=%d", name, info.Size()))
		}
		return nil
	})
	fmt.Println("sizes under docs:", sizes)
}
```

```text {filename="Output"}
markdown files: [README.md docs/guide.md]
glob: [templates/page.html templates/partial.html]
ReadFile: "guide"
fs.Sub treats a folder as the root: [page.html partial.html]
paths that leave the tree are rejected: true
valid path check: true false false
sizes under docs: [docs/guide.md=5 docs/img/logo.png=4]
```

Embedding needs real files next to the Go source, so this block builds a small module and runs it:

```bash {output=auto}
set -e
mkdir embedded && cd embedded
go mod init example.com/embedded > /dev/null 2>&1
mkdir templates
printf 'Hello, {{.Name}}! Welcome to {{.Place}}.\n' > templates/greeting.txt
printf 'Goodbye, {{.Name}}.\n' > templates/farewell.txt
cat > main.go <<'GO'
package main

import (
	"embed"
	"fmt"
	"io/fs"
	"os"
	"text/template"
)

//go:embed templates/*.txt
var templateFiles embed.FS

func main() {
	tmpl := template.Must(template.ParseFS(templateFiles, "templates/*.txt"))
	data := map[string]string{"Name": "Ada", "Place": "the bootcamp"}
	for _, name := range []string{"greeting.txt", "farewell.txt"} {
		if err := tmpl.ExecuteTemplate(os.Stdout, name, data); err != nil {
			fmt.Println("error:", err)
		}
	}
	entries, _ := fs.ReadDir(templateFiles, "templates")
	fmt.Println("files inside the binary:", len(entries))
}
GO
go build -o app .
mv templates templates.moved
./app
```

```text {filename="Output"}
Hello, Ada! Welcome to the bootcamp.
Goodbye, Ada.
files inside the binary: 2
```

Read the results:
- `FindByExtension` takes an `fs.FS`, so one function serves a real directory and a test tree. The `MapFS` needed no disk.
- `fs.Glob`, `fs.ReadFile` and `fs.Sub` work on any file system. `fs.Sub` makes a folder the root of a new `fs.FS`.
- Paths with `..` or a leading slash are **invalid**, so a function that takes `fs.FS` cannot be tricked into leaving the tree.
- The embedded program ran **after the `templates` folder was moved away**. The templates are inside the executable.

{{< part "ops" "Using fs.FS and embed" >}}

- **Accept `fs.FS` in functions that read files.** They become testable with `fstest.MapFS` and reusable with `embed.FS`, `os.DirFS` and zip files.
- **`os.DirFS` is not a sandbox.** It prevents `..` in paths, but symbolic links inside the directory can still point outside. For untrusted trees use `os.Root` (Go 1.24).
- **Embed assets for single-binary deployment,** such as migrations, templates and a default config. Use `embed` for files that change only with the release, not for user data.
- **Embedding adds size.** Every embedded file is in memory-mapped binary data, and in every copy of the program. Do not embed large media.
- **`go:embed` patterns exclude files that start with `.` or `_`** unless you write `all:`. A missing hidden file is a common surprise.
- **Use `embed` with `http.FileServerFS`** (Go 1.22) to serve static assets from the binary, and set caching headers for fingerprinted files.
- **Embedded files are read-only.** To allow overrides, check a path on disk first, then fall back to the embedded copy.
- **Write tests with `fstest.TestFS`** to check that your own `fs.FS` implementation follows the rules.

{{< part "impact" "What you can do now" >}}

- Write functions against `fs.FS`, and test them with `fstest.MapFS`.
- Walk trees with `fs.WalkDir`, and use `fs.Sub`, `fs.Glob` and `fs.ReadFile`.
- Embed files into a binary with `go:embed`, and explain what `os.DirFS` does and does not protect.

{{< callout type="exercise" title="Exercise: Count lines in any file system" >}}
Write `CountLines(fsys fs.FS, ext string) (map[string]int, error)` that returns, for every file with the given extension, its number of lines (use `bufio.Scanner`; an empty file has 0). It must work on `fstest.MapFS` and on `os.DirFS`. Test it with a `MapFS`, and again with a real directory created by `t.TempDir`, and check both give the same answer.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"bufio"
	"io/fs"
	"maps"
	"os"
	"path"
	"path/filepath"
	"testing"
	"testing/fstest"
)

func CountLines(fsys fs.FS, ext string) (map[string]int, error) {
	counts := map[string]int{}
	err := fs.WalkDir(fsys, ".", func(name string, entry fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if entry.IsDir() || path.Ext(name) != ext {
			return nil
		}
		file, err := fsys.Open(name)
		if err != nil {
			return err
		}
		defer file.Close()
		scanner := bufio.NewScanner(file)
		lines := 0
		for scanner.Scan() {
			lines++
		}
		if err := scanner.Err(); err != nil {
			return err
		}
		counts[name] = lines
		return nil
	})
	return counts, err
}

func TestCountLines(t *testing.T) {
	memory := fstest.MapFS{
		"a.txt":       {Data: []byte("one\ntwo\nthree\n")},
		"sub/b.txt":   {Data: []byte("only")},
		"sub/c.txt":   {Data: nil},
		"sub/skip.go": {Data: []byte("package x\n")},
	}
	want := map[string]int{"a.txt": 3, "sub/b.txt": 1, "sub/c.txt": 0}

	got, err := CountLines(memory, ".txt")
	if err != nil || !maps.Equal(got, want) {
		t.Fatalf("MapFS: %v, %v; want %v", got, err, want)
	}

	dir := t.TempDir()
	for name, file := range memory {
		full := filepath.Join(dir, filepath.FromSlash(name))
		if err := os.MkdirAll(filepath.Dir(full), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(full, file.Data, 0o644); err != nil {
			t.Fatal(err)
		}
	}
	got, err = CountLines(os.DirFS(dir), ".txt")
	if err != nil || !maps.Equal(got, want) {
		t.Fatalf("DirFS: %v, %v; want %v", got, err, want)
	}
}
```

</details>

{{< quiz id="fs1" q="What does the fs.FS interface describe?" options="A read-only tree of files, which can be on disk, embedded or in memory|A writable network drive|The Windows file system only" answer="0" explain="fs.FS has one method, Open. Any implementation, such as os.DirFS, embed.FS or fstest.MapFS, can be passed to code that reads files." >}}

**Further reading**

- [Package io/fs](https://pkg.go.dev/io/fs)
- [Package embed](https://pkg.go.dev/embed)
- [Package testing/fstest](https://pkg.go.dev/testing/fstest)
