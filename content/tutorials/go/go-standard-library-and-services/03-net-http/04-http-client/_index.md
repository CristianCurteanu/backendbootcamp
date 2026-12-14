---
title: "The HTTP Client"
linkTitle: "The HTTP Client"
description: "Call other services safely with net/http: a shared Client, timeouts, request contexts, status checks, retries with backoff, and closing response bodies."
weight: 4
---

{{< part "concept" "Clients are shared, timeouts are mandatory" >}}

`http.Get` uses `http.DefaultClient`, which has **no timeout**. A server that accepts the connection and then says nothing makes your goroutine wait forever. For anything beyond a script, build your own client and reuse it.

Rules that prevent most client bugs:
- **One `http.Client` per program (or per upstream), shared by all goroutines.** It is safe for concurrent use, and its `Transport` pools connections. A new client per request throws the pool away.
- **Set `Client.Timeout`** for the whole exchange (connect, redirects, reading the body), and use **`http.NewRequestWithContext`** so a caller can cancel or set a deadline per request.
- **A transport error is not the only failure.** `client.Do` returns an error for network problems, but a `404` or `500` is a **successful call with a bad status**. Check `response.StatusCode`.
- **Always close the body** (`defer response.Body.Close()`), and read it to the end if you want the connection reused. An unclosed body leaks a connection.
- **Limit what you read.** Wrap the body in `io.LimitReader` when the upstream is not fully trusted.
- **Retry only what is safe to retry:** idempotent methods (`GET`, `PUT`, `DELETE`), on connection errors and on `502/503/504` or `429`, with **exponential backoff and jitter**, a maximum number of attempts, and the caller's context.

A client call can fail in the network or return a bad status, and only safe failures are retried with growing delays.

```mermaid
flowchart TD
  C["client.Do(request with context)"] --> E{"Transport error?"}
  E -->|"yes, not cancelled"| W["Wait: backoff 1s, 2s, 4s"] --> C
  E -->|no| S{"Status?"}
  S -->|"502, 503, 504, 429"| W
  S -->|"4xx"| X["Return typed error, do not retry"]
  S -->|200| OK["Read body and close it"]
```

{{< part "code" "A client with a timeout, a status check and retries" >}}

### A shared client and a typed error

One client with a timeout, a typed error for bad statuses, and a get function that closes the body.

```go {output=auto}
package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"time"
)

var client = &http.Client{Timeout: 2 * time.Second}

type StatusError struct{ Code int }

func (e *StatusError) Error() string { return fmt.Sprintf("unexpected status %d", e.Code) }

func get(ctx context.Context, url string) (string, error) {
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return "", err
	}
	response, err := client.Do(request)
	if err != nil {
		return "", err
	}
	defer response.Body.Close()
	body, err := io.ReadAll(io.LimitReader(response.Body, 1<<20))
	if err != nil {
		return "", err
	}
	if response.StatusCode != http.StatusOK {
		return "", &StatusError{Code: response.StatusCode}
	}
	return string(body), nil
}

```

### Decide what to retry, and retry with backoff

Only temporary failures are retried, with growing waits and the caller's context.

```go {cont=true}
func retryable(err error) bool {
	var statusErr *StatusError
	if errors.As(err, &statusErr) {
		return statusErr.Code == 429 || statusErr.Code >= 502 && statusErr.Code <= 504
	}
	return err != nil && !errors.Is(err, context.Canceled) && !errors.Is(err, context.DeadlineExceeded)
}

// getWithRetry retries a GET with exponential backoff. The backoff base is a
// parameter so that the demo runs fast; real code would add random jitter.
func getWithRetry(ctx context.Context, url string, attempts int, base time.Duration) (string, int, error) {
	var lastErr error
	for attempt := 1; attempt <= attempts; attempt++ {
		body, err := get(ctx, url)
		if err == nil {
			return body, attempt, nil
		}
		lastErr = err
		if !retryable(err) || attempt == attempts {
			return "", attempt, err
		}
		select {
		case <-time.After(base << (attempt - 1)):
		case <-ctx.Done():
			return "", attempt, ctx.Err()
		}
	}
	return "", attempts, lastErr
}

```

### A test server and the calls

A local server plays several failing and slow endpoints, and each call shows what the client does.

```go {cont=true}
func main() {
	var calls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/ok":
			fmt.Fprint(w, "hello")
		case "/flaky":
			if calls.Add(1) < 3 {
				http.Error(w, "try later", http.StatusServiceUnavailable)
				return
			}
			fmt.Fprint(w, "finally")
		case "/missing":
			http.NotFound(w, r)
		case "/hang":
			<-r.Context().Done()
		}
	}))
	defer server.Close()

	ctx := context.Background()

	body, err := get(ctx, server.URL+"/ok")
	fmt.Printf("ok: %q %v\n", body, err)

	_, err = get(ctx, server.URL+"/missing")
	var statusErr *StatusError
	fmt.Println("missing:", err, "| is StatusError:", errors.As(err, &statusErr))

	body, attempts, err := getWithRetry(ctx, server.URL+"/flaky", 5, time.Millisecond)
	fmt.Printf("flaky: %q after %d attempts, err=%v\n", body, attempts, err)

	_, attempts, err = getWithRetry(ctx, server.URL+"/missing", 5, time.Millisecond)
	fmt.Printf("missing with retries: %d attempt, err=%v\n", attempts, err)

	short, cancel := context.WithTimeout(ctx, 50*time.Millisecond)
	defer cancel()
	_, err = get(short, server.URL+"/hang")
	fmt.Println("hang: deadline exceeded:", errors.Is(err, context.DeadlineExceeded))

	_, err = get(ctx, "http://127.0.0.1:1/") // nothing listens on port 1
	fmt.Println("refused: error reported:", err != nil, "| retryable:", retryable(err))

	fmt.Println("default client timeout:", http.DefaultClient.Timeout, "| ours:", client.Timeout)
}
```

```text {filename="Output"}
ok: "hello" <nil>
missing: unexpected status 404 | is StatusError: true
flaky: "finally" after 3 attempts, err=<nil>
missing with retries: 1 attempt, err=unexpected status 404
hang: deadline exceeded: true
refused: error reported: true | retryable: true
default client timeout: 0s | ours: 2s
```

Read the results:
- A `404` came back as a normal response, and our `get` turned it into a typed `*StatusError`, so callers can inspect the code with `errors.As`.
- The flaky endpoint answered `503` twice. `getWithRetry` waited 1 ms, then 2 ms, and succeeded on the third attempt. A `404` is **not** retried: the second call shows a single attempt.
- The hanging endpoint was cut off by the **context deadline** after 50 ms. `errors.Is(err, context.DeadlineExceeded)` is true even though the error comes wrapped from `client.Do`.
- The connection error is retryable (the next try may succeed), and a context error is not (the caller gave up).
- `http.DefaultClient` has a timeout of `0s`, which means waiting forever.

{{< part "ops" "Client habits for production" >}}

- **Tune the transport for busy services.** The default `Transport` allows only **2 idle connections per host** (`MaxIdleConnsPerHost`). A service that calls one upstream from many goroutines should raise it, and set `IdleConnTimeout`, dial and TLS timeouts.
- **Add jitter to backoff** (a random fraction of the delay), so that many clients that failed together do not retry together and flatten the upstream again.
- **Retry budget.** Cap total retry time with the caller's context, and consider a circuit breaker for an upstream that is clearly down. Retrying everything three times triples the load on a struggling service.
- **Do not retry non-idempotent requests blindly.** A `POST` that timed out may have succeeded. Use an `Idempotency-Key` header if the upstream supports it.
- **Respect `Retry-After`** on `429` and `503` responses when present.
- **Do not log full URLs with secrets or tokens** in query strings, and do not follow redirects to other hosts with credentials. `Client.CheckRedirect` lets you control this.
- **Use `httptest.NewServer` in tests** to fake the upstream, as this lesson does. It also lets you test the timeout and retry paths that are otherwise hard to reach.
- **Read the body before reuse.** If you only need the status, still drain a small body (`io.Copy(io.Discard, ...)`) or the connection is closed instead of reused.

{{< part "impact" "What you can do now" >}}

- Build a shared client with a timeout, and pass per-request contexts.
- Separate transport errors from bad statuses, and return a typed error for the latter.
- Retry safe requests with backoff, and know when not to retry.

{{< callout type="exercise" title="Exercise: Retry with Retry-After" >}}
Write `Fetch(ctx, client, url, maxAttempts)` that returns the body of a `200` response. On `429` or `503` it waits for the number of seconds in the `Retry-After` header (use `0` when the header is missing or invalid) via an injectable `sleep func(time.Duration)`, then tries again, up to `maxAttempts`. Any other status is an error immediately. Test with `httptest`: a server that answers `429` with `Retry-After: 2` once and then `200`; a server that always answers `503`, which must stop after `maxAttempts` with an error; a `404`, which must not be retried. Assert the recorded sleep durations.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"context"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strconv"
	"sync/atomic"
	"testing"
	"time"
)

func Fetch(ctx context.Context, client *http.Client, url string, maxAttempts int, sleep func(time.Duration)) (string, error) {
	var lastStatus int
	for attempt := 1; attempt <= maxAttempts; attempt++ {
		request, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
		if err != nil {
			return "", err
		}
		response, err := client.Do(request)
		if err != nil {
			return "", err
		}
		body, readErr := io.ReadAll(response.Body)
		response.Body.Close()
		if readErr != nil {
			return "", readErr
		}
		switch response.StatusCode {
		case http.StatusOK:
			return string(body), nil
		case http.StatusTooManyRequests, http.StatusServiceUnavailable:
			lastStatus = response.StatusCode
			seconds, err := strconv.Atoi(response.Header.Get("Retry-After"))
			if err != nil || seconds < 0 {
				seconds = 0
			}
			if attempt < maxAttempts {
				sleep(time.Duration(seconds) * time.Second)
			}
		default:
			return "", fmt.Errorf("unexpected status %d", response.StatusCode)
		}
	}
	return "", fmt.Errorf("gave up after %d attempts, last status %d", maxAttempts, lastStatus)
}

func TestFetch(t *testing.T) {
	t.Run("retry-after is honored", func(t *testing.T) {
		var calls atomic.Int32
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if calls.Add(1) == 1 {
				w.Header().Set("Retry-After", "2")
				w.WriteHeader(http.StatusTooManyRequests)
				return
			}
			fmt.Fprint(w, "done")
		}))
		defer server.Close()
		var slept []time.Duration
		body, err := Fetch(context.Background(), server.Client(), server.URL, 3, func(d time.Duration) { slept = append(slept, d) })
		if err != nil || body != "done" {
			t.Fatalf("body %q, err %v", body, err)
		}
		if len(slept) != 1 || slept[0] != 2*time.Second {
			t.Errorf("slept = %v, want [2s]", slept)
		}
	})

	t.Run("gives up", func(t *testing.T) {
		var calls atomic.Int32
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			calls.Add(1)
			w.WriteHeader(http.StatusServiceUnavailable)
		}))
		defer server.Close()
		var slept []time.Duration
		_, err := Fetch(context.Background(), server.Client(), server.URL, 3, func(d time.Duration) { slept = append(slept, d) })
		if err == nil || calls.Load() != 3 {
			t.Fatalf("err %v after %d calls, want an error after 3", err, calls.Load())
		}
		if len(slept) != 2 || slept[0] != 0 {
			t.Errorf("slept = %v, want two zero sleeps (no header)", slept)
		}
	})

	t.Run("404 is not retried", func(t *testing.T) {
		var calls atomic.Int32
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			calls.Add(1)
			http.NotFound(w, r)
		}))
		defer server.Close()
		if _, err := Fetch(context.Background(), server.Client(), server.URL, 3, func(time.Duration) {}); err == nil || calls.Load() != 1 {
			t.Fatalf("err %v after %d calls, want an error after 1", err, calls.Load())
		}
	})
}
```

</details>

{{< quiz id="client1" q="Why should you avoid http.Get and http.DefaultClient in production code?" options="The default client has no timeout, so a silent server can block a goroutine forever|It cannot send HTTPS requests|It does not close response bodies for you" answer="0" explain="The default client waits without limit. Build a shared Client with a Timeout, and use request contexts for per-call deadlines. You must still close the body yourself." >}}

**Further reading**

- [Package net/http: Client](https://pkg.go.dev/net/http#Client)
- [Go Blog: Context](https://go.dev/blog/context)
- [Cloudflare: The complete guide to Go net/http timeouts](https://blog.cloudflare.com/the-complete-guide-to-golang-net-http-timeouts/)
