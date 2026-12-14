---
title: "JSON API Design"
linkTitle: "JSON API Design"
description: "Design JSON APIs that behave: strict request decoding with limits, consistent error bodies, field validation, pagination, and the right status codes."
weight: 3
---

{{< part "concept" "An API is a contract" >}}

A JSON API is used by programs that you do not control, so its behavior must be **predictable**. Four areas decide whether it is pleasant or painful:
- **Requests are strict.** Check `Content-Type: application/json` (answer `415` otherwise), limit the body (`413`), reject unknown fields and trailing data after the JSON value (`400`), and validate the fields (`422` or `400`).
- **Errors have one shape.** Clients should be able to parse every failure the same way. A widely used shape is **Problem Details** (RFC 9457, `application/problem+json`) with `type`, `title`, `status`, `detail`, plus your own members such as a list of field errors.
- **Status codes mean something.** `200` OK, `201` Created (with `Location`), `204` No Content, `400` malformed request, `401` not authenticated, `403` not allowed, `404` not found, `409` conflict, `422` valid syntax but invalid content, `429` too many requests, `500` your bug, `503` temporarily unavailable.
- **Collections are paginated.** Never return an unbounded list. Accept `limit` and `offset` (or a cursor), apply a **default and a maximum**, and include enough information for the client to get the next page.

Write helpers once (`decodeJSON`, `writeJSON`, `writeProblem`), and use them in every handler, so the behavior is the same everywhere.

Validate in layers and answer each failure with the right status and one error shape.

```mermaid
flowchart TD
  R["Request"] --> T{"Content-Type JSON?"}
  T -->|no| E1["415"]
  T -->|yes| S{"Body under the size limit?"}
  S -->|no| E2["413"]
  S -->|yes| P{"Valid JSON, known fields?"}
  P -->|no| E3["400"]
  P -->|yes| V{"Fields valid?"}
  V -->|no| E4["422 with field errors"]
  V -->|yes| OK["201 Created"]
```

{{< part "code" "Strict decoding, validation errors and pagination" >}}

### Error types and response helpers

One error shape and two helpers write every response.

```go {output=auto}
package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"mime"
	"net/http"
	"net/http/httptest"
	"net/mail"
	"strconv"
	"strings"
)

type FieldError struct {
	Field   string `json:"field"`
	Message string `json:"message"`
}

type Problem struct {
	Title  string       `json:"title"`
	Status int          `json:"status"`
	Detail string       `json:"detail,omitempty"`
	Errors []FieldError `json:"errors,omitempty"`
}

func writeJSON(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(value)
}

func writeProblem(w http.ResponseWriter, status int, detail string, fields ...FieldError) {
	w.Header().Set("Content-Type", "application/problem+json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(Problem{Title: http.StatusText(status), Status: status, Detail: detail, Errors: fields})
}

```

### Decode requests strictly

One function enforces the content type, the size, unknown fields and a single JSON value.

```go {cont=true}
// decodeJSON reads exactly one JSON value, strictly, and reports the right status.
func decodeJSON(w http.ResponseWriter, r *http.Request, destination any) (status int, err error) {
	mediaType, _, _ := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if mediaType != "application/json" {
		return http.StatusUnsupportedMediaType, errors.New("Content-Type must be application/json")
	}
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<10))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(destination); err != nil {
		var tooBig *http.MaxBytesError
		var typeErr *json.UnmarshalTypeError
		switch {
		case errors.As(err, &tooBig):
			return http.StatusRequestEntityTooLarge, errors.New("body is too large")
		case errors.As(err, &typeErr):
			return http.StatusBadRequest, fmt.Errorf("field %q has the wrong type, expected %s", typeErr.Field, typeErr.Type)
		default:
			return http.StatusBadRequest, errors.New("body is not valid JSON for this endpoint")
		}
	}
	if _, err := decoder.Token(); err != io.EOF {
		return http.StatusBadRequest, errors.New("body must contain a single JSON value")
	}
	return 0, nil
}

```

### Validate fields and parse pages

Validation collects every problem, and pagination applies defaults and limits.

```go {cont=true}
type CreateUser struct {
	Name  string `json:"name"`
	Email string `json:"email"`
	Age   int    `json:"age"`
}

func (c CreateUser) Validate() []FieldError {
	var problems []FieldError
	if strings.TrimSpace(c.Name) == "" {
		problems = append(problems, FieldError{"name", "is required"})
	}
	if _, err := mail.ParseAddress(c.Email); err != nil {
		problems = append(problems, FieldError{"email", "must be a valid email address"})
	}
	if c.Age < 18 || c.Age > 120 {
		problems = append(problems, FieldError{"age", "must be between 18 and 120"})
	}
	return problems
}

func parsePage(r *http.Request) (limit, offset int, err error) {
	limit, offset = 20, 0
	query := r.URL.Query()
	if text := query.Get("limit"); text != "" {
		if limit, err = strconv.Atoi(text); err != nil || limit < 1 || limit > 100 {
			return 0, 0, errors.New("limit must be a number from 1 to 100")
		}
	}
	if text := query.Get("offset"); text != "" {
		if offset, err = strconv.Atoi(text); err != nil || offset < 0 {
			return 0, 0, errors.New("offset must be a number from 0")
		}
	}
	return limit, offset, nil
}

```

### Register the handlers

Two endpoints use the helpers, one to create users and one to list them with paging.

```go {cont=true}
func main() {
	mux := http.NewServeMux()
	mux.HandleFunc("POST /users", func(w http.ResponseWriter, r *http.Request) {
		var input CreateUser
		if status, err := decodeJSON(w, r, &input); err != nil {
			writeProblem(w, status, err.Error())
			return
		}
		if problems := input.Validate(); len(problems) > 0 {
			writeProblem(w, http.StatusUnprocessableEntity, "the request has invalid fields", problems...)
			return
		}
		w.Header().Set("Location", "/users/1")
		writeJSON(w, http.StatusCreated, map[string]any{"id": 1, "name": input.Name})
	})
	mux.HandleFunc("GET /users", func(w http.ResponseWriter, r *http.Request) {
		limit, offset, err := parsePage(r)
		if err != nil {
			writeProblem(w, http.StatusBadRequest, err.Error())
			return
		}
		const total = 45
		end := min(offset+limit, total)
		page := map[string]any{"limit": limit, "offset": offset, "total": total, "count": max(end-offset, 0)}
		if end < total {
			page["next_offset"] = end
		}
		writeJSON(w, http.StatusOK, page)
	})

```

### Send requests and read the answers

This continues inside the function above. A helper sends each request, and the ten calls show every status code.

```go {cont=true}
	call := func(method, target, contentType, body string) {
		request := httptest.NewRequest(method, target, strings.NewReader(body))
		if contentType != "" {
			request.Header.Set("Content-Type", contentType)
		}
		recorder := httptest.NewRecorder()
		mux.ServeHTTP(recorder, request)
		fmt.Printf("%d %s | %s\n", recorder.Code, recorder.Header().Get("Content-Type"), strings.TrimSpace(recorder.Body.String()))
	}

	call("POST", "/users", "application/json", `{"name":"Ada","email":"ada@example.com","age":36}`)
	call("POST", "/users", "application/json; charset=utf-8", `{"name":"","email":"nope","age":5}`)
	call("POST", "/users", "text/plain", `{"name":"Ada"}`)
	call("POST", "/users", "application/json", `{"name":"Ada","admin":true}`)
	call("POST", "/users", "application/json", `{"name":"Ada","age":"old"}`)
	call("POST", "/users", "application/json", `{"name":"Ada"} {"name":"Bob"}`)
	call("POST", "/users", "application/json", `{"name":"`+strings.Repeat("x", 2000)+`"}`)
	call("GET", "/users", "", "")
	call("GET", "/users?limit=10&offset=40", "", "")
	call("GET", "/users?limit=1000", "", "")
}
```

```text {filename="Output"}
201 application/json | {"id":1,"name":"Ada"}
422 application/problem+json | {"title":"Unprocessable Entity","status":422,"detail":"the request has invalid fields","errors":[{"field":"name","message":"is required"},{"field":"email","message":"must be a valid email address"},{"field":"age","message":"must be between 18 and 120"}]}
415 application/problem+json | {"title":"Unsupported Media Type","status":415,"detail":"Content-Type must be application/json"}
400 application/problem+json | {"title":"Bad Request","status":400,"detail":"body is not valid JSON for this endpoint"}
400 application/problem+json | {"title":"Bad Request","status":400,"detail":"field \"age\" has the wrong type, expected int"}
400 application/problem+json | {"title":"Bad Request","status":400,"detail":"body must contain a single JSON value"}
413 application/problem+json | {"title":"Request Entity Too Large","status":413,"detail":"body is too large"}
200 application/json | {"count":20,"limit":20,"next_offset":20,"offset":0,"total":45}
200 application/json | {"count":5,"limit":10,"offset":40,"total":45}
400 application/problem+json | {"title":"Bad Request","status":400,"detail":"limit must be a number from 1 to 100"}
```

Read the results:
- A valid request returned `201`. An invalid one returned `422` with **every** field problem at once, so the client can fix them in one round trip.
- The decoder produced a different status for each kind of mistake: `415` for the content type, `400` for an unknown field, a wrong type and trailing data, and `413` for a body above the limit. `Decoder.Token()` after the value must report `io.EOF`, which is how a second value is detected.
- Errors share one shape and the `application/problem+json` media type. The messages describe the mistake and reveal no internals.
- The list endpoint applied defaults, enforced a maximum of 100, and told the client the `total` and the `next_offset`. The last page has no `next_offset`.

{{< part "ops" "API habits that age well" >}}

- **Pick `400` or `422` for validation and keep it.** Both are used in practice. The important thing is consistency, and a body that says which field is wrong and why.
- **Never echo internal errors.** Log the database error with a request ID, return `500` and a generic message plus the same request ID, so that support can find the log line.
- **Version the API from day one,** in the path (`/v1/`) or in a header, and do not remove or change fields in a version. Adding optional fields is a compatible change, and removing a field or changing a type is not.
- **Prefer cursor pagination for large or changing data.** `offset` becomes slow on big tables and skips or repeats rows when data changes. A cursor (an opaque token for the last seen key) does not.
- **Make `POST` safe to retry** with an `Idempotency-Key` header when the operation has effects such as payments. A client that times out will retry, and you must not charge twice.
- **Use conditional requests** (`ETag` with `If-None-Match`, `If-Match` for updates) to avoid lost updates, and to save bandwidth.
- **Use `Content-Type` and `Accept` correctly,** and set `Cache-Control` explicitly. Responses with personal data should say `no-store`.
- **Document the API,** with an OpenAPI description if there are external clients, and test the contract. The handler tests with `httptest` in this module are the start of that.

{{< part "impact" "What you can do now" >}}

- Decode requests strictly with a size limit, a content type check and a single-value check, with the right status for each failure.
- Return consistent problem responses with field-level validation errors.
- Paginate collections with defaults and maximums, and choose status codes deliberately.

{{< callout type="exercise" title="Exercise: A reusable pagination helper" >}}
Write `type Page struct { Limit, Offset int }` and `ParsePage(query url.Values, defaultLimit, maxLimit int) (Page, error)` that applies the default, rejects non-numbers, limits below 1 or above `maxLimit`, and negative offsets, with an error that names the parameter. Write `(p Page) Slice(total int) (start, end int)` returning safe slice bounds for a collection of `total` items (`start` never beyond `total`), and `(p Page) NextOffset(total int) (int, bool)`. Test defaults, errors, the last page, an offset beyond the end, and an empty collection.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"fmt"
	"net/url"
	"strconv"
	"strings"
	"testing"
)

type Page struct{ Limit, Offset int }

func ParsePage(query url.Values, defaultLimit, maxLimit int) (Page, error) {
	page := Page{Limit: defaultLimit}
	if text := query.Get("limit"); text != "" {
		n, err := strconv.Atoi(text)
		if err != nil || n < 1 || n > maxLimit {
			return Page{}, fmt.Errorf("limit must be a number from 1 to %d", maxLimit)
		}
		page.Limit = n
	}
	if text := query.Get("offset"); text != "" {
		n, err := strconv.Atoi(text)
		if err != nil || n < 0 {
			return Page{}, fmt.Errorf("offset must be a number from 0")
		}
		page.Offset = n
	}
	return page, nil
}

func (p Page) Slice(total int) (start, end int) {
	start = min(p.Offset, total)
	end = min(start+p.Limit, total)
	return start, end
}

func (p Page) NextOffset(total int) (int, bool) {
	_, end := p.Slice(total)
	return end, end < total
}

func TestParsePage(t *testing.T) {
	good, err := ParsePage(url.Values{}, 20, 100)
	if err != nil || good != (Page{20, 0}) {
		t.Fatalf("defaults = %+v, %v", good, err)
	}
	got, err := ParsePage(url.Values{"limit": {"5"}, "offset": {"10"}}, 20, 100)
	if err != nil || got != (Page{5, 10}) {
		t.Fatalf("explicit = %+v, %v", got, err)
	}
	tests := []struct {
		query    string
		wantText string
	}{
		{"limit=0", "limit"}, {"limit=101", "limit"}, {"limit=abc", "limit"}, {"offset=-1", "offset"}, {"offset=x", "offset"},
	}
	for _, tt := range tests {
		values, _ := url.ParseQuery(tt.query)
		if _, err := ParsePage(values, 20, 100); err == nil || !strings.Contains(err.Error(), tt.wantText) {
			t.Errorf("%s: error = %v, want a message about %s", tt.query, err, tt.wantText)
		}
	}
}

func TestPageBounds(t *testing.T) {
	tests := []struct {
		name       string
		page       Page
		total      int
		start, end int
		next       int
		hasNext    bool
	}{
		{"first page", Page{10, 0}, 25, 0, 10, 10, true},
		{"last page", Page{10, 20}, 25, 20, 25, 25, false},
		{"exact end", Page{10, 15}, 25, 15, 25, 25, false},
		{"beyond the end", Page{10, 100}, 25, 25, 25, 25, false},
		{"empty collection", Page{10, 0}, 0, 0, 0, 0, false},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			start, end := tt.page.Slice(tt.total)
			next, hasNext := tt.page.NextOffset(tt.total)
			if start != tt.start || end != tt.end || next != tt.next || hasNext != tt.hasNext {
				t.Errorf("got %d %d %d %v, want %d %d %d %v", start, end, next, hasNext, tt.start, tt.end, tt.next, tt.hasNext)
			}
		})
	}
}
```

</details>

{{< quiz id="api1" q="Which status fits a JSON body that parses fine but contains invalid field values?" options="422 Unprocessable Entity (or 400 with field details)|500 Internal Server Error|404 Not Found" answer="0" explain="The request was understood but its content is invalid. Use 422 (or 400, consistently) with a body that names each invalid field. 500 is reserved for the server's own faults." >}}

**Further reading**

- [RFC 9457: Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457)
- [Microsoft REST API Guidelines](https://github.com/microsoft/api-guidelines/blob/vNext/azure/Guidelines.md)
- [MDN: HTTP request methods](https://developer.mozilla.org/en-US/docs/Web/HTTP/Methods)
