---
title: "Project: A JSON HTTP API"
linkTitle: "Project: A JSON HTTP API"
description: "Build a small notes API with net/http, method-based routing, JSON encoding and validation, a mutex-protected store, graceful shutdown and tests with httptest."
weight: 2
---

{{< part "concept" "What we are building" >}}

A **notes service** with four endpoints:
- `POST /notes` creates a note from JSON, `201 Created` with a `Location` header.
- `GET /notes` lists the notes. `GET /notes/{id}` returns one, or `404`.
- `DELETE /notes/{id}` removes one, `204 No Content`.

Go's standard library is enough for this. Since Go 1.22, `http.ServeMux` understands **methods and path parameters** in patterns: `"GET /notes/{id}"`, read with `r.PathValue("id")`. A request to a known path with the wrong method gets **`405 Method Not Allowed`** with an `Allow` header, automatically.

The structure keeps three concerns apart, so each can be tested alone:
- **`Store`**: the data and the rules, with a mutex for concurrent requests. It knows nothing about HTTP.
- **`NewHandler(store)`**: translates HTTP to store calls and back, and returns an `http.Handler`. It does not start a server.
- **`main`**: the process: a listener, timeouts and **graceful shutdown** on `SIGINT` and `SIGTERM`.

Rules for the API: JSON bodies only, unknown fields rejected, a **1 MiB** limit on the body, errors always as `{"error": "..."}`, and a title of 1 to 100 characters.

A request flows through the router to a handler, the store and back as JSON, and the server shuts down gracefully on SIGTERM.

```mermaid
flowchart LR
  C["Client (curl)"] --> M["ServeMux: method and path"] --> H["Handler: decode, validate"] --> S["Store (mutex)"] --> H --> J["JSON response and status"] --> C
```

{{< part "code" "The service, its tests, and a run with curl" >}}

### Create the module and the note model

A Note type, a validation error and the start of an in-memory store.

```bash {output=auto}
set -e
mkdir notes && cd notes
go mod init example.com/notes > /dev/null 2>&1

cat > store.go <<'GO'
package main

import (
	"errors"
	"slices"
	"strings"
	"sync"
	"time"
	"unicode/utf8"
)

type Note struct {
	ID        int       `json:"id"`
	Title     string    `json:"title"`
	Body      string    `json:"body"`
	CreatedAt time.Time `json:"created_at"`
}

var ErrInvalid = errors.New("invalid note")

// Store keeps notes in memory. It is safe for concurrent use.
type Store struct {
	mu     sync.RWMutex
	notes  map[int]Note
	nextID int
	now    func() time.Time
}

```

### Store operations

Create, get, list and delete notes, all safe for concurrent use.

```bash {cont=true}
func NewStore(now func() time.Time) *Store {
	return &Store{notes: make(map[int]Note), nextID: 1, now: now}
}

func (s *Store) Create(title, body string) (Note, error) {
	title = strings.TrimSpace(title)
	if n := utf8.RuneCountInString(title); n < 1 || n > 100 {
		return Note{}, errors.Join(ErrInvalid, errors.New("title must be 1 to 100 characters"))
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	note := Note{ID: s.nextID, Title: title, Body: body, CreatedAt: s.now().UTC()}
	s.notes[note.ID] = note
	s.nextID++
	return note, nil
}

func (s *Store) Get(id int) (Note, bool) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	note, ok := s.notes[id]
	return note, ok
}

func (s *Store) List() []Note {
	s.mu.RLock()
	defer s.mu.RUnlock()
	notes := make([]Note, 0, len(s.notes))
	for _, note := range s.notes {
		notes = append(notes, note)
	}
	slices.SortFunc(notes, func(a, b Note) int { return a.ID - b.ID })
	return notes
}

func (s *Store) Delete(id int) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	_, ok := s.notes[id]
	delete(s.notes, id)
	return ok
}
GO

```

### JSON helpers and the first routes

Small helpers write JSON and errors, and the router handles the POST route.

```bash {cont=true}
cat > handler.go <<'GO'
package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strconv"
)

const maxBody = 1 << 20 // 1 MiB

func writeJSON(w http.ResponseWriter, status int, value any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(value)
}

func writeError(w http.ResponseWriter, status int, message string) {
	writeJSON(w, status, map[string]string{"error": message})
}

// NewHandler routes requests to the store.
func NewHandler(store *Store) http.Handler {
	mux := http.NewServeMux()

	mux.HandleFunc("POST /notes", func(w http.ResponseWriter, r *http.Request) {
		var input struct {
			Title string `json:"title"`
			Body  string `json:"body"`
		}
		decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, maxBody))
		decoder.DisallowUnknownFields()
		if err := decoder.Decode(&input); err != nil {
			var tooBig *http.MaxBytesError
			if errors.As(err, &tooBig) {
				writeError(w, http.StatusRequestEntityTooLarge, "body is too large")
				return
			}
			writeError(w, http.StatusBadRequest, "body must be a JSON object with title and body")
			return
		}
		note, err := store.Create(input.Title, input.Body)
		if errors.Is(err, ErrInvalid) {
			writeError(w, http.StatusBadRequest, "title must be 1 to 100 characters")
			return
		}
		w.Header().Set("Location", fmt.Sprintf("/notes/%d", note.ID))
		writeJSON(w, http.StatusCreated, note)
	})

```

### Read, list and delete routes

The remaining routes use method patterns and the id path parameter.

```bash {cont=true}
	mux.HandleFunc("GET /notes", func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, http.StatusOK, store.List())
	})

	mux.HandleFunc("GET /notes/{id}", func(w http.ResponseWriter, r *http.Request) {
		id, err := strconv.Atoi(r.PathValue("id"))
		if err != nil {
			writeError(w, http.StatusBadRequest, "id must be a number")
			return
		}
		note, ok := store.Get(id)
		if !ok {
			writeError(w, http.StatusNotFound, "note not found")
			return
		}
		writeJSON(w, http.StatusOK, note)
	})

	mux.HandleFunc("DELETE /notes/{id}", func(w http.ResponseWriter, r *http.Request) {
		id, err := strconv.Atoi(r.PathValue("id"))
		if err != nil {
			writeError(w, http.StatusBadRequest, "id must be a number")
			return
		}
		if !store.Delete(id) {
			writeError(w, http.StatusNotFound, "note not found")
			return
		}
		w.WriteHeader(http.StatusNoContent)
	})

	return mux
}
GO

```

### Start and stop the server cleanly

main listens on a port, sets timeouts, and shuts down on a signal.

```bash {cont=true}
cat > main.go <<'GO'
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"
)

func main() {
	addr := flag.String("addr", "127.0.0.1:8080", "address to listen on")
	flag.Parse()

	listener, err := net.Listen("tcp", *addr)
	if err != nil {
		fmt.Fprintln(os.Stderr, "notes:", err)
		os.Exit(1)
	}
	fmt.Println("listening on", listener.Addr())

	server := &http.Server{
		Handler:           NewHandler(NewStore(time.Now)),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      10 * time.Second,
		IdleTimeout:       60 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	go func() {
		<-ctx.Done()
		shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		if err := server.Shutdown(shutdownCtx); err != nil {
			fmt.Fprintln(os.Stderr, "notes: shutdown:", err)
		}
	}()

	if err := server.Serve(listener); !errors.Is(err, http.ErrServerClosed) {
		fmt.Fprintln(os.Stderr, "notes:", err)
		os.Exit(1)
	}
	fmt.Println("stopped cleanly")
}
GO

```

### Test the handler without a network

Helpers build requests and decode responses, and the tests cover creation and reading.

```bash {cont=true}
cat > handler_test.go <<'GO'
package main

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func newTestHandler() http.Handler {
	fixed := time.Date(2025, 1, 15, 10, 0, 0, 0, time.UTC)
	return NewHandler(NewStore(func() time.Time { return fixed }))
}

func do(handler http.Handler, method, target, body string) *httptest.ResponseRecorder {
	request := httptest.NewRequest(method, target, strings.NewReader(body))
	recorder := httptest.NewRecorder()
	handler.ServeHTTP(recorder, request)
	return recorder
}

func TestCreateAndGet(t *testing.T) {
	handler := newTestHandler()
	created := do(handler, "POST", "/notes", `{"title":"First","body":"hello"}`)
	if created.Code != http.StatusCreated || created.Header().Get("Location") != "/notes/1" {
		t.Fatalf("create: status %d, Location %q, body %s", created.Code, created.Header().Get("Location"), created.Body)
	}
	if !strings.Contains(created.Body.String(), `"created_at":"2025-01-15T10:00:00Z"`) {
		t.Errorf("the injected clock was not used: %s", created.Body)
	}
	got := do(handler, "GET", "/notes/1", "")
	if got.Code != 200 || !strings.Contains(got.Body.String(), `"title":"First"`) {
		t.Errorf("get: status %d, body %s", got.Code, got.Body)
	}
}

```

### Test errors, listing and deletion

Table-driven checks for bad input, missing notes and removal.

```bash {cont=true}
func TestErrors(t *testing.T) {
	handler := newTestHandler()
	tests := []struct {
		name, method, target, body string
		wantStatus                 int
	}{
		{"missing note", "GET", "/notes/99", "", 404},
		{"bad id", "GET", "/notes/abc", "", 400},
		{"delete missing", "DELETE", "/notes/5", "", 404},
		{"bad json", "POST", "/notes", `{"title":`, 400},
		{"unknown field", "POST", "/notes", `{"title":"x","extra":1}`, 400},
		{"empty title", "POST", "/notes", `{"title":"  ","body":"b"}`, 400},
		{"long title", "POST", "/notes", `{"title":"` + strings.Repeat("x", 101) + `"}`, 400},
		{"huge body", "POST", "/notes", `{"title":"x","body":"` + strings.Repeat("y", maxBody) + `"}`, 413},
		{"wrong method", "PUT", "/notes", "", 405},
		{"unknown path", "GET", "/nothing", "", 404},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			if got := do(handler, tt.method, tt.target, tt.body).Code; got != tt.wantStatus {
				t.Errorf("%s %s = %d, want %d", tt.method, tt.target, got, tt.wantStatus)
			}
		})
	}
	if allow := do(handler, "PUT", "/notes", "").Header().Get("Allow"); !strings.Contains(allow, "GET") || !strings.Contains(allow, "POST") {
		t.Errorf("Allow header = %q", allow)
	}
}

func TestListDelete(t *testing.T) {
	handler := newTestHandler()
	for _, title := range []string{"a", "b", "c"} {
		do(handler, "POST", "/notes", `{"title":"`+title+`"}`)
	}
	if code := do(handler, "DELETE", "/notes/2", "").Code; code != http.StatusNoContent {
		t.Fatalf("delete status = %d", code)
	}
	body := do(handler, "GET", "/notes", "").Body.String()
	if !strings.Contains(body, `"title":"a"`) || strings.Contains(body, `"title":"b"`) || !strings.Contains(body, `"title":"c"`) {
		t.Errorf("list after delete: %s", body)
	}
}
GO

```

### Run the server and call it with curl

Start the real server, make requests, and stop it with SIGTERM.

```bash {cont=true}
gofmt -l . | sed 's/^/unformatted: /'
go vet ./...
echo "--- go test -race"
go test -race -count=1 ./... | sed -E 's/[[:space:]]+[0-9.]+s$//'

echo "--- start the real server"
go build -o notes .
./notes -addr 127.0.0.1:0 > server.log &
pid=$!
for _ in $(seq 1 50); do grep -q listening server.log && break; sleep 0.1; done
addr=$(awk '/listening on/ {print $3}' server.log)
call() { curl -s -o /dev/stderr -w '%{http_code}\n' "$@" 2>&1 | sed -E 's/"created_at":"[^"]*"/"created_at":"<time>"/'; }
echo "POST a note:";        call -X POST -d '{"title":"Buy milk","body":"2 litres"}' "http://$addr/notes"
echo "POST invalid:";       call -X POST -d '{"title":""}' "http://$addr/notes"
echo "GET the note:";       call "http://$addr/notes/1"
echo "GET a missing note:"; call "http://$addr/notes/42"
echo "PUT is not allowed:"; call -X PUT "http://$addr/notes"
echo "DELETE the note:";    call -X DELETE "http://$addr/notes/1"
echo "--- stop with SIGTERM"
kill -TERM $pid
wait $pid
cat server.log | tail -n 1 | sed 's/^/server says: /'
```

```text {filename="Output"}
--- go test -race
ok  	example.com/notes
--- start the real server
POST a note:
{"id":1,"title":"Buy milk","body":"2 litres","created_at":"<time>"}
201
POST invalid:
{"error":"title must be 1 to 100 characters"}
400
GET the note:
{"id":1,"title":"Buy milk","body":"2 litres","created_at":"<time>"}
200
GET a missing note:
{"error":"note not found"}
404
PUT is not allowed:
Method Not Allowed
405
DELETE the note:
204
--- stop with SIGTERM
server says: stopped cleanly
```

Read the results:
- The tests drive the **handler** directly with `httptest`, with a fixed clock, and need no port. They cover the success path and ten error cases, including the body limit and the automatic `405`.
- `Store` uses a mutex, and the whole package passed the race detector.
- The server printed the address it got from port `0`, which is how the script learns where to connect. `curl` shows the status line first, then the JSON.
- `SIGTERM` made `server.Shutdown` finish the requests in flight and `Serve` return `http.ErrServerClosed`, so the program printed `stopped cleanly` and exited with status 0.

{{< part "ops" "From this project to a real service" >}}

- **Timeouts are not optional.** `http.Server` has **none** by default, so a slow client can hold a connection forever. Set `ReadHeaderTimeout` at least, and `ReadTimeout`, `WriteTimeout` and `IdleTimeout` for typical APIs. The services tutorial covers them.
- **Limit what you read.** `http.MaxBytesReader` protects memory. Also limit the number of items a list returns (pagination), or one request can return the whole database.
- **Validate at the edge, and say clearly what is wrong,** without revealing internals. The handler returns messages written for clients. Errors from the store are logged, not echoed.
- **The in-memory store is a stand-in.** A real service uses a database through an interface (`type NoteStore interface { ... }`), so the handler tests stay unchanged.
- **Add the usual middleware:** request IDs, logging with `log/slog`, panic recovery and metrics. Middleware is a function from `http.Handler` to `http.Handler`.
- **Do not expose the standard error text of `json` to clients.** It can reveal field names and Go types. A fixed message, as here, is safer.
- **Authentication and CORS are separate concerns.** Put them in middleware, and keep the handlers about notes.
- **Shut down gracefully.** The `Shutdown` call lets in-flight requests finish. Set a deadline that is shorter than your platform's grace period.

{{< part "impact" "What you can do now" >}}

- Build a JSON API with method-based routes, path parameters, validation and consistent errors.
- Separate the store, the handler and the process, and test each with `httptest` and an injected clock.
- Start a server with timeouts and stop it gracefully on a signal.

{{< callout type="exercise" title="Exercise: Add an update endpoint" >}}
Add `PUT /notes/{id}` that replaces the title and body of an existing note, with the same validation as creation. It answers `200` with the updated note, `404` for an unknown id, and `400` for an invalid body. Implement the store method `Update(id int, title, body string) (Note, error)` (returning a sentinel `ErrNotFound` for a missing note) and test it, including that `CreatedAt` and `ID` do not change.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true race=true}
package main

import (
	"errors"
	"strings"
	"sync"
	"testing"
	"time"
	"unicode/utf8"
)

type Note struct {
	ID        int
	Title     string
	Body      string
	CreatedAt time.Time
}

var (
	ErrInvalid  = errors.New("invalid note")
	ErrNotFound = errors.New("note not found")
)

type Store struct {
	mu     sync.RWMutex
	notes  map[int]Note
	nextID int
	now    func() time.Time
}

func NewStore(now func() time.Time) *Store {
	return &Store{notes: map[int]Note{}, nextID: 1, now: now}
}

func validate(title string) (string, error) {
	title = strings.TrimSpace(title)
	if n := utf8.RuneCountInString(title); n < 1 || n > 100 {
		return "", ErrInvalid
	}
	return title, nil
}

func (s *Store) Create(title, body string) (Note, error) {
	title, err := validate(title)
	if err != nil {
		return Note{}, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	note := Note{ID: s.nextID, Title: title, Body: body, CreatedAt: s.now()}
	s.notes[note.ID] = note
	s.nextID++
	return note, nil
}

func (s *Store) Update(id int, title, body string) (Note, error) {
	title, err := validate(title)
	if err != nil {
		return Note{}, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	note, ok := s.notes[id]
	if !ok {
		return Note{}, ErrNotFound
	}
	note.Title, note.Body = title, body // ID and CreatedAt stay as they were
	s.notes[id] = note
	return note, nil
}

func TestUpdate(t *testing.T) {
	clock := time.Date(2025, 1, 15, 10, 0, 0, 0, time.UTC)
	store := NewStore(func() time.Time { return clock })
	created, _ := store.Create("old", "old body")
	clock = clock.Add(time.Hour) // time moves on before the update

	updated, err := store.Update(created.ID, "  new title ", "new body")
	if err != nil {
		t.Fatal(err)
	}
	if updated.Title != "new title" || updated.Body != "new body" {
		t.Errorf("fields not updated: %+v", updated)
	}
	if updated.ID != created.ID || !updated.CreatedAt.Equal(created.CreatedAt) {
		t.Errorf("ID or CreatedAt changed: %+v vs %+v", updated, created)
	}
	if _, err := store.Update(99, "x", ""); !errors.Is(err, ErrNotFound) {
		t.Errorf("missing note error = %v", err)
	}
	if _, err := store.Update(created.ID, " ", ""); !errors.Is(err, ErrInvalid) {
		t.Errorf("invalid title error = %v", err)
	}
	if again, _ := store.Update(created.ID, "new title", "new body"); again.Title != "new title" {
		t.Error("an update with the same values must succeed")
	}
}
```

</details>

{{< quiz id="proj2" q="What status does Go's ServeMux return when a path exists but the request method does not match any pattern?" options="405 Method Not Allowed with an Allow header|404 Not Found|400 Bad Request" answer="0" explain="Since Go 1.22, patterns can include methods. When the path matches a pattern for other methods only, the mux answers 405 and lists the allowed methods." >}}

**Further reading**

- [Go Blog: Routing Enhancements for Go 1.22](https://go.dev/blog/routing-enhancements)
- [Package net/http](https://pkg.go.dev/net/http)
- [Package encoding/json](https://pkg.go.dev/encoding/json)
