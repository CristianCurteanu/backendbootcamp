---
title: "Interfaces"
linkTitle: "Interfaces"
description: "Define behavior with small interfaces that types satisfy implicitly, use type assertions and type switches, and avoid the typed-nil trap."
weight: 1
---

{{< part "concept" "Behavior, not inheritance" >}}

An **interface** is a set of method signatures: `type Shape interface { Area() float64 }`. Any type that has those methods **satisfies** the interface **automatically**. There is no `implements` keyword, and the type does not need to know the interface exists. This is called **implicit** (structural) satisfaction.

Why this matters for design:
- **The consumer defines the interface.** A function that only needs to read declares a one-method interface for what it needs, and every type that has the method works with it, including types from other packages and test fakes.
- **Small interfaces are the best ones.** The standard library is full of one-method interfaces: `io.Reader`, `io.Writer`, `fmt.Stringer`, `error`. A proverb says: "The bigger the interface, the weaker the abstraction."
- **Accept interfaces, return concrete types.** Parameters should be as general as the function needs. Results should be concrete, so callers can use everything the type offers.

An **interface value** holds two things: the **dynamic type** and the **dynamic value**. It is `nil` only when both are absent. The empty interface, **`any`**, is satisfied by every type. To get the concrete value back, use a **type assertion** (`v, ok := x.(Circle)`) or a **type switch** (`switch v := x.(type)`).

A type satisfies an interface by having the methods, with no declaration, and a variable of the interface type holds any such value.

```mermaid
flowchart LR
  I["interface Shape: Area() float64"]
  C["Circle has Area()"] -.->|"satisfies"| I
  R["Rect has Area()"] -.->|"satisfies"| I
  F["func total(shapes ...Shape)"] --> I
```

{{< part "code" "Polymorphism, fakes, type switches and the typed-nil trap" >}}

### Define the interface and implement it

A type satisfies an interface by having its methods, with no declaration of intent.

```go {output=auto}
package main

import (
	"fmt"
	"math"
)

type Shape interface {
	Area() float64
	Perimeter() float64
}

type Circle struct{ Radius float64 }
type Rect struct{ Width, Height float64 }

func (c Circle) Area() float64      { return math.Pi * c.Radius * c.Radius }
func (c Circle) Perimeter() float64 { return 2 * math.Pi * c.Radius }
func (r Rect) Area() float64        { return r.Width * r.Height }
func (r Rect) Perimeter() float64   { return 2 * (r.Width + r.Height) }

// A compile-time check that Circle satisfies Shape.
var _ Shape = Circle{}

func totalArea(shapes []Shape) float64 {
	total := 0.0
	for _, s := range shapes {
		total += s.Area()
	}
	return total
}

```

### Type switches and small interfaces

A type switch inspects the dynamic type, and an interface defined where it is used stays small and easy to fake.

```go {cont=true}
func describe(value any) string {
	switch v := value.(type) {
	case nil:
		return "nothing"
	case int:
		return fmt.Sprintf("int %d", v)
	case string:
		return fmt.Sprintf("string %q", v)
	case Shape:
		return fmt.Sprintf("a shape with area %.1f", v.Area())
	case error:
		return "error: " + v.Error()
	default:
		return fmt.Sprintf("something else: %T", v)
	}
}

// Notifier is defined where it is used, and it is small.
type Notifier interface {
	Notify(message string) error
}

type recorder struct{ messages []string }

func (r *recorder) Notify(message string) error {
	r.messages = append(r.messages, message)
	return nil
}

func alert(n Notifier, user string) error {
	return n.Notify("hello " + user)
}

```

### The typed nil trap, and the main function

A nil pointer stored in an interface is not a nil interface, which is a classic source of surprise.

```go {cont=true}
type MyError struct{}

func (*MyError) Error() string { return "my error" }

// mayFail returns a typed nil pointer in an error interface: a classic mistake.
func mayFail() error {
	var err *MyError
	return err
}

func main() {
	shapes := []Shape{Circle{1}, Rect{2, 3}}
	fmt.Printf("total area: %.2f\n", totalArea(shapes))

	for _, v := range []any{42, "go", Rect{1, 1}, fmt.Errorf("oops"), nil, 3.5} {
		fmt.Println(describe(v))
	}

	var s Shape = Rect{4, 5}
	if r, ok := s.(Rect); ok {
		fmt.Println("assertion succeeded, width:", r.Width)
	}
	if _, ok := s.(Circle); !ok {
		fmt.Println("it is not a Circle")
	}

	fake := &recorder{}
	_ = alert(fake, "ada")
	fmt.Println("the fake saw:", fake.messages)

	err := mayFail()
	fmt.Println("typed nil in an interface is nil:", err == nil)
	var empty error
	fmt.Println("a real nil interface is nil:", empty == nil)
}
```

```text {filename="Output"}
total area: 9.14
int 42
string "go"
a shape with area 1.0
error: oops
nothing
something else: float64
assertion succeeded, width: 4
it is not a Circle
the fake saw: [hello ada]
typed nil in an interface is nil: false
a real nil interface is nil: true
```

An incomplete type is rejected where you use it as the interface:

```go {expect=error}
package main

import "fmt"

type Shape interface {
	Area() float64
	Perimeter() float64
}

type Square struct{ Side float64 }

func (s Square) Area() float64 { return s.Side * s.Side }

func main() {
	var shape Shape = Square{2}
	fmt.Println(shape.Area())
}
```

```text {filename="Output"}
./main.go:15:20: cannot use Square{…} (value of struct type Square) as Shape value in variable declaration: Square does not implement Shape (missing method Perimeter)
```

Read the results:
- `totalArea` accepts anything with the two methods. `Circle` and `Rect` never mention `Shape`.
- The **type switch** found the dynamic type of each value. The `Shape` case matched `Rect{1, 1}` because it has the methods, and `error` matched the error value.
- `recorder` is a **fake** for `Notifier`. A test passes it instead of a real email sender, which is the main reason Go code defines small interfaces.
- `mayFail` returned a `*MyError` that is nil. The interface still holds the **type** `*MyError`, so `err == nil` is **false**. This is the typed-nil trap.
- The compile error names the exact missing method.

{{< part "ops" "Designing with interfaces" >}}

- **Define interfaces in the package that uses them,** not in the package that implements them. Then the implementation package has no dependency on the consumer, and each consumer asks for exactly what it needs.
- **Do not create an interface until you have two implementations or a test that needs a fake.** An interface with one implementation that nobody fakes is noise. You can extract one later without changing the implementation.
- **Return `nil` explicitly for errors.** In a function that returns `error`, write `return nil`, and never return a variable of a concrete pointer type that might be nil.
- **Keep interfaces to one to three methods.** Compose larger ones from small ones (`io.ReadWriter` is `Reader` and `Writer`). Wide interfaces are hard to fake and hard to satisfy.
- **Avoid `any` in APIs.** It moves type checks from the compiler to runtime. Use generics or a real interface. `any` fits JSON decoding, logging and plugin boundaries.
- **A type switch needs a `default`** when new types can appear. Silent fall-through on an unexpected type hides bugs.
- **Interface method calls are dynamic.** They cost a little more than direct calls and block some inlining. This rarely matters, so measure before you remove an interface for speed.
- **Document the contract,** not only the signature. "Write must not retain `p`" and "Read may return data and an error together" are part of `io.Writer` and `io.Reader`, and implementations must follow them.

{{< part "impact" "What you can do now" >}}

- Define small interfaces at the point of use, and satisfy them implicitly.
- Write fakes for tests, and use type assertions and type switches.
- Recognize and avoid the typed-nil interface trap.

{{< callout type="exercise" title="Exercise: Notify through several channels" >}}
Define the interface `Notifier` with `Notify(message string) error`. Write a `recorder` fake that stores messages, a `failing` notifier that always returns an error, and `alertAll(notifiers []Notifier, message string) (delivered int, failures []error)` that tries **every** notifier, counts the successes and collects the errors. A failing notifier must not stop the others. Check a mix of fakes.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {check=true}
package main

import (
	"errors"
	"fmt"
	"slices"
)

type Notifier interface {
	Notify(message string) error
}

type recorder struct{ messages []string }

func (r *recorder) Notify(message string) error {
	r.messages = append(r.messages, message)
	return nil
}

type failing struct{ reason string }

func (f failing) Notify(string) error { return errors.New(f.reason) }

func alertAll(notifiers []Notifier, message string) (delivered int, failures []error) {
	for _, n := range notifiers {
		if err := n.Notify(message); err != nil {
			failures = append(failures, err)
			continue
		}
		delivered++
	}
	return delivered, failures
}

func main() {
	first, second := &recorder{}, &recorder{}
	notifiers := []Notifier{first, failing{"smtp down"}, second, failing{"quota exceeded"}}
	delivered, failures := alertAll(notifiers, "deploy finished")
	if delivered != 2 || len(failures) != 2 {
		panic(fmt.Sprint("delivered ", delivered, " failures ", failures))
	}
	if !slices.Equal(first.messages, []string{"deploy finished"}) || !slices.Equal(second.messages, []string{"deploy finished"}) {
		panic("the recorders did not receive the message")
	}
	if failures[0].Error() != "smtp down" || failures[1].Error() != "quota exceeded" {
		panic("errors out of order")
	}
	if d, f := alertAll(nil, "nobody"); d != 0 || len(f) != 0 {
		panic("empty list")
	}
	fmt.Println("ok")
}
```

</details>

{{< quiz id="if1" q="When does a Go type satisfy an interface?" options="When it has all the methods of the interface|When it declares that it implements the interface|When it is in the same package" answer="0" explain="Satisfaction is implicit. A type satisfies an interface by having its methods, and it does not need to mention the interface." >}}

**Further reading**

- [A Tour of Go: Interfaces](https://go.dev/tour/methods/9)
- [Go Wiki: Code Review Comments, Interfaces](https://go.dev/wiki/CodeReviewComments#interfaces)
- [Go FAQ: Why is my nil error value not equal to nil](https://go.dev/doc/faq#nil_error)
