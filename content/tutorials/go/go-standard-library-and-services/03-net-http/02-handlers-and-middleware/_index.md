---
title: "Handlers and Middleware"
linkTitle: "Handlers and Middleware"
description: "Wrap handlers with middleware for logging, panic recovery, request IDs, authentication and timeouts, and learn how to chain them and wrap a ResponseWriter."
weight: 2
---

{{< part "concept" "Wrappers around handlers" >}}

**Middleware** adds behavior that is common to many routes: logging, authentication, metrics, panic recovery, request IDs, limits. In Go it needs no framework, because a handler is an interface:

```text
type Middleware func(http.Handler) http.Handler
```

A middleware takes the **next** handler and returns a new handler that does something **before and/or after** calling it, or **stops** the chain by answering itself (a `401` from an authentication check). Chaining is function composition.

Three techniques you will use repeatedly:
- **Chain** several middleware around a handler. The **first** in the list is the **outermost**: it runs first on the way in and last on the way out. Order matters. Recovery and logging go outside, authentication inside them.
- **Wrap the `ResponseWriter`** to observe what the handler does, for example to record the **status code** and the **bytes written** for logs. Implement an **`Unwrap() http.ResponseWriter`** method on the wrapper, so that `http.ResponseController` can still reach `Flush`, `SetWriteDeadline` and `Hijack` of the real writer.
- **Pass request-scoped values** through `r.Context()` with `context.WithValue`: `next.ServeHTTP(w, r.WithContext(ctx))`. A request ID is the classic example.

The standard library already provides some middleware: `http.TimeoutHandler`, `http.StripPrefix`, `http.MaxBytesHandler`.

Middleware wraps a handler, so the first in the chain is the outermost and runs first on the way in and last on the way out.

```mermaid
flowchart LR
  R["Request"] --> A["Recover"] --> B["Request ID"] --> C["Logging"] --> D["Auth"] --> H["Handler"]
  H -.->|"response travels back out"| D
```

{{< part "code" "Logging, recovery, request IDs, auth and a timeout" >}}

### The Middleware type and Chain

A middleware wraps a handler, and Chain applies several so that the first is the outermost.

```go {output=auto}
package main

import (
	"context"
	"crypto/subtle"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"time"
)

type Middleware func(http.Handler) http.Handler

// Chain applies middleware so that the first one is the outermost.
func Chain(h http.Handler, middleware ...Middleware) http.Handler {
	for i := len(middleware) - 1; i >= 0; i-- {
		h = middleware[i](h)
	}
	return h
}

```

### Record the status and log the request

A ResponseWriter wrapper remembers the status code for the log.

```go {cont=true}
// statusRecorder remembers the status code that the handler wrote.
type statusRecorder struct {
	http.ResponseWriter
	status int
}

func (s *statusRecorder) WriteHeader(code int) {
	s.status = code
	s.ResponseWriter.WriteHeader(code)
}

func (s *statusRecorder) Unwrap() http.ResponseWriter { return s.ResponseWriter }

func Logging(log *[]string) Middleware {
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			recorder := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
			next.ServeHTTP(recorder, r)
			*log = append(*log, fmt.Sprintf("%s %s -> %d", r.Method, r.URL.Path, recorder.status))
		})
	}
}

```

### Recover from panics, add IDs, check keys

Three more middleware: panic recovery, a request ID in the context, and a constant-time API key check.

```go {cont=true}
func Recover(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		defer func() {
			if recovered := recover(); recovered != nil {
				http.Error(w, "internal server error", http.StatusInternalServerError)
			}
		}()
		next.ServeHTTP(w, r)
	})
}

type requestIDKey struct{}

var counter atomic.Int64

func RequestID(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		id := fmt.Sprintf("req-%d", counter.Add(1))
		w.Header().Set("X-Request-ID", id)
		next.ServeHTTP(w, r.WithContext(context.WithValue(r.Context(), requestIDKey{}, id)))
	})
}

func APIKey(secret string) Middleware {
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			given := r.Header.Get("X-API-Key")
			if subtle.ConstantTimeCompare([]byte(given), []byte(secret)) != 1 { // no timing leak
				w.Header().Set("WWW-Authenticate", `APIKey realm="demo"`)
				http.Error(w, "unauthorized", http.StatusUnauthorized)
				return
			}
			next.ServeHTTP(w, r)
		})
	}
}

```

### Compose the chain and call it

Build the mux, wrap it, and call it with and without a valid key.

```go {cont=true}
func main() {
	var log []string
	mux := http.NewServeMux()
	mux.HandleFunc("GET /hello", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprintf(w, "hello from %v", r.Context().Value(requestIDKey{}))
	})
	mux.HandleFunc("GET /boom", func(w http.ResponseWriter, r *http.Request) {
		panic("something broke")
	})
	mux.HandleFunc("GET /slow", func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-time.After(time.Second):
			fmt.Fprint(w, "finished")
		case <-r.Context().Done():
		}
	})

	handler := Chain(mux, Logging(&log), Recover, RequestID, APIKey("s3cret"))

	call := func(target, key string) {
		request := httptest.NewRequest("GET", target, nil)
		if key != "" {
			request.Header.Set("X-API-Key", key)
		}
		recorder := httptest.NewRecorder()
		handler.ServeHTTP(recorder, request)
		fmt.Printf("%-7s key=%-7q -> %d %q id=%q\n", target, key, recorder.Code, strings.TrimSpace(recorder.Body.String()), recorder.Header().Get("X-Request-ID"))
	}
	call("/hello", "s3cret")
	call("/hello", "")
	call("/hello", "wrong")
	call("/boom", "s3cret")
	fmt.Println("log:", log)

```

### Timeouts and the order of middleware

This continues inside the function above. TimeoutHandler cuts off slow handlers, and a trace shows the order in which middleware runs.

```go {cont=true}
	slow := http.TimeoutHandler(mux, 50*time.Millisecond, "request took too long")
	recorder := httptest.NewRecorder()
	slow.ServeHTTP(recorder, httptest.NewRequest("GET", "/slow", nil))
	fmt.Println("TimeoutHandler:", recorder.Code, recorder.Body.String())

	var order []string
	trace := func(name string) Middleware {
		return func(next http.Handler) http.Handler {
			return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				order = append(order, name+" in")
				next.ServeHTTP(w, r)
				order = append(order, name+" out")
			})
		}
	}
	Chain(http.HandlerFunc(func(http.ResponseWriter, *http.Request) { order = append(order, "handler") }), trace("A"), trace("B")).
		ServeHTTP(httptest.NewRecorder(), httptest.NewRequest("GET", "/", nil))
	fmt.Println("order:", order)
}
```

```text {filename="Output"}
/hello  key="s3cret" -> 200 "hello from req-1" id="req-1"
/hello  key=""      -> 401 "unauthorized" id="req-2"
/hello  key="wrong" -> 401 "unauthorized" id="req-3"
/boom   key="s3cret" -> 500 "internal server error" id="req-4"
log: [GET /hello -> 200 GET /hello -> 401 GET /hello -> 401 GET /boom -> 500]
TimeoutHandler: 503 request took too long
order: [A in B in handler B out A out]
```

Read the results:
- The request with the right key reached the handler, which read the **request ID** from the context. A missing or wrong key was stopped by the `APIKey` middleware with `401`, and the handler never ran.
- The panic in `/boom` was caught by `Recover` and became a `500`. The log middleware, being **outside** it, still recorded the status `500`. The rejected requests still got a request ID header, because `RequestID` sits **outside** `APIKey`, and the log has all four calls.
- `http.TimeoutHandler` answered `503` after 50 ms, with the message that we gave it, while the slow handler was told to stop through its request context.
- With `Chain(h, A, B)`, the order is `A in, B in, handler, B out, A out`.

{{< part "ops" "Middleware in production" >}}

- **Order is a design decision.** A common order from the outside in: recovery, request ID, logging, metrics, rate limiting, authentication, then the handler. Recovery must be outermost so that nothing escapes it. Logging outside authentication records the rejected requests.
- **Never let a panic escape.** `net/http` recovers a panic per request, logs a stack trace and closes the connection, but the client sees a broken connection and not a clean `500`. Recover in a middleware, log the stack (`debug.Stack()`), and answer `500`.
- **Wrap the `ResponseWriter` carefully.** A naive wrapper hides `Flusher`, `Hijacker` and `Pusher`. Implement `Unwrap()` and use `http.ResponseController`, so streaming and WebSocket upgrades keep working.
- **Compare secrets in constant time** with `subtle.ConstantTimeCompare`, as the example does. A normal `==` can leak how many leading bytes were right.
- **Put limits at the edge:** `http.MaxBytesHandler` for body size, `http.TimeoutHandler` for handler time, and rate limiting per client.
- **Propagate the context.** Middleware must use `r.WithContext(...)`, not a new `context.Background()`, or cancellation and deadlines stop at that layer.
- **Do not store request data in globals or struct fields of the middleware.** One middleware value serves many concurrent requests.
- **Keep middleware small and single-purpose,** and test each one with `httptest`, as the exercise shows. A `TimeoutHandler` buffers the whole response, so do not use it for streaming.

{{< part "impact" "What you can do now" >}}

- Write middleware as `func(http.Handler) http.Handler`, chain it in the right order, and pass values through the request context.
- Wrap a `ResponseWriter` to observe the status, and keep the optional interfaces reachable.
- Use `Recover`, authentication with constant-time comparison, and `TimeoutHandler`, and explain their order.

{{< callout type="exercise" title="Exercise: A rate limiter middleware" >}}
Write `RateLimit(limit int, window time.Duration, now func() time.Time) Middleware` that allows at most `limit` requests per client IP in a fixed window, and answers `429` with a `Retry-After` header (in whole seconds, at least 1) for the rest. The client key is the host part of `r.RemoteAddr`. A new window starts after `window` has passed. Test with a fake clock: the first requests pass, the next is limited with a correct `Retry-After`, another IP is unaffected, and the window resets.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true race=true}
package main

import (
	"net"
	"net/http"
	"net/http/httptest"
	"strconv"
	"sync"
	"testing"
	"time"
)

type Middleware func(http.Handler) http.Handler

type bucket struct {
	start time.Time
	count int
}

func RateLimit(limit int, window time.Duration, now func() time.Time) Middleware {
	var mu sync.Mutex
	buckets := map[string]*bucket{}
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			host, _, err := net.SplitHostPort(r.RemoteAddr)
			if err != nil {
				host = r.RemoteAddr
			}
			current := now()
			mu.Lock()
			b := buckets[host]
			if b == nil || current.Sub(b.start) >= window {
				b = &bucket{start: current}
				buckets[host] = b
			}
			b.count++
			allowed := b.count <= limit
			retry := b.start.Add(window).Sub(current)
			mu.Unlock()
			if !allowed {
				seconds := int((retry + time.Second - 1) / time.Second) // round up
				w.Header().Set("Retry-After", strconv.Itoa(max(seconds, 1)))
				http.Error(w, "too many requests", http.StatusTooManyRequests)
				return
			}
			next.ServeHTTP(w, r)
		})
	}
}

func TestRateLimit(t *testing.T) {
	clock := time.Date(2025, 1, 1, 12, 0, 0, 0, time.UTC)
	handler := RateLimit(2, time.Minute, func() time.Time { return clock })(
		http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.Write([]byte("ok")) }))

	call := func(remote string) *httptest.ResponseRecorder {
		request := httptest.NewRequest("GET", "/", nil)
		request.RemoteAddr = remote
		recorder := httptest.NewRecorder()
		handler.ServeHTTP(recorder, request)
		return recorder
	}

	if call("1.1.1.1:1000").Code != 200 || call("1.1.1.1:1001").Code != 200 {
		t.Fatal("the first two requests must pass, even from different ports")
	}
	clock = clock.Add(20 * time.Second)
	limited := call("1.1.1.1:1002")
	if limited.Code != http.StatusTooManyRequests || limited.Header().Get("Retry-After") != "40" {
		t.Errorf("limited: %d, Retry-After %q", limited.Code, limited.Header().Get("Retry-After"))
	}
	if call("2.2.2.2:1").Code != 200 {
		t.Error("another client must not be limited")
	}
	clock = clock.Add(41 * time.Second)
	if call("1.1.1.1:1003").Code != 200 {
		t.Error("a new window must reset the count")
	}
}
```

</details>

{{< quiz id="mw1" q="With Chain(h, A, B), which middleware sees the request first?" options="A, because the first in the list is the outermost|B, because it is closest to the handler|The handler, then A and B" answer="0" explain="The first middleware wraps all the others, so it runs first on the way in and last on the way out." >}}

**Further reading**

- [Package net/http: Handler](https://pkg.go.dev/net/http#Handler)
- [Package net/http: ResponseController](https://pkg.go.dev/net/http#ResponseController)
- [Go Blog: Context](https://go.dev/blog/context)
