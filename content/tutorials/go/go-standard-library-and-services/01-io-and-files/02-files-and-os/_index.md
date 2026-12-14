---
title: "Files and the os Package"
linkTitle: "Files and the os Package"
description: "Read, write and inspect files and directories with os, handle errors with errors.Is, write files atomically with a temp file and rename, and set permissions."
weight: 2
---

{{< part "concept" "Files are readers and writers" >}}

In Go a file is an `*os.File`, and it implements `io.Reader`, `io.Writer`, `io.Closer` and more. Everything from the previous lesson works on it. The `os` package gives you the operations:
- **Whole file:** `os.ReadFile(name)` and `os.WriteFile(name, data, perm)` read and write small files in one call. They open, read or write and close for you.
- **Stream:** `os.Open(name)` opens for reading. `os.Create(name)` creates or **truncates** for writing. `os.OpenFile(name, flags, perm)` gives control with flags such as `os.O_APPEND`, `os.O_CREATE`, `os.O_EXCL` (fail if it exists).
- **Information:** `os.Stat(name)` returns a `fs.FileInfo` (size, mode, modification time, is directory). Check for absence with `errors.Is(err, fs.ErrNotExist)`.
- **Directories:** `os.ReadDir`, `os.MkdirAll`, `os.Remove`, `os.RemoveAll`, `os.Rename`, `os.MkdirTemp`, `os.CreateTemp`.
- **Permissions** are Unix mode bits in `fs.FileMode`: `0o644` is read and write for the owner, read for others. The mode you ask for is reduced by the process `umask`.
- **Environment and process:** `os.Getenv`, `os.LookupEnv`, `os.Args`, `os.Exit`, `os.Hostname`.

Always **close** files you open. For a file you **write**, a failing `Close` can mean the data was not saved, so check its error.

{{< part "code" "Read, write, inspect, and write atomically" >}}

### Write a file atomically

Write to a temporary file in the same directory and rename it, so readers never see a half-written file.

```go {output=auto}
package main

import (
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"slices"
)

// WriteFileAtomic writes to a temporary file in the same directory and renames it over the target,
// so readers see either the old content or the new content, never a half-written file.
func WriteFileAtomic(path string, data []byte, perm fs.FileMode) (err error) {
	temp, err := os.CreateTemp(filepath.Dir(path), filepath.Base(path)+".tmp-*")
	if err != nil {
		return err
	}
	defer func() {
		if err != nil {
			temp.Close()
			os.Remove(temp.Name())
		}
	}()
	if _, err = temp.Write(data); err != nil {
		return err
	}
	if err = temp.Sync(); err != nil { // force the data to disk before the rename
		return err
	}
	if err = temp.Close(); err != nil {
		return err
	}
	if err = os.Chmod(temp.Name(), perm); err != nil {
		return err
	}
	return os.Rename(temp.Name(), path)
}

```

### Create, stat and append

Write, read and stat files, open with flags for appending, and see how O_EXCL refuses to overwrite.

```go {cont=true}
func main() {
	dir, err := os.MkdirTemp("", "files-demo-")
	if err != nil {
		panic(err)
	}
	defer os.RemoveAll(dir)

	path := filepath.Join(dir, "settings.txt")
	if err := os.WriteFile(path, []byte("mode=basic\n"), 0o644); err != nil {
		panic(err)
	}
	data, _ := os.ReadFile(path)
	fmt.Printf("read back: %q\n", data)

	info, _ := os.Stat(path)
	fmt.Println("size:", info.Size(), "| mode:", info.Mode(), "| is dir:", info.IsDir(), "| name:", info.Name())

	_, err = os.Stat(filepath.Join(dir, "missing.txt"))
	fmt.Println("missing file:", errors.Is(err, fs.ErrNotExist))
	var pathError *fs.PathError
	if errors.As(err, &pathError) {
		fmt.Println("operation:", pathError.Op, "| error:", pathError.Err)
	}

	log, _ := os.OpenFile(filepath.Join(dir, "app.log"), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o600)
	fmt.Fprintln(log, "first")
	fmt.Fprintln(log, "second")
	log.Close()
	logData, _ := os.ReadFile(filepath.Join(dir, "app.log"))
	fmt.Printf("append mode: %q\n", logData)

	_, err = os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
	fmt.Println("O_EXCL refuses to overwrite:", errors.Is(err, fs.ErrExist))

```

### Atomic replace, directories and cleanup

This continues inside the function above. Replace a file atomically, create nested directories, find leftovers, and treat a missing file as an expected case.

```go {cont=true}
	if err := WriteFileAtomic(path, []byte("mode=advanced\n"), 0o600); err != nil {
		panic(err)
	}
	data, _ = os.ReadFile(path)
	info, _ = os.Stat(path)
	fmt.Printf("atomic write: %q mode %v\n", data, info.Mode())

	os.MkdirAll(filepath.Join(dir, "a", "b"), 0o755)
	os.WriteFile(filepath.Join(dir, "a", "one.txt"), nil, 0o644)
	entries, _ := os.ReadDir(dir)
	var names []string
	for _, entry := range entries {
		kind := "file"
		if entry.IsDir() {
			kind = "dir"
		}
		names = append(names, entry.Name()+" ("+kind+")")
	}
	slices.Sort(names)
	fmt.Println("directory listing:", names)

	leftovers, _ := filepath.Glob(filepath.Join(dir, "*.tmp-*"))
	fmt.Println("temporary files left behind:", len(leftovers))

	fmt.Println("removing a missing file:", errors.Is(os.Remove(filepath.Join(dir, "nope")), fs.ErrNotExist))
}
```

```text {filename="Output"}
read back: "mode=basic\n"
size: 11 | mode: -rw-r--r-- | is dir: false | name: settings.txt
missing file: true
operation: stat | error: no such file or directory
append mode: "first\nsecond\n"
O_EXCL refuses to overwrite: true
atomic write: "mode=advanced\n" mode -rw-------
directory listing: [a (dir) app.log (file) settings.txt (file)]
temporary files left behind: 0
removing a missing file: true
```

Read the results:
- `os.Stat` and `errors.Is(err, fs.ErrNotExist)` are how you test for a missing file. The error is a `*fs.PathError` that says which operation failed and on which path.
- `O_APPEND` added to the end, and `O_EXCL` made creation fail when the file existed, which is a way to build a lock file.
- The atomic write replaced the content and set the mode `-rw-------`. (The first mode, `-rw-r--r--`, assumes the usual `umask` of `022`.) No temporary files were left. A reader that opened the file during the write saw the old version.
- `os.ReadDir` returns entries **sorted by file name**, and we sorted again to make the demo explicit. `MkdirAll` made two levels at once.

{{< part "ops" "Files in production" >}}

- **Write atomically for files that others read.** Config, state files and caches should use write-temp, sync, rename. Rename is atomic on the same file system, so you cannot leave a half-written file after a crash.
- **Always check the error of `Close` and `Sync` for written files.** A full disk or a network file system reports the failure there.
- **Create files with the least permissions needed.** `0o600` for secrets and tokens, `0o644` for public files, `0o755` for directories. Remember that the mode is reduced by `umask`.
- **Do not trust paths from users.** `filepath.Join(base, userInput)` with `../` escapes `base`. Check with `filepath.IsLocal` (Go 1.20), or open files through `os.Root` (Go 1.24), which refuses to leave its directory.
- **Check and use are two steps.** `Stat` followed by `Open` has a race: the file can change in between. Open it, and handle the error.
- **Avoid `os.ReadFile` for large or untrusted files.** It reads everything into memory. Stream with `os.Open` and `io.Copy`.
- **Use `os.CreateTemp` and `os.MkdirTemp`,** not fixed names in `/tmp`. They create files with unpredictable names and safe modes, which prevents clashes and symlink attacks.
- **Windows differs.** Renaming over an open file can fail, and permission bits are limited. Test file code on the systems you ship to.
- **Remember `os.Exit` skips deferred calls.** Clean up temporary files before exiting, or return from `main` normally.

{{< part "impact" "What you can do now" >}}

- Read, write, append, stat and list files, and test for missing files with `errors.Is`.
- Write files atomically so that a crash never leaves a half-written file.
- Choose file permissions, and defend against path traversal from user input.

{{< callout type="exercise" title="Exercise: Rotate a log file safely" >}}
Write `AppendLine(path, line string) error` that appends the line plus a newline, creating the file with mode `0o600` when it is missing, and `Rotate(path string, maxBytes int64) (rotated bool, err error)` that renames `path` to `path.1` when the file is larger than `maxBytes` (replacing an existing `path.1`), and returns `false` without error when the file is missing or small enough. Test appending, creation mode, rotation and the missing-file case.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"errors"
	"io/fs"
	"os"
	"path/filepath"
	"testing"
)

func AppendLine(path, line string) error {
	file, err := os.OpenFile(path, os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o600)
	if err != nil {
		return err
	}
	if _, err := file.WriteString(line + "\n"); err != nil {
		file.Close()
		return err
	}
	return file.Close() // a failing Close can mean that the data was lost
}

func Rotate(path string, maxBytes int64) (bool, error) {
	info, err := os.Stat(path)
	if errors.Is(err, fs.ErrNotExist) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	if info.Size() <= maxBytes {
		return false, nil
	}
	if err := os.Rename(path, path+".1"); err != nil { // replaces an existing .1 file
		return false, err
	}
	return true, nil
}

func TestAppendAndRotate(t *testing.T) {
	path := filepath.Join(t.TempDir(), "app.log")

	if rotated, err := Rotate(path, 10); rotated || err != nil {
		t.Fatalf("missing file: rotated=%v err=%v", rotated, err)
	}
	if err := AppendLine(path, "first"); err != nil {
		t.Fatal(err)
	}
	if err := AppendLine(path, "second"); err != nil {
		t.Fatal(err)
	}
	data, _ := os.ReadFile(path)
	if string(data) != "first\nsecond\n" {
		t.Errorf("content = %q", data)
	}
	if info, _ := os.Stat(path); info.Mode().Perm() != 0o600 {
		t.Errorf("mode = %v, want 0600", info.Mode().Perm())
	}
	if rotated, err := Rotate(path, 100); rotated || err != nil {
		t.Errorf("small file: rotated=%v err=%v", rotated, err)
	}
	if rotated, err := Rotate(path, 5); !rotated || err != nil {
		t.Fatalf("large file: rotated=%v err=%v", rotated, err)
	}
	if _, err := os.Stat(path); !errors.Is(err, fs.ErrNotExist) {
		t.Error("the live file should be gone after rotation")
	}
	old, _ := os.ReadFile(path + ".1")
	if string(old) != "first\nsecond\n" {
		t.Errorf("rotated content = %q", old)
	}
	AppendLine(path, "third")
	if rotated, _ := Rotate(path, 1); !rotated {
		t.Fatal("second rotation did not happen")
	}
	old, _ = os.ReadFile(path + ".1")
	if string(old) != "third\n" {
		t.Errorf("an old rotation should be replaced, got %q", old)
	}
}
```

</details>

{{< quiz id="file1" q="Why does an atomic file write use a temporary file and a rename?" options="Rename is atomic, so readers see either the old or the new file and never a half-written one|It makes the write faster|Temporary files are not subject to permissions" answer="0" explain="A rename on the same file system replaces the target in one step. If the program crashes before the rename, the old file is still intact." >}}

**Further reading**

- [Package os](https://pkg.go.dev/os)
- [Package io/fs](https://pkg.go.dev/io/fs)
- [Go Blog: Traversal-resistant file APIs](https://go.dev/blog/osroot)
