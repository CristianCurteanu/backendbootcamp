---
title: "Test Doubles and httptest"
linkTitle: "Test Doubles and httptest"
description: "Isolate code with interfaces and fakes, inject time and errors, and test HTTP handlers with httptest.NewRecorder and httptest.NewServer."
weight: 3
---

{{< part "concept" "Test the logic, fake the world" >}}

Code that calls the network, a database, the clock or the file system is hard to test, because the outside world is slow, changes and fails in ways you cannot trigger on demand. The solution in Go is not a mocking framework. It is **design**:
- Make the dependency an **interface** that your code **accepts** (the previous module). In production you pass the real implementation. In tests you pass a **fake**: a small struct that returns canned data, records the calls it received, or fails on request.
- **Inject** values that change: the clock (`now func() time.Time`), random numbers, IDs. Then tests control them.
- Test **HTTP handlers** without a network. `net/http/httptest` provides **`NewRecorder`**, a fake `ResponseWriter` that records the status, headers and body, and **`NewRequest`**, to build a request. For code that makes real HTTP calls, **`httptest.NewServer`** starts a real server on a free local port, and gives you its URL.

Fakes are better than generated mocks for most code: they are plain Go, they are reusable, and they check **outcomes** (what came out) instead of the exact sequence of calls (how the code did it).

Code depends on a small interface, so tests pass a fake, and httptest stands in for a real network server.

```mermaid
flowchart LR
  S["Service"] --> I["interface Store"]
  I --> R["Real database (production)"]
  I --> F["Fake in memory (tests)"]
  H["httptest.NewServer"] -.-> C["HTTP client code under test"]
```

{{< part "code" "A fake dependency, a handler test and a test server" >}}

### The code and its dependency interface

The converter depends on a small interface, so a test can replace the real rate source.

```go {gotest=true output=auto}
package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strconv"
	"testing"
)

type RateSource interface {
	Rate(ctx context.Context, currency string) (float64, error)
}

var ErrUnknownCurrency = errors.New("unknown currency")

type Converter struct{ Source RateSource }

func (c Converter) Convert(ctx context.Context, amount float64, currency string) (float64, error) {
	rate, err := c.Source.Rate(ctx, currency)
	if err != nil {
		return 0, fmt.Errorf("convert to %s: %w", currency, err)
	}
	return amount * rate, nil
}

func ConvertHandler(c Converter) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		amount, err := strconv.ParseFloat(r.URL.Query().Get("amount"), 64)
		if err != nil {
			http.Error(w, "amount must be a number", http.StatusBadRequest)
			return
		}
		converted, err := c.Convert(r.Context(), amount, r.URL.Query().Get("currency"))
		switch {
		case errors.Is(err, ErrUnknownCurrency):
			http.Error(w, "unknown currency", http.StatusNotFound)
		case err != nil:
			http.Error(w, "upstream failure", http.StatusBadGateway)
		default:
			w.Header().Set("Content-Type", "application/json")
			json.NewEncoder(w).Encode(map[string]float64{"converted": converted})
		}
	})
}

```

### A fake and a table test for the converter

The fake returns canned answers, counts calls, and can be switched to fail.

```go {cont=true}
// fakeRates is a test double: canned answers, a call counter and an error switch.
type fakeRates struct {
	rates map[string]float64
	fail  error
	calls int
}

func (f *fakeRates) Rate(_ context.Context, currency string) (float64, error) {
	f.calls++
	if f.fail != nil {
		return 0, f.fail
	}
	rate, ok := f.rates[currency]
	if !ok {
		return 0, ErrUnknownCurrency
	}
	return rate, nil
}

func TestConverter(t *testing.T) {
	fake := &fakeRates{rates: map[string]float64{"EUR": 0.5}}
	got, err := Converter{fake}.Convert(context.Background(), 10, "EUR")
	if err != nil || got != 5 || fake.calls != 1 {
		t.Fatalf("Convert = %v, %v after %d calls; want 5, nil, 1", got, err, fake.calls)
	}
	_, err = Converter{fake}.Convert(context.Background(), 10, "XXX")
	if !errors.Is(err, ErrUnknownCurrency) {
		t.Errorf("error = %v, want ErrUnknownCurrency", err)
	}
}

```

### Test the HTTP handler with httptest

httptest.NewRecorder runs the handler without a network, and the table checks status codes and bodies.

```go {cont=true}
func TestConvertHandler(t *testing.T) {
	tests := []struct {
		name       string
		url        string
		fail       error
		wantStatus int
		wantBody   string
	}{
		{"ok", "/?amount=10&currency=EUR", nil, 200, `{"converted":5}`},
		{"bad amount", "/?amount=abc&currency=EUR", nil, 400, "amount must be a number"},
		{"unknown currency", "/?amount=1&currency=ZZZ", nil, 404, "unknown currency"},
		{"upstream failure", "/?amount=1&currency=EUR", errors.New("timeout"), 502, "upstream failure"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			fake := &fakeRates{rates: map[string]float64{"EUR": 0.5}, fail: tt.fail}
			handler := ConvertHandler(Converter{fake})
			recorder := httptest.NewRecorder()
			handler.ServeHTTP(recorder, httptest.NewRequest(http.MethodGet, tt.url, nil))

			if recorder.Code != tt.wantStatus {
				t.Errorf("status = %d, want %d", recorder.Code, tt.wantStatus)
			}
			body := recorder.Body.String()
			if len(body) > 0 && body[len(body)-1] == '\n' {
				body = body[:len(body)-1]
			}
			if body != tt.wantBody {
				t.Errorf("body = %q, want %q", body, tt.wantBody)
			}
		})
	}
}

```

### Test against a real local server

httptest.NewServer starts a real HTTP server on a free port for an end-to-end check.

```go {cont=true}
func TestWithRealServer(t *testing.T) {
	fake := &fakeRates{rates: map[string]float64{"EUR": 0.5}}
	server := httptest.NewServer(ConvertHandler(Converter{fake}))
	defer server.Close() // the server listens on a free local port

	response, err := http.Get(server.URL + "/?amount=8&currency=EUR")
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()
	data, _ := io.ReadAll(response.Body)
	var parsed map[string]float64
	if err := json.Unmarshal(data, &parsed); err != nil {
		t.Fatalf("response is not JSON: %v", err)
	}
	if response.StatusCode != 200 || parsed["converted"] != 4 {
		t.Errorf("status %d, body %s", response.StatusCode, data)
	}
	if got := response.Header.Get("Content-Type"); got != "application/json" {
		t.Errorf("Content-Type = %q", got)
	}
}
```

```text {filename="Output"}
--- PASS: TestConverter
--- PASS: TestConvertHandler
    --- PASS: TestConvertHandler/ok
    --- PASS: TestConvertHandler/bad_amount
    --- PASS: TestConvertHandler/unknown_currency
    --- PASS: TestConvertHandler/upstream_failure
--- PASS: TestWithRealServer
ok  	lesson
```

Read the results:
- `Converter` depends on the **interface** `RateSource`, so the test passes `fakeRates` and needs no network. The fake counts calls and can be told to fail.
- The handler test is a **table** of requests. Each runs the handler directly (`ServeHTTP`) with a recorded response, and checks the **status and body**, which is the contract of the handler. It runs in microseconds.
- The error cases (a bad amount, an unknown currency, an upstream failure) are easy to trigger with a fake, and nearly impossible to trigger with the real service.
- `httptest.NewServer` ran the handler on a real local port, so the test also exercised the HTTP client and the headers.

{{< part "ops" "Reliable tests for services" >}}

- **Prefer hand-written fakes to mock frameworks.** A fake that behaves like the real thing (an in-memory store) is reusable across tests and checks results. Mocks that check call sequences break on every refactor.
- **Fake at the boundary you own.** Define the interface for what **your** code needs (`RateSource`), not for the whole third-party client. Then the fake stays small.
- **Test the handler's contract:** status code, headers, body and the side effects. Test business logic separately, without HTTP.
- **Inject time.** A function that calls `time.Now()` directly cannot be tested near midnight, expiry or retries. Accept a `func() time.Time` or a small `Clock` interface. (A tool for this in the standard library is `testing/synctest`, available in recent Go versions.)
- **Do not call real services in unit tests.** Keep integration tests that need a database or network separate, with a build tag or `testing.Short()`, and run them in a dedicated CI stage.
- **Close what you open.** `defer server.Close()` and `defer response.Body.Close()`. Leaked servers and connections make later tests flaky.
- **Use `t.Cleanup` for teardown that must run even when a helper fails,** and `t.Helper()` in helpers that build fixtures.
- **Check error paths as carefully as the happy path.** Most production incidents come from the cases that no one tested: timeouts, partial failures and bad input.

{{< part "impact" "What you can do now" >}}

- Design code with interface dependencies, and test it with hand-written fakes.
- Test HTTP handlers with `httptest.NewRecorder`, and HTTP clients with `httptest.NewServer`.
- Inject time and failures, so every path of a function can be tested.

{{< callout type="exercise" title="Exercise: Test a health endpoint" >}}
Write `HealthHandler(check func() error) http.Handler`. For `GET` it calls `check` and answers `200` with the body `ok` when it returns `nil`, and `503` with the error text when it fails. For any other method it answers `405` and sets the `Allow: GET` header. Write a table-driven test with `httptest.NewRecorder` for the three outcomes.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
)

func HealthHandler(check func() error) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet {
			w.Header().Set("Allow", http.MethodGet)
			http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
			return
		}
		if err := check(); err != nil {
			http.Error(w, err.Error(), http.StatusServiceUnavailable)
			return
		}
		w.Write([]byte("ok"))
	})
}

func TestHealthHandler(t *testing.T) {
	tests := []struct {
		name       string
		method     string
		check      func() error
		wantStatus int
		wantBody   string
		wantAllow  string
	}{
		{"healthy", http.MethodGet, func() error { return nil }, 200, "ok", ""},
		{"unhealthy", http.MethodGet, func() error { return errors.New("database down") }, 503, "database down\n", ""},
		{"wrong method", http.MethodPost, func() error { return nil }, 405, "method not allowed\n", "GET"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			recorder := httptest.NewRecorder()
			HealthHandler(tt.check).ServeHTTP(recorder, httptest.NewRequest(tt.method, "/health", nil))
			if recorder.Code != tt.wantStatus {
				t.Errorf("status = %d, want %d", recorder.Code, tt.wantStatus)
			}
			if recorder.Body.String() != tt.wantBody {
				t.Errorf("body = %q, want %q", recorder.Body.String(), tt.wantBody)
			}
			if got := recorder.Header().Get("Allow"); got != tt.wantAllow {
				t.Errorf("Allow = %q, want %q", got, tt.wantAllow)
			}
		})
	}
}
```

</details>

{{< quiz id="dbl1" q="What does httptest.NewRecorder provide?" options="A fake ResponseWriter that records the status, headers and body|A real HTTP server on a free port|A mock of the database" answer="0" explain="NewRecorder returns a ResponseWriter that stores what the handler wrote, so a test can inspect it without any network. NewServer is the one that starts a real local server." >}}

**Further reading**

- [Package net/http/httptest](https://pkg.go.dev/net/http/httptest)
- [Go Blog: Testable Examples](https://go.dev/blog/examples)
- [Mitchell Hashimoto: Advanced Testing with Go](https://www.youtube.com/watch?v=8hQG7QlcLBk)
