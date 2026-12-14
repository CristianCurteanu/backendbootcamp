---
title: "Strings, Runes and Bytes"
linkTitle: "Strings, Runes and Bytes"
description: "Understand strings as immutable UTF-8 bytes, the difference between bytes and runes, and handle text safely with the strings, strconv and unicode packages."
weight: 5
---

{{< part "concept" "Text is bytes, and a character is a rune" >}}

A Go **string** is an **immutable sequence of bytes**. By convention, and in all source code, those bytes are **UTF-8** text. The consequences are the heart of this lesson:
- **`len(s)` counts bytes**, not characters. The letter `é` takes two bytes, and `€` takes three.
- **`s[i]` is a byte** (`uint8`), not a character.
- A **`rune`** (alias of `int32`) holds one Unicode **code point**. `for i, r := range s` decodes the string and gives each rune with its **starting byte position**.
- **`[]byte(s)`** and **`[]rune(s)`** convert to a mutable slice of bytes or code points (both **copy**). `string(...)` converts back.
- You **cannot modify a string in place.** To change text, build a new string.

Most text work uses the **`strings`** package (`Fields`, `Split`, `Join`, `Contains`, `HasPrefix`, `TrimSpace`, `Replace`, `Cut`, `EqualFold`), **`strings.Builder`** to build large strings efficiently, **`strconv`** to convert between text and numbers, and **`unicode`** and **`unicode/utf8`** to classify and count characters.

Even a rune is not always what a person sees as one character (an emoji with a skin tone, or a letter with a combining accent, uses several runes). For most backend work, runes are the right level.

{{< part "code" "Bytes, runes and the strings package" >}}

### Bytes, runes and the strings package

A string is a sequence of bytes, a rune is a Unicode code point, and the strings package splits and searches.

```go {output=auto}
package main

import (
	"fmt"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"
)

func main() {
	word := "naïve €5"
	fmt.Println("bytes:", len(word), "| runes:", utf8.RuneCountInString(word), "| byte 2 is", word[2], "| rune view:", []rune(word)[2])
	for position, r := range "aé€" {
		fmt.Printf("%q at byte %d is %d bytes long; ", r, position, utf8.RuneLen(r))
	}
	fmt.Println()
	fmt.Println("slicing by bytes can cut a character in half:", utf8.ValidString("é"[:1]))

	runes := []rune("héllo")
	runes[0] = 'H'
	fmt.Println("edited through []rune:", string(runes))

	fmt.Println(strings.Fields("  split   on  any whitespace "))
	fmt.Println(strings.Split("a,b,,c", ","), len(strings.Split("a,b,,c", ",")))
	fmt.Println(strings.Join([]string{"x", "y", "z"}, "-"))
	fmt.Println(strings.Contains("seafood", "foo"), strings.HasPrefix("config.yaml", "config"), strings.HasSuffix("config.yaml", ".json"))
	fmt.Println(strings.ReplaceAll("a.b.c", ".", "/"), strings.ToUpper("go"), strings.Repeat("=", 5))
	fmt.Println(strings.EqualFold("Straße", "STRASSE"), strings.EqualFold("Go", "GO"))

	if key, value, found := strings.Cut("name=Ada=Lovelace", "="); found {
		fmt.Printf("Cut: key=%q value=%q\n", key, value)
	}

```

### Build strings, convert numbers, and meet invalid UTF-8

This continues inside the function above. A Builder avoids repeated copying, strconv converts to and from numbers, and bad bytes become replacement characters.

```go {cont=true}
	var builder strings.Builder
	for i := 1; i <= 3; i++ {
		fmt.Fprintf(&builder, "[%d]", i)
	}
	builder.WriteString("!")
	fmt.Println("builder:", builder.String(), builder.Len())

	n, err := strconv.Atoi("123")
	fmt.Println(n+1, err)
	_, err = strconv.Atoi("12.5")
	fmt.Println("Atoi error:", err)
	f, _ := strconv.ParseFloat("2.50", 64)
	b, _ := strconv.ParseBool("true")
	fmt.Println(f, b, strconv.Itoa(99)+"!", strconv.Quote("tab\there"), strconv.FormatInt(255, 2))

	letters, digits, spaces := 0, 0, 0
	for _, r := range "Go 1.25 é!" {
		switch {
		case unicode.IsLetter(r):
			letters++
		case unicode.IsDigit(r):
			digits++
		case unicode.IsSpace(r):
			spaces++
		}
	}
	fmt.Println("letters, digits, spaces:", letters, digits, spaces)

	bad := "ok\xffok"
	fmt.Println("invalid UTF-8:", utf8.ValidString(bad), "| range yields:", []rune(bad)[2] == utf8.RuneError)
}
```

```text {filename="Output"}
bytes: 11 | runes: 8 | byte 2 is 195 | rune view: 239
'a' at byte 0 is 1 bytes long; 'é' at byte 1 is 2 bytes long; '€' at byte 3 is 3 bytes long; 
slicing by bytes can cut a character in half: false
edited through []rune: Héllo
[split on any whitespace]
[a b  c] 4
x-y-z
true true false
a/b/c GO =====
false true
Cut: key="name" value="Ada=Lovelace"
builder: [1][2][3]! 10
124 <nil>
Atoi error: strconv.Atoi: parsing "12.5": invalid syntax
2.5 true 99! "tab\there" 11111111
letters, digits, spaces: 3 3 2
invalid UTF-8: false | range yields: true
```

Strings cannot be modified in place:

```go {expect=error}
package main

import "fmt"

func main() {
	name := "gopher"
	name[0] = 'G'
	fmt.Println(name)
}
```

```text {filename="Output"}
./main.go:7:2: cannot assign to name[0] (neither addressable nor a map index expression)
```

Read the results:
- `naïve €5` is 8 characters but 11 bytes. `word[2]` is the **first byte** of `ï`, which is not a printable character by itself, and `[]rune(word)[2]` is the code point of `ï`.
- `range` gives each rune with the **byte offset** where it starts, so positions skip: `a` at 0, `é` at 1, `€` at 3.
- `strings.Split("a,b,,c", ",")` returns **four** parts, including an empty one, and `Fields` splits on any run of whitespace and never returns empty strings.
- `strings.EqualFold("Straße", "STRASSE")` is `false`: it uses simple Unicode case folding, which maps one rune to one rune, so `ß` does not match `SS`. Full language-aware comparison needs `golang.org/x/text`.
- `strings.Cut` splits at the **first** separator, which is the clean way to parse `key=value`.
- `strconv.Atoi` returns an error value with the failing text, and `strconv` formats and parses in other bases too.
- A string with a bad byte is still a valid Go string. `range` and `[]rune` replace the bad byte with the replacement rune `U+FFFD`.

{{< part "ops" "Text in services" >}}

- **Limit sizes in bytes, and lengths for people in runes.** A "maximum 100 characters" form field counts runes (`utf8.RuneCountInString`), and a database column or a network protocol limit usually counts bytes (`len`). Mixing the two is a classic bug.
- **Never build a big string with `+=` in a loop.** Each `+=` copies the whole string, so the loop is quadratic. Use `strings.Builder`, `strings.Join` or `bytes.Buffer`.
- **Validate untrusted text.** `utf8.ValidString` finds invalid UTF-8. JSON encoding replaces invalid bytes, and databases may reject them.
- **Truncate on rune boundaries.** `s[:100]` can cut a multi-byte character. Convert to `[]rune` or walk with `range` to find the boundary.
- **Compare text carefully.** `==` compares bytes. For case-insensitive comparison use `strings.EqualFold`, not `ToLower` on both sides. Text that looks the same can use different Unicode forms (normalization), which needs the `golang.org/x/text` module.
- **Use `strconv` and check the error.** `Atoi`, `ParseInt` (with a bit size) and `ParseFloat` return errors that you must handle, and `ParseInt` can detect values that do not fit.
- **Prefer `strings.Cut`, `Fields` and `Split` over regular expressions** for simple parsing. They are faster and easier to read.
- **A conversion `[]byte(s)` allocates.** In hot paths, work with `[]byte` from the start, as `bufio` and `bytes` do, or write to an `io.Writer`.

{{< part "impact" "What you can do now" >}}

- Explain bytes, runes and strings, and why `len` is not the number of characters.
- Use the `strings`, `strconv` and `unicode` packages for everyday text handling.
- Build strings efficiently, and truncate and validate text safely.

{{< callout type="exercise" title="Exercise: Safe text helpers" >}}
Write `reverse(s string) string` that reverses the **runes**, `truncate(s string, max int) string` that keeps at most `max` **runes** and appends `"..."` only when it shortened the text, and `isPalindrome(s string) bool` that ignores case and everything that is not a letter or digit. Check `reverse("héllo") == "olléh"`, `truncate("héllo wörld", 5) == "héllo..."`, `truncate("hi", 5) == "hi"`, and that `"A man, a plan, a canal: Panama"` is a palindrome.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"fmt"
	"strings"
	"unicode"
)

func reverse(s string) string {
	runes := []rune(s)
	for i, j := 0, len(runes)-1; i < j; i, j = i+1, j-1 {
		runes[i], runes[j] = runes[j], runes[i]
	}
	return string(runes)
}

func truncate(s string, max int) string {
	runes := []rune(s)
	if len(runes) <= max {
		return s
	}
	return string(runes[:max]) + "..."
}

func isPalindrome(s string) bool {
	var cleaned []rune
	for _, r := range strings.ToLower(s) {
		if unicode.IsLetter(r) || unicode.IsDigit(r) {
			cleaned = append(cleaned, r)
		}
	}
	for i, j := 0, len(cleaned)-1; i < j; i, j = i+1, j-1 {
		if cleaned[i] != cleaned[j] {
			return false
		}
	}
	return true
}

func main() {
	checks := []struct {
		name string
		ok   bool
	}{
		{"reverse", reverse("héllo") == "olléh"},
		{"reverse empty", reverse("") == ""},
		{"truncate long", truncate("héllo wörld", 5) == "héllo..."},
		{"truncate short", truncate("hi", 5) == "hi"},
		{"truncate exact", truncate("abc", 3) == "abc"},
		{"palindrome", isPalindrome("A man, a plan, a canal: Panama")},
		{"not palindrome", !isPalindrome("hello")},
	}
	for _, c := range checks {
		if !c.ok {
			panic("failed: " + c.name)
		}
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="str1" q="What does len return for the string héllo in Go?" options="6, the number of bytes|5, the number of characters|2" answer="0" explain="The letter é takes two bytes in UTF-8, so the string has six bytes. Use utf8.RuneCountInString to count characters." >}}

**Further reading**

- [Go Blog: Strings, bytes, runes and characters in Go](https://go.dev/blog/strings)
- [Package strings](https://pkg.go.dev/strings)
- [Package unicode/utf8](https://pkg.go.dev/unicode/utf8)
