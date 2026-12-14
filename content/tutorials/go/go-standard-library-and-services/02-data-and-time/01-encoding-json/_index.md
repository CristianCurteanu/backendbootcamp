---
title: "encoding/json"
linkTitle: "encoding/json"
description: "Encode and decode JSON with struct tags, handle unknown and optional fields, stream with Decoder, write custom marshalers, and read its errors."
weight: 1
---

{{< part "concept" "Structs in, structs out" >}}

`encoding/json` converts between JSON text and Go values. **`json.Marshal(v)`** returns bytes, and **`json.Unmarshal(data, &v)`** fills a value. For streams, `json.NewEncoder(w).Encode(v)` and `json.NewDecoder(r).Decode(&v)` work on writers and readers.

The mapping is mostly what you expect: structs and maps are objects, slices are arrays, strings, numbers and booleans map directly, and `nil` pointers, maps and slices become `null`. The rules that matter:
- **Only exported fields** are encoded. A lower-case field is silently ignored.
- **Struct tags** control names and options: `json:"user_name"` renames, `json:"-"` skips, `json:",omitempty"` leaves out the zero value (empty string, 0, false, nil, empty slice or map), `json:",string"` writes a number as a JSON string.
- **Decoding is case-insensitive** for field names, and **unknown fields are ignored** unless you call `decoder.DisallowUnknownFields()`.
- Decoding into `any` gives `map[string]any`, `[]any`, `string`, `bool` and **`float64` for every number**, which loses precision for large integers (use `decoder.UseNumber()` or a typed struct).
- **`[]byte`** is encoded as a base64 string. **`time.Time`** as an RFC 3339 string. A nil slice is `null`, and an empty slice is `[]`.
- A type can implement **`MarshalJSON`** and **`UnmarshalJSON`** (or `encoding.TextMarshaler`) to control its own format.
- **`json.RawMessage`** keeps a piece of JSON undecoded, for envelopes whose payload depends on a type field.

Marshal turns Go values into JSON using struct tags, and Unmarshal does the reverse into a typed value.

```mermaid
flowchart LR
  A["Go struct with json tags"] -->|"json.Marshal"| B["JSON bytes"] -->|"json.Unmarshal or Decoder"| C["Go struct"]
  B -->|"unknown or wrong type"| E["Error you must handle"]
```

{{< part "code" "Tags, decoding, errors, custom types and streams" >}}

### Structs and tags

Tags control the JSON names, omission of empty fields, and fields that are never encoded.

```go {output=auto}
package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"strings"
	"time"
)

type Address struct {
	City    string `json:"city"`
	Country string `json:"country,omitempty"`
}

type User struct {
	ID        int       `json:"id"`
	Name      string    `json:"name"`
	Email     *string   `json:"email"` // a pointer tells "absent" from "empty"
	Tags      []string  `json:"tags"`
	Admin     bool      `json:"admin,omitempty"`
	Address   *Address  `json:"address,omitempty"`
	CreatedAt time.Time `json:"created_at"`
	password  string    // unexported: never encoded
	Internal  string    `json:"-"`
}

```

### A custom JSON form for an enum

MarshalJSON and UnmarshalJSON let a type choose its own JSON representation.

```go {cont=true}
// Level has its own JSON form: a string instead of a number.
type Level int

const (
	Debug Level = iota
	Info
	Error
)

var levelNames = []string{"debug", "info", "error"}

func (l Level) MarshalJSON() ([]byte, error) { return json.Marshal(levelNames[l]) }

func (l *Level) UnmarshalJSON(data []byte) error {
	var name string
	if err := json.Unmarshal(data, &name); err != nil {
		return err
	}
	for i, candidate := range levelNames {
		if candidate == name {
			*l = Level(i)
			return nil
		}
	}
	return fmt.Errorf("unknown level %q", name)
}

```

### Marshal and unmarshal

Encode values, pretty print, and decode into a struct.

```go {cont=true}
func main() {
	user := User{ID: 7, Name: "Ada", Tags: nil, CreatedAt: time.Date(2025, 1, 15, 10, 30, 0, 0, time.UTC), password: "secret", Internal: "x"}
	data, _ := json.Marshal(user)
	fmt.Println(string(data))

	empty := User{Tags: []string{}}
	data, _ = json.Marshal(empty)
	fmt.Println("empty slice and zero time:", string(data))

	pretty, _ := json.MarshalIndent(map[string]any{"b": 2, "a": []int{1, 2}}, "", "  ")
	fmt.Println(string(pretty))

	var decoded User
	input := `{"ID": 1, "NAME": "Grace", "email": null, "tags": ["a","b"], "unknown": true}`
	err := json.Unmarshal([]byte(input), &decoded)
	fmt.Printf("case-insensitive names, unknown field ignored: %+v %v\n", decoded.Name, err)
	fmt.Println("null email stays nil:", decoded.Email == nil, "| tags:", decoded.Tags)

```

### Strict decoding and errors

This continues inside the function above. DisallowUnknownFields, decoding into any, and the specific error types.

```go {cont=true}
	strict := json.NewDecoder(strings.NewReader(input))
	strict.DisallowUnknownFields()
	fmt.Println("strict decoder:", strict.Decode(&decoded))

	var anything map[string]any
	json.Unmarshal([]byte(`{"count": 3, "big": 12345678901234567890, "list": [1, "two", null]}`), &anything)
	fmt.Printf("into any: count is %T, list is %T, big is %v\n", anything["count"], anything["list"], anything["big"])

	var syntaxErr *json.SyntaxError
	err = json.Unmarshal([]byte(`{"id": 1,}`), &decoded)
	fmt.Println("syntax error:", err, "| is SyntaxError:", errors.As(err, &syntaxErr), "| offset:", syntaxErr.Offset)

	var typeErr *json.UnmarshalTypeError
	err = json.Unmarshal([]byte(`{"id": "seven"}`), &decoded)
	fmt.Println("type error:", errors.As(err, &typeErr), "| field:", typeErr.Field, "| got:", typeErr.Value)

	data, _ = json.Marshal(map[string]Level{"level": Error})
	fmt.Println("custom marshal:", string(data))
	var parsed struct{ Level Level }
	fmt.Println("custom unmarshal:", json.Unmarshal([]byte(`{"level":"info"}`), &parsed), parsed.Level == Info)
	fmt.Println("bad level:", json.Unmarshal([]byte(`{"level":"loud"}`), &parsed))

```

### Delayed decoding and streams

This continues inside the function above. RawMessage waits for a type tag, and a Decoder reads a stream of values.

```go {cont=true}
	var envelope struct {
		Type    string          `json:"type"`
		Payload json.RawMessage `json:"payload"`
	}
	json.Unmarshal([]byte(`{"type":"point","payload":{"x":1,"y":2}}`), &envelope)
	var point struct{ X, Y int }
	json.Unmarshal(envelope.Payload, &point)
	fmt.Println("RawMessage delays decoding:", envelope.Type, point)

	stream := json.NewDecoder(strings.NewReader(`{"n":1} {"n":2} {"n":3}`))
	sum := 0
	for stream.More() {
		var item struct{ N int }
		if err := stream.Decode(&item); err != nil {
			break
		}
		sum += item.N
	}
	fmt.Println("decoded a stream of objects, sum:", sum)

	var buffer bytes.Buffer
	encoder := json.NewEncoder(&buffer)
	encoder.Encode(map[string]string{"html": "<b>&</b>"})
	encoder.SetEscapeHTML(false)
	encoder.Encode(map[string]string{"html": "<b>&</b>"})
	fmt.Print(buffer.String())
	fmt.Println("valid:", json.Valid([]byte(`{"a":1}`)), json.Valid([]byte(`{a:1}`)))
}
```

```text {filename="Output"}
{"id":7,"name":"Ada","email":null,"tags":null,"created_at":"2025-01-15T10:30:00Z"}
empty slice and zero time: {"id":0,"name":"","email":null,"tags":[],"created_at":"0001-01-01T00:00:00Z"}
{
  "a": [
    1,
    2
  ],
  "b": 2
}
case-insensitive names, unknown field ignored: Grace <nil>
null email stays nil: true | tags: [a b]
strict decoder: json: unknown field "unknown"
into any: count is float64, list is []interface {}, big is 1.2345678901234567e+19
syntax error: invalid character '}' looking for beginning of object key string | is SyntaxError: true | offset: 10
type error: true | field: id | got: string
custom marshal: {"level":"error"}
custom unmarshal: <nil> true
bad level: unknown level "loud"
RawMessage delays decoding: point {1 2}
decoded a stream of objects, sum: 6
{"html":"\u003cb\u003e\u0026\u003c/b\u003e"}
{"html":"<b>&</b>"}
valid: true false
```

Read the results:
- `password` and `Internal` do not appear. `email` is `null` because it is a nil pointer, `tags` is `null` for a nil slice and `[]` for an empty one, and `admin` and `address` were omitted by `omitempty`.
- Decoding matched `NAME` to `Name`, and ignored `unknown`. The strict decoder rejected it with an error that names the field.
- Into `any`, numbers become `float64`, and the 20-digit number lost precision. For IDs and money, decode into typed fields.
- The package reports **what** and **where**: a `*json.SyntaxError` has an `Offset`, and a `*json.UnmarshalTypeError` has the `Field` and the `Value` that did not fit.
- The `Level` type writes a name and reads it back, and rejects an unknown name with a clear error.
- `RawMessage` let the program read `type` first and decode the payload afterward. A `Decoder` read three objects from one stream.
- The encoder escapes `<`, `>` and `&` by default, which is safe for HTML. `SetEscapeHTML(false)` turns it off.

{{< part "ops" "JSON in services" >}}

- **Decode into typed structs, and validate.** A struct is documentation and a first line of defense. Check required fields and ranges after decoding, because a missing field is just the zero value.
- **Use `DisallowUnknownFields` for strict APIs,** and not for forward-compatible consumers. A client that ignores new fields survives upgrades of the server.
- **Limit the size of the body** (`http.MaxBytesReader`), and decode with a `Decoder`, so that a huge input is not buffered twice.
- **Mind numbers.** Use `int64` or `string` for IDs that exceed 2^53, because JavaScript clients lose precision above it. Never decode money into `float64`. Use integer cents, or a decimal string.
- **Pointers for optional fields,** and `omitempty` only when "zero" really means "absent". `omitempty` hides a legitimate `0` or `false`. Go 1.24 adds `omitzero`, which also handles `time.Time` properly.
- **Return `[]` and not `null` for empty lists** (`make([]T, 0)`), because clients rarely expect `null`.
- **Do not leak internal types.** Define separate request and response structs, so that renaming a field in your domain model does not break clients, and secrets such as password hashes are never one tag away from the wire.
- **Know the cost.** `encoding/json` uses reflection and allocates. For hot paths, benchmark it. Alternatives exist (`easyjson`, `jsoniter`, and the experimental `encoding/json/v2`), but pay for them only when a profile asks.

{{< part "impact" "What you can do now" >}}

- Encode and decode structs with tags, `omitempty`, pointers and nested types.
- Handle unknown fields, numbers, `RawMessage` and streams, and write custom marshalers.
- Read decoding errors precisely, and choose strict or tolerant decoding by the situation.

{{< callout type="exercise" title="Exercise: A money type with a JSON string form" >}}
Write `Money` (an `int64` number of cents) with `MarshalJSON` that writes a string such as `"12.50"`, and `UnmarshalJSON` that accepts `"12.50"`, `"12.5"` and `"12"`, and rejects negatives with more than two decimals (`"1.234"`), non-numbers and plain JSON numbers. Test a round trip inside a struct, the accepted spellings and the rejected input.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"encoding/json"
	"fmt"
	"strconv"
	"strings"
	"testing"
)

type Money int64 // cents

func (m Money) MarshalJSON() ([]byte, error) {
	sign := ""
	cents := int64(m)
	if cents < 0 {
		sign = "-"
		cents = -cents
	}
	return json.Marshal(fmt.Sprintf("%s%d.%02d", sign, cents/100, cents%100))
}

func (m *Money) UnmarshalJSON(data []byte) error {
	var text string
	if err := json.Unmarshal(data, &text); err != nil {
		return fmt.Errorf("money must be a JSON string: %w", err)
	}
	whole, fraction, hasFraction := strings.Cut(text, ".")
	if hasFraction && (len(fraction) == 0 || len(fraction) > 2) {
		return fmt.Errorf("money %q must have one or two decimals", text)
	}
	negative := strings.HasPrefix(whole, "-")
	units, err := strconv.ParseInt(strings.TrimPrefix(whole, "-"), 10, 64)
	if err != nil || units < 0 {
		return fmt.Errorf("money %q is not a number", text)
	}
	cents := units * 100
	if hasFraction {
		fractionValue, err := strconv.ParseInt(fraction, 10, 64)
		if err != nil || fractionValue < 0 {
			return fmt.Errorf("money %q is not a number", text)
		}
		if len(fraction) == 1 {
			fractionValue *= 10
		}
		cents += fractionValue
	}
	if negative {
		cents = -cents
	}
	*m = Money(cents)
	return nil
}

type Invoice struct {
	Total Money `json:"total"`
	Tax   Money `json:"tax"`
}

func TestMoneyRoundTrip(t *testing.T) {
	original := Invoice{Total: 1250, Tax: -5}
	data, err := json.Marshal(original)
	if err != nil || string(data) != `{"total":"12.50","tax":"-0.05"}` {
		t.Fatalf("Marshal = %s, %v", data, err)
	}
	var back Invoice
	if err := json.Unmarshal(data, &back); err != nil || back != original {
		t.Fatalf("round trip = %+v, %v", back, err)
	}
}

func TestMoneySpellings(t *testing.T) {
	tests := map[string]Money{`"12.50"`: 1250, `"12.5"`: 1250, `"12"`: 1200, `"0.99"`: 99, `"-3.20"`: -320}
	for input, want := range tests {
		var got Money
		if err := json.Unmarshal([]byte(input), &got); err != nil || got != want {
			t.Errorf("%s = %d, %v; want %d", input, got, err, want)
		}
	}
}

func TestMoneyRejects(t *testing.T) {
	for _, input := range []string{`"1.234"`, `"abc"`, `12.5`, `"1."`, `""`, `null5`} {
		var got Money
		if err := json.Unmarshal([]byte(input), &got); err == nil {
			t.Errorf("%s should be rejected, got %d", input, got)
		}
	}
}
```

</details>

{{< quiz id="json1" q="What type does encoding/json use for a number when decoding into an interface value of type any?" options="float64|int|json.Number" answer="0" explain="Without UseNumber, every JSON number decoded into any is a float64. Large integers can lose precision, so decode IDs into typed fields." >}}

**Further reading**

- [Package encoding/json](https://pkg.go.dev/encoding/json)
- [Go Blog: JSON and Go](https://go.dev/blog/json)
- [RFC 8259: The JSON Data Interchange Format](https://www.rfc-editor.org/rfc/rfc8259)
