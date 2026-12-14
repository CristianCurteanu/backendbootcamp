---
title: "Server Timeouts and Graceful Shutdown"
linkTitle: "Server Timeouts and Graceful Shutdown"
description: "Configure http.Server timeouts against slow clients, limit request sizes, and shut down gracefully on SIGTERM so in-flight requests can finish first."
weight: 5
---

{{< part "concept" "A server that survives bad clients and deploys" >}}

`http.ListenAndServe` creates a server with **no timeouts**. A client that connects and sends one byte per minute (a **slowloris** attack, or just a broken mobile network) holds a goroutine and a file descriptor indefinitely. A production server is built explicitly:

```text
&http.Server{
    Addr:              ":8080",
    Handler:           mux,
    ReadHeaderTimeout: 5 * time.Second,   // time to read the request headers
    ReadTimeout:       15 * time.Second,  // headers + body
    WriteTimeout:      30 * time.Second,  // from the end of the headers to the end of the response
    IdleTimeout:       60 * time.Second,  // keep-alive connections waiting for the next request
    MaxHeaderBytes:    1 << 20,
}
```

**Graceful shutdown** is the other half. When a deploy or an orchestrator (Kubernetes, systemd, Docker) wants to stop your process, it sends **`SIGTERM`**, and kills it with `SIGKILL` after a grace period. A graceful server:
1. receives the signal (`signal.NotifyContext(ctx, os.Interrupt, syscall.SIGTERM)`),
2. calls **`server.Shutdown(ctx)`**, which closes the listeners and waits for **active requests to finish**, bounded by the context's deadline,
3. then lets `main` return so that deferred cleanup (closing the database, flushing logs) runs.

`ListenAndServe` returns **`http.ErrServerClosed`** as soon as `Shutdown` begins. That is the normal path, not an error to report. Keep `Shutdown`'s timeout **below** the orchestrator's grace period.

On SIGTERM the server stops accepting, lets running requests finish within a deadline, then exits.

```mermaid
sequenceDiagram
  participant O as Orchestrator
  participant P as Go process
  participant R as In-flight requests
  O->>P: SIGTERM
  P->>P: Shutdown(ctx): close listeners
  P->>R: wait for them to finish
  R-->>P: done
  P-->>O: exit code 0
  Note over O,P: SIGKILL follows if the grace period ends first
```

{{< part "code" "Timeouts and a graceful shutdown that waits for a request" >}}

### Configure the server

A server with a header timeout runs on a free port.

```go {output=auto}
package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"time"
)

func main() {
	started := make(chan struct{})
	mux := http.NewServeMux()
	mux.HandleFunc("GET /slow", func(w http.ResponseWriter, r *http.Request) {
		close(started)
		time.Sleep(200 * time.Millisecond) // the work that must not be cut off
		fmt.Fprint(w, "finished the slow request")
	})

	server := &http.Server{
		Handler:           mux,
		ReadHeaderTimeout: 200 * time.Millisecond,
		IdleTimeout:       time.Minute,
	}
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		panic(err)
	}
	serveDone := make(chan error, 1)
	go func() { serveDone <- server.Serve(listener) }()
	base := "http://" + listener.Addr().String()

```

### A slow client is disconnected

This continues inside the function above. A client sends half a request and stops, and the server hangs up on it.

```go {cont=true}
	// 1. A slow client: it sends part of the headers and then stops.
	conn, err := net.Dial("tcp", listener.Addr().String())
	if err != nil {
		panic(err)
	}
	conn.Write([]byte("GET /slow HTTP/1.1\r\nHost: x\r\n")) // no final blank line
	conn.SetReadDeadline(time.Now().Add(2 * time.Second))
	begin := time.Now()
	_, readErr := io.ReadAll(conn) // returns when the server closes the connection
	conn.Close()
	closedByServer := readErr == nil && time.Since(begin) < time.Second
	fmt.Println("slow header client was disconnected by the server:", closedByServer)

```

### Shut down while a request is running

This continues inside the function above. Shutdown waits for the active request to finish before it returns.

```go {cont=true}
	// 2. Start a slow request, then shut down while it is running.
	type result struct {
		body string
		err  error
	}
	results := make(chan result, 1)
	go func() {
		response, err := http.Get(base + "/slow")
		if err != nil {
			results <- result{err: err}
			return
		}
		defer response.Body.Close()
		body, err := io.ReadAll(response.Body)
		results <- result{string(body), err}
	}()
	<-started

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	begin = time.Now()
	fmt.Println("calling Shutdown while the request is running")
	err = server.Shutdown(shutdownCtx)
	waited := time.Since(begin) >= 150*time.Millisecond

	res := <-results
	fmt.Printf("client got: %q, error: %v\n", res.body, res.err)
	fmt.Println("Shutdown error:", err, "| waited for the request:", waited)
	fmt.Println("Serve returned:", errors.Is(<-serveDone, http.ErrServerClosed))

	// 3. After shutdown, new connections are refused.
	_, err = http.Get(base + "/slow")
	fmt.Println("new request after shutdown fails:", err != nil)
}
```

```text {filename="Output"}
slow header client was disconnected by the server: true
calling Shutdown while the request is running
client got: "finished the slow request", error: <nil>
Shutdown error: <nil> | waited for the request: true
Serve returned: true
new request after shutdown fails: true
```

Read the results:
- The client that stopped in the middle of its headers was **disconnected by the server** shortly after `ReadHeaderTimeout` (200 ms here), well before our own 2 second read deadline, instead of holding the connection forever.
- `Shutdown` started while `/slow` was running. It **waited** for the handler to finish, and the client received the complete body. Only then did `Shutdown` return `nil`.
- `Serve` returned `http.ErrServerClosed` as soon as the shutdown began, and a request made after the shutdown was refused.

In a real program, the signal part looks like this (illustrative, it needs a real signal, so it is not run here; the Node and Python lessons show the same sequence):

```go {norun=true}
package main

import (
	"context"
	"errors"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"
)

func main() {
	server := &http.Server{Addr: ":8080", Handler: http.NewServeMux(), ReadHeaderTimeout: 5 * time.Second}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	go func() {
		if err := server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Fatal(err)
		}
	}()

	<-ctx.Done() // wait for SIGTERM or Ctrl+C
	stop()       // a second signal now kills the process immediately

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	if err := server.Shutdown(shutdownCtx); err != nil {
		log.Printf("graceful shutdown failed: %v", err) // the deadline passed with requests still running
		server.Close()                                  // force the remaining connections closed
	}
}
```

{{< part "ops" "Shutdown and timeouts in production" >}}

- **Always set `ReadHeaderTimeout`.** It is the minimum that protects against slowloris. Add `ReadTimeout` and `WriteTimeout` for APIs, and `IdleTimeout` so idle keep-alive connections are released.
- **`WriteTimeout` conflicts with streaming.** A long download or an SSE stream would be killed. Leave it generous, or extend the deadline per request with `http.NewResponseController(w).SetWriteDeadline` (the next lesson uses this idea).
- **Limit request bodies** with `http.MaxBytesReader` or `http.MaxBytesHandler`, as in the JSON lesson. Timeouts bound time, and this bounds memory.
- **Match the orchestrator.** Kubernetes sends `SIGTERM`, waits `terminationGracePeriodSeconds` (30 s by default), then sends `SIGKILL`. Your `Shutdown` timeout must be shorter. Also, readiness probes should start failing **before** you stop accepting requests, so the load balancer stops sending traffic.
- **`Shutdown` does not touch hijacked connections** (WebSockets) and does not wait for background goroutines. Use `server.RegisterOnShutdown` to tell long-lived connections to close, and a `sync.WaitGroup` for your own workers.
- **Close resources after the server:** database pools, queues and loggers go last, in `defer` order, so in-flight requests can still use them.
- **Exit code.** Return `0` after a clean shutdown. A non-zero code tells the orchestrator that the deploy had a problem.
- **Do not call `os.Exit` or `log.Fatal` after starting the server in another goroutine** unless you mean to skip deferred cleanup.

{{< part "impact" "What you can do now" >}}

- Build an `http.Server` with timeouts that protect it from slow and stalled clients.
- Shut down gracefully on `SIGTERM` so in-flight requests complete, and treat `ErrServerClosed` as the normal result.
- Pick shutdown timeouts that fit an orchestrator's grace period.

{{< callout type="exercise" title="Exercise: A server that drains" >}}
Write `Run(ctx context.Context, handler http.Handler, listener net.Listener, grace time.Duration) error` that serves on `listener` until `ctx` is cancelled, then calls `Shutdown` with a `grace` timeout and returns `nil` after a clean shutdown (not `http.ErrServerClosed`). Write a test that: starts `Run` with a handler that takes 100 ms, makes a request, cancels the context while the request is in flight, checks that the client still gets its full response, and that `Run` returns `nil`; and a second test where the handler blocks until the request context is cancelled and `grace` is 50 ms, checking that `Run` returns an error that wraps `context.DeadlineExceeded`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"testing"
	"time"
)

func Run(ctx context.Context, handler http.Handler, listener net.Listener, grace time.Duration) error {
	server := &http.Server{Handler: handler, ReadHeaderTimeout: 5 * time.Second}
	serveErr := make(chan error, 1)
	go func() { serveErr <- server.Serve(listener) }()

	select {
	case err := <-serveErr:
		return err // the server stopped by itself
	case <-ctx.Done():
	}

	shutdownCtx, cancel := context.WithTimeout(context.Background(), grace)
	defer cancel()
	if err := server.Shutdown(shutdownCtx); err != nil {
		server.Close()
		return fmt.Errorf("shutdown: %w", err)
	}
	if err := <-serveErr; !errors.Is(err, http.ErrServerClosed) {
		return err
	}
	return nil
}

func TestRunDrains(t *testing.T) {
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	started := make(chan struct{})
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		close(started)
		time.Sleep(100 * time.Millisecond)
		fmt.Fprint(w, "complete")
	})
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan error, 1)
	go func() { done <- Run(ctx, handler, listener, 5*time.Second) }()

	bodies := make(chan string, 1)
	go func() {
		response, err := http.Get("http://" + listener.Addr().String())
		if err != nil {
			bodies <- "error: " + err.Error()
			return
		}
		defer response.Body.Close()
		body, _ := io.ReadAll(response.Body)
		bodies <- string(body)
	}()
	<-started
	cancel()

	if body := <-bodies; body != "complete" {
		t.Errorf("client got %q, want the complete response", body)
	}
	if err := <-done; err != nil {
		t.Errorf("Run = %v, want nil after a clean shutdown", err)
	}
}

func TestRunGraceExpires(t *testing.T) {
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	started := make(chan struct{})
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		close(started)
		<-r.Context().Done() // blocks until the connection is closed
	})
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan error, 1)
	go func() { done <- Run(ctx, handler, listener, 50*time.Millisecond) }()

	go http.Get("http://" + listener.Addr().String())
	<-started
	cancel()

	if err := <-done; !errors.Is(err, context.DeadlineExceeded) {
		t.Errorf("Run = %v, want an error wrapping context.DeadlineExceeded", err)
	}
}
```

</details>

{{< quiz id="shutdown1" q="What does http.Server.Shutdown do that Close does not?" options="It stops accepting new connections and waits for active requests to finish|It kills active requests immediately|It restarts the server with new settings" answer="0" explain="Shutdown is graceful: listeners close, idle connections close, and active requests get time to finish, bounded by the context. Close drops connections right away." >}}

**Further reading**

- [Package net/http: Server](https://pkg.go.dev/net/http#Server)
- [Package os/signal](https://pkg.go.dev/os/signal)
- [Cloudflare: The complete guide to Go net/http timeouts](https://blog.cloudflare.com/the-complete-guide-to-golang-net-http-timeouts/)
