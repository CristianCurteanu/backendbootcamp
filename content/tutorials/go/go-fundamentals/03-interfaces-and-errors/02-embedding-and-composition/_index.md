---
title: "Embedding and Composition"
linkTitle: "Embedding and Composition"
description: "Compose behavior in Go with struct and interface embedding, method promotion, decorators that wrap an interface, and functional options."
weight: 2
---

{{< part "concept" "Composition over inheritance" >}}

Go has no inheritance. It builds larger types out of smaller ones with **composition**, and **embedding** makes that convenient.
- **Struct embedding.** A field that has only a type, no name, is **embedded**: `type Service struct { Logger; Name string }`. The fields and methods of `Logger` are **promoted**: you can call `service.Log("...")` directly. The embedded value is still a normal field, reachable as `service.Logger`.
- **No polymorphism by embedding.** This is the main difference from inheritance. If `Base` has methods `A` and `B`, and `A` calls `B`, then a type that embeds `Base` and defines its own `B` does **not** change what `Base.A` calls. The inner type does not know about its outer type.
- **Interface embedding.** An interface can embed others: `type ReadWriter interface { Reader; Writer }`.
- **Decorators.** A type that holds an interface and implements the same interface can **wrap** another implementation and add behavior (logging, metrics, caching, retries). This is the Go way to build middleware.
- **Functional options.** For constructors with many optional settings, accept variadic **option functions**: `NewServer(WithPort(8080), WithTimeout(time.Second))`. The API can grow without breaking callers.

{{< part "code" "Embedding, a decorator and functional options" >}}

### Embed a type and promote its methods

Embedding adds the fields and methods of one type to another, and the outer type can override them.

```go {output=auto}
package main

import (
	"fmt"
	"strings"
	"time"
)

type Logger struct {
	Prefix string
	lines  []string
}

func (l *Logger) Log(message string) {
	l.lines = append(l.lines, l.Prefix+message)
}

type Service struct {
	*Logger // embedded: Log is promoted to Service
	Name    string
}

type Base struct{}

func (Base) Name() string       { return "base" }
func (b Base) Describe() string { return "I am " + b.Name() }

type Derived struct{ Base }

func (Derived) Name() string { return "derived" }

```

### Decorate an interface

A wrapper that embeds an interface adds behavior such as logging to any implementation.

```go {cont=true}
// Store is an interface, and loggingStore decorates any Store.
type Store interface {
	Get(key string) (string, bool)
}

type mapStore map[string]string

func (m mapStore) Get(key string) (string, bool) {
	v, ok := m[key]
	return v, ok
}

type loggingStore struct {
	Store // embed the interface: Get is forwarded unless we override it
	log   *Logger
}

func (s loggingStore) Get(key string) (string, bool) {
	value, ok := s.Store.Get(key)
	s.log.Log(fmt.Sprintf("get %s -> found=%v", key, ok))
	return value, ok
}

```

### Functional options

A constructor accepts option functions, so callers set only what they need, and main puts it all together.

```go {cont=true}
type Server struct {
	port    int
	timeout time.Duration
	name    string
}

type Option func(*Server)

func WithPort(port int) Option           { return func(s *Server) { s.port = port } }
func WithTimeout(d time.Duration) Option { return func(s *Server) { s.timeout = d } }

func NewServer(name string, options ...Option) *Server {
	server := &Server{name: name, port: 8080, timeout: 30 * time.Second} // defaults
	for _, option := range options {
		option(server)
	}
	return server
}

func main() {
	service := Service{Logger: &Logger{Prefix: "[svc] "}, Name: "billing"}
	service.Log("started " + service.Name)
	fmt.Println(service.lines)

	d := Derived{}
	fmt.Println("Derived.Name():", d.Name(), "| Describe() uses Base's Name:", d.Describe())

	log := &Logger{Prefix: "[store] "}
	var store Store = loggingStore{Store: mapStore{"a": "1"}, log: log}
	store.Get("a")
	store.Get("b")
	fmt.Println(strings.Join(log.lines, "; "))

	defaults := NewServer("api")
	custom := NewServer("admin", WithPort(9090), WithTimeout(5*time.Second))
	fmt.Println(defaults.name, defaults.port, defaults.timeout, "|", custom.name, custom.port, custom.timeout)
}
```

```text {filename="Output"}
[[svc] started billing]
Derived.Name(): derived | Describe() uses Base's Name: I am base
[store] get a -> found=true; [store] get b -> found=false
api 8080 30s | admin 9090 5s
```

Read the results:
- `service.Log(...)` calls the method of the embedded `*Logger`, and `service.lines` reaches its unexported field because they are in the same package.
- `Derived` has its own `Name`, but `Describe`, which is promoted from `Base`, still calls **`Base.Name`**. There is no virtual dispatch in Go. If you need that behavior, pass an interface or a function.
- `loggingStore` embeds a `Store`, overrides `Get` to add logging, and keeps all the behavior of the wrapped store. It can wrap **any** `Store`: a map, a database or another decorator.
- The options configure the server without a constructor for every combination, and the defaults hold when no option is given.

{{< part "ops" "Composition in production code" >}}

- **Prefer a named field when you do not want promotion.** Embedding exposes every promoted method in your public API. Embedding `sync.Mutex` publishes `Lock` and `Unlock` to all callers. A field `mu sync.Mutex` keeps it private.
- **Beware of name collisions.** If two embedded types have a method with the same name at the same depth, the selector is **ambiguous**, and calling it is a compile error.
- **Decorators should keep the same behavior contract.** A caching or retrying decorator for a `Store` must return the same kinds of results and errors as the store it wraps.
- **Middleware is the same pattern.** An HTTP middleware is a function from `http.Handler` to `http.Handler`. The service module builds a chain of them.
- **Use functional options for public constructors with many optional settings,** and a config struct when callers usually set most of the fields. Validate the result in the constructor, and return an error for invalid combinations.
- **Do not embed to reuse code only.** Embedding says "this type **is** also a Logger" for the purposes of the method set. If you only want to use a logger, use a field.
- **Embedding an interface in a struct leaves methods nil.** If you embed `Store` and forget to set it, calling a promoted method panics with a nil pointer. Constructors should set it.
- **Avoid deep embedding chains.** They make it hard to see where a method comes from. One or two levels are usually the limit of clarity.

{{< part "impact" "What you can do now" >}}

- Compose types with embedding, and explain why it is not inheritance.
- Write a decorator that wraps an interface to add behavior.
- Build flexible constructors with functional options.

{{< callout type="exercise" title="Exercise: A counting reader" >}}
Write `CountingReader` that wraps an `io.Reader` and keeps the number of **bytes read** so far, in an exported method `Count() int`. It implements `io.Reader` by calling the wrapped reader's `Read`, so you can pass it to `io.ReadAll`. Check that reading `"hello, world"` through it reports `12`, that it also works in two reads of a small buffer, and that errors, including `io.EOF`, pass through unchanged.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"errors"
	"fmt"
	"io"
	"strings"
)

type CountingReader struct {
	reader io.Reader
	count  int
}

func NewCountingReader(r io.Reader) *CountingReader {
	return &CountingReader{reader: r}
}

func (c *CountingReader) Read(p []byte) (int, error) {
	n, err := c.reader.Read(p)
	c.count += n
	return n, err
}

func (c *CountingReader) Count() int { return c.count }

type brokenReader struct{}

func (brokenReader) Read([]byte) (int, error) { return 0, errors.New("disk failure") }

func main() {
	counter := NewCountingReader(strings.NewReader("hello, world"))
	data, err := io.ReadAll(counter)
	if err != nil || string(data) != "hello, world" || counter.Count() != 12 {
		panic(fmt.Sprint("ReadAll: ", string(data), err, counter.Count()))
	}

	small := NewCountingReader(strings.NewReader("abcdef"))
	buffer := make([]byte, 4)
	n1, _ := small.Read(buffer)
	n2, err := small.Read(buffer)
	if n1 != 4 || n2 != 2 || err != nil || small.Count() != 6 {
		panic(fmt.Sprint("small reads: ", n1, n2, err, small.Count()))
	}
	if _, err := small.Read(buffer); err != io.EOF {
		panic(fmt.Sprint("expected EOF, got ", err))
	}

	broken := NewCountingReader(brokenReader{})
	if _, err := io.ReadAll(broken); err == nil || err.Error() != "disk failure" {
		panic(fmt.Sprint("error should pass through: ", err))
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="emb1" q="If Base.Describe calls Base.Name, and Derived embeds Base and defines its own Name, which Name does Describe call?" options="Base.Name, because Go has no virtual dispatch|Derived.Name|It is a compile error" answer="0" explain="The embedded type does not know its outer type. Promoted methods always run with the embedded value, so they call Base.Name." >}}

**Further reading**

- [Effective Go: Embedding](https://go.dev/doc/effective_go#embedding)
- [Effective Go: Embedding](https://go.dev/doc/effective_go#embedding)
- [Dave Cheney: Functional options for friendly APIs](https://dave.cheney.net/2014/10/17/functional-options-for-friendly-apis)
