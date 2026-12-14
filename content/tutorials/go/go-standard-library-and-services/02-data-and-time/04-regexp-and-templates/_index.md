---
title: "Regular Expressions and Templates"
linkTitle: "Regular Expressions and Templates"
description: "Match and extract text with the linear-time regexp package, and generate text and safe HTML with text/template and html/template."
weight: 4
---

{{< part "concept" "Patterns and templates" >}}

**Regular expressions.** The `regexp` package uses the **RE2** engine, which guarantees **linear time** in the size of the input. There is no backtracking, so a pattern cannot cause the catastrophic slowdowns ("ReDoS") that some other languages suffer. The price: no backreferences and no lookaheads.
- `regexp.MustCompile(pattern)` panics on a bad pattern, so use it for **constants**, in a package-level variable, compiled **once**. `regexp.Compile` returns an error for patterns that come from users.
- Methods: `MatchString`, `FindString`, `FindStringSubmatch` (the groups), `FindAllString`, `ReplaceAllString` (with `$1` or `${name}`), `ReplaceAllStringFunc`, `Split`, and `SubexpNames` for **named groups** `(?P<name>...)`.
- Use raw strings (backticks) for patterns, to avoid doubling backslashes. `regexp.QuoteMeta` escapes user text that must match literally.

**Templates.** `text/template` fills a text with data: `{{.Field}}`, `{{if .Admin}}`, `{{range .Items}}`, pipelines `{{.Name | upper}}`, and custom functions with `Funcs`. **`html/template`** has the same syntax and **escapes the output for the context** (HTML text, attributes, URLs, JavaScript), which prevents cross-site scripting. Use `html/template` for every HTML page.

{{< part "code" "Extract with regexp, render with templates" >}}

### Match, capture and parse a log line

A compiled regular expression with named groups turns a log line into fields.

```go {output=auto}
package main

import (
	"fmt"
	htmltemplate "html/template"
	"os"
	"regexp"
	"strings"
	"text/template"
)

var accessLine = regexp.MustCompile(`^(?P<ip>\d+\.\d+\.\d+\.\d+) \S+ \S+ \[(?P<time>[^\]]+)\] "(?P<method>[A-Z]+) (?P<path>\S+) HTTP/[\d.]+" (?P<status>\d{3}) (?P<size>\d+|-)$`)

func parse(line string) (map[string]string, bool) {
	match := accessLine.FindStringSubmatch(line)
	if match == nil {
		return nil, false
	}
	fields := map[string]string{}
	for i, name := range accessLine.SubexpNames() {
		if name != "" {
			fields[name] = match[i]
		}
	}
	return fields, true
}

func main() {
	line := `203.0.113.9 - - [15/Jan/2025:10:00:01 +0000] "GET /api/users?id=7 HTTP/1.1" 200 512`
	fields, ok := parse(line)
	fmt.Println(ok, fields["ip"], fields["method"], fields["path"], fields["status"], fields["size"])
	_, ok = parse("not a log line")
	fmt.Println("garbage matches:", ok)

```

### Find, replace and escape

This continues inside the function above. FindAll, ReplaceAllString with groups, QuoteMeta for user input, and the error for a bad pattern.

```go {cont=true}
	digits := regexp.MustCompile(`\d+`)
	text := "order 12 shipped 3 items on day 45"
	fmt.Println(digits.FindAllString(text, -1), digits.FindString(text), digits.FindStringIndex(text))
	fmt.Println(digits.ReplaceAllString(text, "#"))
	fmt.Println(digits.ReplaceAllStringFunc(text, func(n string) string { return "<" + n + ">" }))

	dates := regexp.MustCompile(`(\d{4})-(\d{2})-(\d{2})`)
	fmt.Println(dates.ReplaceAllString("released 2025-01-15", "$3/$2/$1"))
	named := regexp.MustCompile(`(?P<key>\w+)=(?P<value>\w+)`)
	fmt.Println(named.ReplaceAllString("a=1 b=2", "${value}:${key}"))

	userInput := "1+1=2 (really?)"
	literal := regexp.MustCompile(regexp.QuoteMeta(userInput))
	fmt.Println("QuoteMeta pattern:", literal.String(), "| matches the text itself:", literal.MatchString("so "+userInput))

	_, err := regexp.Compile(`(unclosed`)
	fmt.Println("invalid pattern:", err)
	_, err = regexp.Compile(`(?=lookahead)`)
	fmt.Println("lookahead is not supported:", err != nil)

```

### Templates

This continues inside the function above. text/template builds output with functions and loops, and html/template escapes hostile input.

```go {cont=true}
	funcs := template.FuncMap{"upper": strings.ToUpper, "money": func(cents int) string { return fmt.Sprintf("%d.%02d", cents/100, cents%100) }}
	report := template.Must(template.New("report").Funcs(funcs).Funcs(template.FuncMap{"inc": func(i int) int { return i + 1 }}).Parse(
		`Order {{.ID}} for {{.Customer | upper}}
{{range $i, $item := .Items}}{{$i | inc}}. {{$item.Name}} x{{$item.Qty}} = {{money $item.Cents}}
{{else}}(no items)
{{end}}{{if .Paid}}PAID{{else}}DUE: {{money .Total}}{{end}}
`))
	type Item struct {
		Name  string
		Qty   int
		Cents int
	}
	order := struct {
		ID       int
		Customer string
		Items    []Item
		Paid     bool
		Total    int
	}{42, "ada", []Item{{"Tea", 2, 700}, {"Cake", 1, 450}}, false, 1850}
	report.Execute(os.Stdout, order)

	hostile := `<script>alert("x")</script>`
	plain := template.Must(template.New("t").Parse("text/template: {{.}}\n"))
	plain.Execute(os.Stdout, hostile)
	safe := htmltemplate.Must(htmltemplate.New("t").Parse(`html/template: <p title="{{.}}">{{.}}</p>` + "\n"))
	safe.Execute(os.Stdout, hostile)
}
```

```text {filename="Output"}
true 203.0.113.9 GET /api/users?id=7 200 512
garbage matches: false
[12 3 45] 12 [6 8]
order # shipped # items on day #
order <12> shipped <3> items on day <45>
released 15/01/2025
1:a 2:b
QuoteMeta pattern: 1\+1=2 \(really\?\) | matches the text itself: true
invalid pattern: error parsing regexp: missing closing ): `(unclosed`
lookahead is not supported: true
Order 42 for ADA
1. Tea x2 = 7.00
2. Cake x1 = 4.50
DUE: 18.50
text/template: <script>alert("x")</script>
html/template: <p title="&lt;script&gt;alert(&#34;x&#34;)&lt;/script&gt;">&lt;script&gt;alert(&#34;x&#34;)&lt;/script&gt;</p>
```

Read the results:
- Named groups turned a log line into a map with the IP, method, path, status and size. A line that does not match returns `nil` and no panic.
- `FindAllString(text, -1)` returned every match, and `ReplaceAllString` used `$3/$2/$1` and `${value}:${key}` to rearrange groups.
- `QuoteMeta` made user text match literally: `+`, `(`, `?` and `.` have no special meaning in the result.
- The report template ran a **pipeline** (`.Customer | upper`), a **custom function** (`money`), a `range` with an index, an `else` for the empty case and an `if`.
- With the same hostile input, `text/template` printed the raw `<script>` tag, and `html/template` **escaped** it in the text and in the attribute. It is the right tool for web pages.

{{< part "ops" "Using regexp and templates safely" >}}

- **Compile once.** `regexp.MustCompile` in a function that runs per request wastes CPU. Put it in a package-level `var`.
- **RE2 is linear time, but still not free.** A complicated pattern over megabytes is slow. Anchor patterns (`^...$`), keep them simple, and limit the input size.
- **Do not parse structured formats with regexes.** Use `encoding/json`, `net/url`, `net/mail` or an HTML parser. A regex for emails or HTML is a source of bugs.
- **Escape user input in patterns with `QuoteMeta`,** and prefer `strings.Contains` or `strings.Cut` when the match is literal.
- **Use `html/template` for HTML, always.** `text/template` does no escaping, so putting user data into HTML with it is an XSS hole. In `html/template`, do not convert user input to `template.HTML` unless it is already sanitized.
- **Parse templates once, at startup,** with `template.Must`, so errors fail fast. Execute them per request, which is safe for concurrent use. Embed template files with `go:embed`.
- **Handle template execution errors.** A template that fails halfway has already written part of the output. Execute into a `bytes.Buffer` first, then write the buffer, when you need all-or-nothing.
- **Keep logic out of templates.** Prepare data in Go, and use templates for layout. Complex conditions in templates are hard to test.

{{< part "impact" "What you can do now" >}}

- Write RE2 patterns with named groups, and extract, replace and split text with them.
- Explain why Go's regular expressions are safe from catastrophic backtracking, and what they cannot do.
- Render text with `text/template`, and HTML with `html/template`, and say why the choice matters.

{{< callout type="exercise" title="Exercise: Extract and render" >}}
Write `ExtractVersions(text string) []string` returning every version of the form `v1.2.3` (digits, `v` prefix, three parts) in the order found, without duplicates, using one compiled package-level regular expression. Then write `RenderList(w io.Writer, title string, items []string) error` using `html/template` that renders a heading and a `<ul>` of items, so that `<b>` in an item appears escaped. Test both, including that no item can inject a tag.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"bytes"
	"html/template"
	"io"
	"regexp"
	"slices"
	"strings"
	"testing"
)

var versionPattern = regexp.MustCompile(`\bv\d+\.\d+\.\d+\b`)

func ExtractVersions(text string) []string {
	var versions []string
	for _, version := range versionPattern.FindAllString(text, -1) {
		if !slices.Contains(versions, version) {
			versions = append(versions, version)
		}
	}
	return versions
}

var listTemplate = template.Must(template.New("list").Parse(
	`<h1>{{.Title}}</h1>
<ul>
{{range .Items}}<li>{{.}}</li>
{{end}}</ul>
`))

func RenderList(w io.Writer, title string, items []string) error {
	return listTemplate.Execute(w, struct {
		Title string
		Items []string
	}{title, items})
}

func TestExtractVersions(t *testing.T) {
	text := "Upgrade from v1.2.3 to v1.10.0, not v1.2 or 1.2.3 or xv2.0.0. Stay on v1.2.3 if unsure."
	got := ExtractVersions(text)
	if !slices.Equal(got, []string{"v1.2.3", "v1.10.0"}) {
		t.Errorf("ExtractVersions = %v", got)
	}
	if len(ExtractVersions("nothing here")) != 0 {
		t.Error("no versions expected")
	}
}

func TestRenderListEscapes(t *testing.T) {
	var out bytes.Buffer
	if err := RenderList(&out, "Tags & <more>", []string{"plain", "<b>bold</b>", `"quoted"`}); err != nil {
		t.Fatal(err)
	}
	html := out.String()
	if strings.Contains(html, "<b>") || strings.Contains(html, "<more>") {
		t.Errorf("user text was not escaped: %s", html)
	}
	for _, want := range []string{"<h1>Tags &amp; &lt;more&gt;</h1>", "<li>plain</li>", "<li>&lt;b&gt;bold&lt;/b&gt;</li>"} {
		if !strings.Contains(html, want) {
			t.Errorf("missing %q in %s", want, html)
		}
	}
}
```

</details>

{{< quiz id="re1" q="Why is Go's regexp package safe from catastrophic backtracking?" options="It uses the RE2 engine, which runs in time linear in the input size|It limits patterns to 10 characters|It runs every match in a separate goroutine" answer="0" explain="RE2 avoids backtracking, so matching time grows linearly with the input. The trade-off is that backreferences and lookaheads are not supported." >}}

**Further reading**

- [Package regexp](https://pkg.go.dev/regexp)
- [Package html/template](https://pkg.go.dev/html/template)
- [RE2 syntax](https://github.com/google/re2/wiki/Syntax)
