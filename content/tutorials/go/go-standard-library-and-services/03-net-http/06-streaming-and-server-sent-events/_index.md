---
title: "Streaming Responses and Server-Sent Events"
linkTitle: "Streaming Responses and Server-Sent Events"
description: "Stream large responses and live events with http.Flusher and ResponseController, serve Server-Sent Events, detect client disconnects, and consume streams in Go."
weight: 6
---

{{< part "concept" "Sending data before the handler returns" >}}

Normally a handler builds its whole answer and returns. **Streaming** sends parts as they become ready: a large export, progress updates, a log tail, or a live feed. Go gives you three tools:

- **`http.Flusher` / `http.NewResponseController(w).Flush()`** pushes the buffered bytes to the client now. Without a flush, small writes stay in a buffer.
- **`r.Context().Done()`** closes when the client disconnects. A streaming handler must watch it, or it keeps working for nobody and leaks.
- **Chunked transfer encoding** is chosen automatically by the server when you do not set `Content-Length`, so you can write as long as you like.

**Server-Sent Events (SSE)** is a simple standard for a one-way stream from server to browser over plain HTTP: the response has `Content-Type: text/event-stream`, and the body is lines. An event is a block of lines ended by a **blank line**:

```text
id: 1
event: tick
data: first line
data: second line

```

Browsers consume it with `EventSource`, which **reconnects by itself** and sends the last `id` back in the **`Last-Event-ID`** header, so the server can resume. A line starting with `:` is a comment, often used as a heartbeat to keep proxies from closing the idle connection.

The handler writes events, flushes each one, and stops when the client disconnects.

```mermaid
sequenceDiagram
  participant B as Browser EventSource
  participant S as Go handler
  B->>S: GET /events
  S-->>B: text/event-stream, id 1 data
  S-->>B: id 2 data
  B-xS: connection drops
  B->>S: reconnect, Last-Event-ID 2
  S-->>B: id 3 data
```

{{< part "code" "An SSE endpoint, and a client that reads it" >}}

### Write the event stream

The handler writes events, flushes each one, and stops when the client disconnects.

```go {output=auto}
package main

import (
	"bufio"
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strconv"
	"strings"
	"time"
)

func events(w http.ResponseWriter, r *http.Request) {
	controller := http.NewResponseController(w)
	w.Header().Set("Content-Type", "text/event-stream")
	w.Header().Set("Cache-Control", "no-cache")

	last, _ := strconv.Atoi(r.Header.Get("Last-Event-ID")) // resume after this id
	for id := last + 1; id <= last+3; id++ {
		select {
		case <-r.Context().Done():
			return // the client went away
		case <-time.After(10 * time.Millisecond):
		}
		fmt.Fprintf(w, "id: %d\nevent: tick\ndata: message %d\n\n", id, id)
		if err := controller.Flush(); err != nil {
			return
		}
	}
}

```

### Read events as a client

A small parser turns the stream back into events.

```go {cont=true}
func readEvents(ctx context.Context, url, lastID string, limit int) ([]string, error) {
	request, err := http.NewRequestWithContext(ctx, "GET", url, nil)
	if err != nil {
		return nil, err
	}
	if lastID != "" {
		request.Header.Set("Last-Event-ID", lastID)
	}
	response, err := http.DefaultClient.Do(request)
	if err != nil {
		return nil, err
	}
	defer response.Body.Close()

	var got []string
	var id, data string
	scanner := bufio.NewScanner(response.Body)
	for scanner.Scan() {
		line := scanner.Text()
		switch {
		case line == "": // a blank line ends one event
			if data != "" {
				got = append(got, id+":"+data)
				if len(got) == limit {
					return got, nil
				}
			}
			id, data = "", ""
		case strings.HasPrefix(line, "id: "):
			id = strings.TrimPrefix(line, "id: ")
		case strings.HasPrefix(line, "data: "):
			data = strings.TrimPrefix(line, "data: ")
		}
	}
	return got, scanner.Err()
}

```

### Run the demo

Read all events, resume with Last-Event-ID, stop early, and detect the disconnect on the server.

```go {cont=true}
func main() {
	disconnects := make(chan struct{})
	mux := http.NewServeMux()
	mux.HandleFunc("GET /events", events)
	mux.HandleFunc("GET /forever", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprint(w, ": connected\n\n")
		http.NewResponseController(w).Flush()
		<-r.Context().Done() // returns when the client disconnects
		close(disconnects)
	})
	server := httptest.NewServer(mux)
	defer server.Close()

	response, err := http.Get(server.URL + "/events")
	if err != nil {
		panic(err)
	}
	fmt.Println("content type:", response.Header.Get("Content-Type"))
	fmt.Println("transfer encoding:", response.TransferEncoding)
	response.Body.Close()

	got, err := readEvents(context.Background(), server.URL+"/events", "", 10)
	fmt.Println("all events:", got, err)

	got, err = readEvents(context.Background(), server.URL+"/events", "3", 10)
	fmt.Println("resumed after id 3:", got, err)

	got, err = readEvents(context.Background(), server.URL+"/events", "", 2)
	fmt.Println("stopped early after 2:", got, err)

	ctx, cancel := context.WithCancel(context.Background())
	go func() {
		request, _ := http.NewRequestWithContext(ctx, "GET", server.URL+"/forever", nil)
		if response, err := http.DefaultClient.Do(request); err == nil {
			defer response.Body.Close()
			bufio.NewReader(response.Body).ReadString('\n')
			cancel() // disconnect
		}
	}()
	select {
	case <-disconnects:
		fmt.Println("server noticed the disconnect")
	case <-time.After(3 * time.Second):
		fmt.Println("server did not notice the disconnect")
	}
}
```

```text {filename="Output"}
content type: text/event-stream
transfer encoding: [chunked]
all events: [1:message 1 2:message 2 3:message 3] <nil>
resumed after id 3: [4:message 4 5:message 5 6:message 6] <nil>
stopped early after 2: [1:message 1 2:message 2] <nil>
server noticed the disconnect
```

Read the results:
- The response is `text/event-stream`, and with no `Content-Length` the server used **chunked** transfer encoding.
- The client parsed three events from the stream. With `Last-Event-ID: 3` the server continued at id 4, which is how reconnection resumes without loss.
- The client may stop reading early. It read two events and closed the connection, and the server's handler ended through `r.Context().Done()`.
- The `/forever` handler returned when the client disconnected, which is the signal to stop work and free resources.

A browser needs only a few lines on its side (illustrative, not run here):

```text
const source = new EventSource("/events");
source.addEventListener("tick", event => console.log(event.lastEventId, event.data));
```

{{< part "ops" "Streaming in production" >}}

- **Always watch `r.Context().Done()`.** Without it a disconnected client leaves a goroutine running forever, which becomes a leak at scale.
- **Check the flush error.** `Flush` fails when the connection is gone or the writer cannot flush. Return when it does.
- **Beware of buffering layers.** Reverse proxies (nginx), compression middleware and `http.TimeoutHandler` buffer the response. For nginx, answer with `X-Accel-Buffering: no`, and do not compress event streams.
- **Send heartbeats** (a comment line such as `: ping`) every 15 to 30 seconds so that idle connections are not closed by proxies and load balancers.
- **Lift the write deadline for streams.** A server-wide `WriteTimeout` ends the stream. Use `controller.SetWriteDeadline(time.Time{})` for this response, or `SetWriteDeadline(time.Now().Add(...))` before each write.
- **Fan-out needs structure.** A broadcast hub that keeps one buffered channel per subscriber, drops or disconnects slow subscribers, and removes subscribers on disconnect is the usual design. Never let one slow client block the publisher.
- **HTTP/1.1 limits browsers to about six connections per host,** so many open `EventSource` tabs can starve other requests. HTTP/2 removes that limit.
- **Use SSE for one-way updates,** and WebSockets (a third-party package, not in the standard library) when the client must also send a stream of messages.

{{< part "impact" "What you can do now" >}}

- Stream responses with `Flush` and chunked encoding, and stop when the client disconnects.
- Serve and consume Server-Sent Events, including resuming with `Last-Event-ID`.
- Avoid the common streaming problems: buffering layers, write timeouts and leaked handlers.

{{< callout type="exercise" title="Exercise: A progress stream" >}}
Write `func progress(steps int, delay time.Duration) http.HandlerFunc` that streams `steps` SSE events named `progress` with data `1/steps`, `2/steps`, and so on, then a final event named `done` with data `ok`, flushing after each. It must stop early if the client disconnects. Test with `httptest.NewServer`: read the whole stream and check all events in order with the right event names, and check with a cancelled context that the handler stops before sending all events (use a channel closed by the handler's `defer` to know it returned).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"bufio"
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"reflect"
	"strings"
	"testing"
	"time"
)

func progress(steps int, delay time.Duration, finished chan<- struct{}) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		if finished != nil {
			defer close(finished)
		}
		controller := http.NewResponseController(w)
		w.Header().Set("Content-Type", "text/event-stream")
		w.Header().Set("Cache-Control", "no-cache")
		for step := 1; step <= steps; step++ {
			select {
			case <-r.Context().Done():
				return
			case <-time.After(delay):
			}
			fmt.Fprintf(w, "event: progress\ndata: %d/%d\n\n", step, steps)
			if controller.Flush() != nil {
				return
			}
		}
		fmt.Fprint(w, "event: done\ndata: ok\n\n")
		controller.Flush()
	}
}

func TestProgressStream(t *testing.T) {
	server := httptest.NewServer(progress(3, time.Millisecond, nil))
	defer server.Close()

	response, err := http.Get(server.URL)
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()

	var got []string
	var event string
	scanner := bufio.NewScanner(response.Body)
	for scanner.Scan() {
		line := scanner.Text()
		if name, ok := strings.CutPrefix(line, "event: "); ok {
			event = name
		}
		if data, ok := strings.CutPrefix(line, "data: "); ok {
			got = append(got, event+" "+data)
		}
	}
	want := []string{"progress 1/3", "progress 2/3", "progress 3/3", "done ok"}
	if !reflect.DeepEqual(got, want) {
		t.Errorf("events = %v, want %v", got, want)
	}
}

func TestProgressStopsOnDisconnect(t *testing.T) {
	finished := make(chan struct{})
	server := httptest.NewServer(progress(1000, 20*time.Millisecond, finished))
	defer server.Close()

	ctx, cancel := context.WithCancel(context.Background())
	request, _ := http.NewRequestWithContext(ctx, "GET", server.URL, nil)
	response, err := http.DefaultClient.Do(request)
	if err != nil {
		t.Fatal(err)
	}
	bufio.NewReader(response.Body).ReadString('\n') // read the first event line
	cancel()
	response.Body.Close()

	select {
	case <-finished:
	case <-time.After(3 * time.Second):
		t.Fatal("the handler kept running after the client disconnected")
	}
}
```

</details>

{{< quiz id="sse1" q="How does an SSE client resume after a dropped connection without missing events?" options="It reconnects and sends the last received id in the Last-Event-ID header|It opens a new WebSocket|It re-requests the whole stream from the beginning with a POST" answer="0" explain="EventSource reconnects automatically and sends the last event id it saw as Last-Event-ID. The server uses it to continue where the stream stopped." >}}

**Further reading**

- [MDN: Server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)
- [HTML Standard: Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)
- [Package net/http: ResponseController](https://pkg.go.dev/net/http#ResponseController)
