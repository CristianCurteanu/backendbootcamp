---
title: "HTTP Servers and Routing"
linkTitle: "HTTP Servers and Routing"
description: "Build HTTP servers with net/http: handlers, ServeMux patterns with methods and path parameters, precedence rules, and correct request and response handling."
weight: 1
---

{{< part "concept" "One interface, one router" >}}

The center of `net/http` is a one-method interface:

```text
type Handler interface { ServeHTTP(w http.ResponseWriter, r *http.Request) }
```

A server is a `Handler` that receives every request. `http.HandlerFunc` turns an ordinary function into a `Handler`. The **`http.ServeMux`** is a router that is itself a handler: it picks another handler by the request's method and path.

**Patterns** (Go 1.22 and later) have the form `[METHOD ][HOST]/[PATH]`:
- `"GET /users"`: only `GET` (which also matches `HEAD`). Without a method, any method matches.
- **Wildcards**: `"/users/{id}"` matches one path segment, read with `r.PathValue("id")`. `"/files/{path...}"` matches the rest of the path.
- **`{$}`** anchors an exact match: `"/{$}"` matches only `/`, while `"/"` matches **every** path that nothing else claims.
- A trailing slash (`"/static/"`) matches the whole subtree.
- **Precedence**: the **most specific** pattern wins, so `"/users/new"` beats `"/users/{id}"`, independent of registration order. Two patterns that **overlap without one being more specific** are a conflict, and registration **panics** at startup.
- The mux answers **`404`** for unknown paths and **`405` with an `Allow` header** when the path exists for other methods.

In a handler, `r` carries the **method, URL, headers, body and context**. `w` is how you answer, and **the order matters**: set headers, then call `WriteHeader(status)` (once), then write the body. The first call to `Write` sends a `200` header if you did not set a status, and headers set after that are ignored.

The ServeMux picks the most specific pattern for the method and path, and answers 404 or 405 itself.

```mermaid
flowchart TD
  R["Request: method and path"] --> M{"ServeMux: pattern match"}
  M -->|"most specific wins"| H["Handler"]
  M -->|"path unknown"| N["404 Not Found"]
  M -->|"path known, wrong method"| A["405 and Allow header"]
```

{{< part "code" "Routes, parameters, precedence and responses" >}}

### Register routes with methods and wildcards

Each pattern names a method and a path, with wildcards for path values.

```go {output=auto}
package main

import (
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
)

func main() {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, "home")
	})
	mux.HandleFunc("GET /users/{id}", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprintf(w, "user %s", r.PathValue("id"))
	})
	mux.HandleFunc("GET /users/new", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, "form for a new user") // more specific than {id}
	})
	mux.HandleFunc("POST /users", func(w http.ResponseWriter, r *http.Request) {
		r.ParseForm()
		w.Header().Set("Location", "/users/7")
		w.WriteHeader(http.StatusCreated)
		fmt.Fprintf(w, "created %s", r.PostForm.Get("name"))
	})
	mux.HandleFunc("GET /files/{path...}", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprintf(w, "file %s", r.PathValue("path"))
	})
	mux.HandleFunc("GET /search", func(w http.ResponseWriter, r *http.Request) {
		query := r.URL.Query()
		fmt.Fprintf(w, "q=%q page=%q tags=%v", query.Get("q"), query.Get("page"), query["tag"])
	})
	mux.HandleFunc("/ping/", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprintf(w, "any method, any path below /ping/: %s %s", r.Method, r.URL.Path)
	})
	mux.HandleFunc("GET /late-header", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Before", "yes")
		w.Write([]byte("body")) // the first Write sends the header with status 200
		w.Header().Set("X-After", "ignored")
	})

```

### A helper that sends requests

This continues inside the function above. A test server and a small function that prints the status and body of each request.

```go {cont=true}
	server := httptest.NewServer(mux)
	defer server.Close()
	client := server.Client()

	do := func(method, target, body string) {
		request, _ := http.NewRequest(method, server.URL+target, strings.NewReader(body))
		if body != "" {
			request.Header.Set("Content-Type", "application/x-www-form-urlencoded")
		}
		response, err := client.Do(request)
		if err != nil {
			fmt.Println(err)
			return
		}
		defer response.Body.Close()
		text, _ := io.ReadAll(response.Body)
		extra := ""
		if allow := response.Header.Get("Allow"); allow != "" {
			extra = " [Allow: " + allow + "]"
		}
		if location := response.Header.Get("Location"); location != "" {
			extra += " [Location: " + location + "]"
		}
		fmt.Printf("%-6s %-26s -> %d %s%s\n", method, target, response.StatusCode, strings.TrimSpace(string(text)), extra)
	}

```

### Send the requests and read the results

This continues inside the function above. Each call shows which pattern won, and what the mux answers for unknown paths and methods.

```go {cont=true}
	do("GET", "/", "")
	do("GET", "/users/42", "")
	do("GET", "/users/new", "")
	do("GET", "/files/docs/2025/report.pdf", "")
	do("POST", "/users", "name=Ada")
	do("GET", "/users", "")
	do("DELETE", "/users/42", "")
	do("GET", "/nothing", "")
	do("GET", "/users/42/extra", "")
	do("GET", "/search?q=go+lang&page=2&tag=a&tag=b", "")
	do("PATCH", "/ping/deep/path", "")
	do("GET", "/late-header", "")

	late, _ := client.Get(server.URL + "/late-header")
	late.Body.Close()
	fmt.Printf("header set before the first Write: %q | set after: %q\n", late.Header.Get("X-Before"), late.Header.Get("X-After"))

	func() {
		defer func() { fmt.Println("conflicting patterns panic at registration:", recover() != nil) }()
		conflicting := http.NewServeMux()
		conflicting.HandleFunc("GET /a/{x}", func(http.ResponseWriter, *http.Request) {})
		conflicting.HandleFunc("GET /{y}/b", func(http.ResponseWriter, *http.Request) {})
	}()
}
```

```text {filename="Output"}
GET    /                          -> 200 home
GET    /users/42                  -> 200 user 42
GET    /users/new                 -> 200 form for a new user
GET    /files/docs/2025/report.pdf -> 200 file docs/2025/report.pdf
POST   /users                     -> 201 created Ada [Location: /users/7]
GET    /users                     -> 405 Method Not Allowed [Allow: POST]
DELETE /users/42                  -> 405 Method Not Allowed [Allow: GET, HEAD]
GET    /nothing                   -> 404 404 page not found
GET    /users/42/extra            -> 404 404 page not found
GET    /search?q=go+lang&page=2&tag=a&tag=b -> 200 q="go lang" page="2" tags=[a b]
PATCH  /ping/deep/path            -> 200 any method, any path below /ping/: PATCH /ping/deep/path
GET    /late-header               -> 200 body
header set before the first Write: "yes" | set after: ""
conflicting patterns panic at registration: true
```

Read the results:
- `/users/new` went to the specific handler even though `/users/{id}` also matches. The most specific pattern wins, and the registration order does not matter.
- `GET /users` found no `GET` pattern, but `POST /users` exists, so the answer is **405 with `Allow: POST`**. `DELETE /users/42` got `Allow: GET, HEAD`. Unknown paths got **404**, and `/users/42/extra` is not matched by `{id}`, which matches one segment.
- `{path...}` captured the rest of the path. The query values were decoded (`go+lang` became `go lang`), and a repeated key gave a slice.
- The pattern `"/ping/"` accepted `PATCH` and any deeper path, because it has no method and ends with a slash.
- The header set **after** the first `Write` did not reach the client.
- `/a/{x}` and `/{y}/b` both match `/a/b`, and neither is more specific, so the mux panicked while registering them. This error appears at startup, not under load.

{{< part "ops" "Servers and routing in practice" >}}

- **Use the Go 1.22 mux for most services.** It handles methods, parameters and 405 responses. Add a router package only when you need features such as regex constraints, route groups or sub-router mounting.
- **Always set the status, content type and body in this order,** and only once. A second `WriteHeader` logs `superfluous response.WriteHeader call`. Writing an error after you started the body cannot change the status.
- **Return after `http.Error`.** `http.Error(w, "bad", 400)` writes the response, but it does not stop your handler. Missing `return` is a classic bug that sends two responses.
- **Validate path parameters.** `r.PathValue("id")` is a string from the user. Convert and check it, and answer 400 or 404 on failure.
- **Do not register `"/"` casually.** It catches every unmatched path, so unknown URLs stop returning 404. Use `"/{$}"` for the home page.
- **Handlers run concurrently, one goroutine per connection.** Shared state in handlers needs synchronization, and `go test -race` should cover it.
- **Never trust `r.URL.Path` for file access.** Use `http.FileServer` with `http.Dir`, or `fs.FS`, which clean paths. Do not join request paths into file names yourself.
- **Set `Content-Type` explicitly for non-text responses,** and `X-Content-Type-Options: nosniff` for user content. `Write` sniffs the first 512 bytes when no type is set.
- **Use `ServeMux` as an `http.Handler`.** It composes with middleware (the next lesson), `httptest` and `http.StripPrefix`.

{{< part "impact" "What you can do now" >}}

- Write handlers and register them on `ServeMux` with methods, wildcards, `{$}` and subtree patterns.
- Predict which pattern wins, and when the mux answers 404 or 405.
- Read the request and write the response in the correct order, and avoid the common mistakes.

{{< callout type="exercise" title="Exercise: A small router with tests" >}}
Write `NewRouter() http.Handler` with: `GET /{$}` answering `welcome`, `GET /items/{id}` answering `item <id>` (400 `bad id` when `id` is not a positive integer), `GET /items/latest` answering `latest item`, and `POST /items` answering `201` with `Location: /items/1`. Test with `httptest.NewRecorder` that the precedence works, the 400 case, the 405 for `DELETE /items/1` including its `Allow` header, the 404 for `/unknown`, and the `Location` header.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"strconv"
	"strings"
	"testing"
)

func NewRouter() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, "welcome")
	})
	mux.HandleFunc("GET /items/latest", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, "latest item")
	})
	mux.HandleFunc("GET /items/{id}", func(w http.ResponseWriter, r *http.Request) {
		id, err := strconv.Atoi(r.PathValue("id"))
		if err != nil || id < 1 {
			http.Error(w, "bad id", http.StatusBadRequest)
			return
		}
		fmt.Fprintf(w, "item %d", id)
	})
	mux.HandleFunc("POST /items", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Location", "/items/1")
		w.WriteHeader(http.StatusCreated)
	})
	return mux
}

func TestRouter(t *testing.T) {
	tests := []struct {
		method, target string
		wantStatus     int
		wantBody       string
	}{
		{"GET", "/", 200, "welcome"},
		{"GET", "/items/12", 200, "item 12"},
		{"GET", "/items/latest", 200, "latest item"},
		{"GET", "/items/abc", 400, "bad id"},
		{"GET", "/items/0", 400, "bad id"},
		{"DELETE", "/items/1", 405, ""},
		{"GET", "/unknown", 404, ""},
		{"POST", "/items", 201, ""},
	}
	for _, tt := range tests {
		t.Run(tt.method+" "+tt.target, func(t *testing.T) {
			recorder := httptest.NewRecorder()
			NewRouter().ServeHTTP(recorder, httptest.NewRequest(tt.method, tt.target, nil))
			if recorder.Code != tt.wantStatus {
				t.Errorf("status = %d, want %d", recorder.Code, tt.wantStatus)
			}
			if tt.wantBody != "" && strings.TrimSpace(recorder.Body.String()) != tt.wantBody {
				t.Errorf("body = %q, want %q", recorder.Body.String(), tt.wantBody)
			}
		})
	}

	recorder := httptest.NewRecorder()
	NewRouter().ServeHTTP(recorder, httptest.NewRequest("DELETE", "/items/1", nil))
	if allow := recorder.Header().Get("Allow"); allow != "GET, HEAD" {
		t.Errorf("Allow = %q, want %q", allow, "GET, HEAD")
	}
	recorder = httptest.NewRecorder()
	NewRouter().ServeHTTP(recorder, httptest.NewRequest("POST", "/items", nil))
	if recorder.Header().Get("Location") != "/items/1" {
		t.Errorf("Location = %q", recorder.Header().Get("Location"))
	}
}
```

</details>

{{< quiz id="mux1" q="Which ServeMux pattern wins when /users/new and /users/{id} both match a request?" options="/users/new, because the most specific pattern wins|/users/{id}, because it was registered first|Neither, the mux panics at request time" answer="0" explain="The mux ranks patterns by specificity, so a literal segment beats a wildcard, whatever the registration order. Only truly ambiguous overlaps panic, and they do so when registering." >}}

**Further reading**

- [Go Blog: Routing Enhancements for Go 1.22](https://go.dev/blog/routing-enhancements)
- [Package net/http: ServeMux](https://pkg.go.dev/net/http#ServeMux)
- [MDN: HTTP response status codes](https://developer.mozilla.org/en-US/docs/Web/HTTP/Status)
