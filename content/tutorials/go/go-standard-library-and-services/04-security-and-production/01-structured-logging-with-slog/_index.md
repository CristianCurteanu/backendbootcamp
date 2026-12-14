---
title: "Structured Logging with log/slog"
linkTitle: "Structured Logging with log/slog"
description: "Log with key-value attributes using log/slog: levels, text and JSON handlers, groups, child loggers, context, redacting secrets, and request-scoped fields."
weight: 1
---

{{< part "concept" "Logs that machines can read" >}}

A line such as `user 42 failed to log in from 10.0.0.5` is easy for people and hard for tools. **Structured logging** records a message plus **key-value attributes**, so a log system can filter `user_id=42` or count `level=ERROR`. Since Go 1.21, the standard library has it: **`log/slog`**.

Parts of the API:
- **`slog.Logger`** with methods `Debug`, `Info`, `Warn`, `Error` that take a message and alternating keys and values: `logger.Info("login failed", "user_id", 42, "ip", ip)`. The `…Context` variants pass a `context.Context` to the handler.
- **`slog.Handler`** decides the output format and level: **`TextHandler`** (`key=value`) and **`JSONHandler`** (one JSON object per line). Third-party handlers plug in through the same interface.
- **`HandlerOptions`**: a minimum `Level` (can be changed at runtime with a `slog.LevelVar`), `AddSource`, and **`ReplaceAttr`** to rewrite or drop attributes, for example to redact secrets or to remove the time in tests.
- **`logger.With(...)`** returns a **child logger** that adds attributes to every line. **`slog.Group`** and `WithGroup` nest attributes (`http.method=GET`).
- **`slog.LogValuer`**: a type decides how it appears in logs, which is the safest way to keep secrets out.
- **`slog.SetDefault`** replaces the default logger, and also redirects the old `log` package.

Typed constructors (`slog.String`, `slog.Int`, `slog.Any`) avoid the "missing value" mistake of mismatched key-value pairs, and `go vet` checks the argument pairs.

{{< part "code" "Handlers, child loggers, groups and redaction" >}}

### Redaction and handler setup

A type that hides its value in logs, and a function that drops the time so output is stable.

```go {output=auto vet=false}
package main

import (
	"context"
	"errors"
	"log/slog"
	"os"
	"strings"
)

// Password never prints its value, wherever it ends up in a log line.
type Password string

func (Password) LogValue() slog.Value { return slog.StringValue("[REDACTED]") }

func noTime(groups []string, a slog.Attr) slog.Attr {
	if len(groups) == 0 && a.Key == slog.TimeKey {
		return slog.Attr{} // an empty Attr is dropped
	}
	return a
}

```

### Text and JSON handlers, child loggers

The same call logs in two formats, and With and Group add structure.

```go {cont=true}
func main() {
	text := slog.New(slog.NewTextHandler(os.Stdout, &slog.HandlerOptions{ReplaceAttr: noTime}))
	text.Info("server started", "port", 8080, "tls", false)
	text.Debug("this debug line is below the default level")
	text.Warn("disk almost full", slog.Int("percent", 91))
	text.Error("query failed", "err", errors.New("connection reset"), "attempt", 3)

	json := slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{ReplaceAttr: noTime}))
	json.Info("login", "user", "ada", "password", Password("hunter2"))

	// A child logger adds fixed attributes; a group nests the related ones.
	request := json.With("request_id", "req-42")
	request.Info("handled", slog.Group("http", slog.String("method", "GET"), slog.Int("status", 200)))
	request.WithGroup("db").Info("query", "rows", 12)

```

### Change the level at run time, and redact by key

This continues inside the function above. A LevelVar changes the level while the program runs, and ReplaceAttr hides values by key.

```go {cont=true}
	// The level can be changed while the program runs.
	var level slog.LevelVar
	level.Set(slog.LevelDebug)
	debugging := slog.New(slog.NewTextHandler(os.Stdout, &slog.HandlerOptions{Level: &level, ReplaceAttr: noTime}))
	debugging.Debug("visible now")
	level.Set(slog.LevelError)
	debugging.Info("hidden again")
	debugging.Error("still visible")

	// Redact by key with ReplaceAttr, for values that are plain strings.
	redacting := slog.New(slog.NewTextHandler(os.Stdout, &slog.HandlerOptions{ReplaceAttr: func(groups []string, a slog.Attr) slog.Attr {
		if strings.EqualFold(a.Key, "token") {
			return slog.String(a.Key, "[REDACTED]")
		}
		return noTime(groups, a)
	}}))
	redacting.Info("calling upstream", "url", "https://api.example.com", "token", "abc123")

```

### Skip expensive work, and catch bad arguments

This continues inside the function above. Enabled avoids building values for disabled levels, and an odd number of arguments is reported.

```go {cont=true}
	// Enabled lets code skip expensive work for disabled levels.
	if text.Enabled(context.Background(), slog.LevelDebug) {
		text.Debug("expensive dump")
	} else {
		text.Info("debug is off, so no expensive dump was built")
	}

	// A bad key-value list is reported, not hidden.
	text.Info("odd arguments", "orphan")
}
```

```text {filename="Output"}
level=INFO msg="server started" port=8080 tls=false
level=WARN msg="disk almost full" percent=91
level=ERROR msg="query failed" err="connection reset" attempt=3
{"level":"INFO","msg":"login","user":"ada","password":"[REDACTED]"}
{"level":"INFO","msg":"handled","request_id":"req-42","http":{"method":"GET","status":200}}
{"level":"INFO","msg":"query","request_id":"req-42","db":{"rows":12}}
level=DEBUG msg="visible now"
level=ERROR msg="still visible"
level=INFO msg="calling upstream" url=https://api.example.com token=[REDACTED]
level=INFO msg="debug is off, so no expensive dump was built"
level=INFO msg="odd arguments" !BADKEY=orphan
```

Read the results:
- The text handler wrote `key=value` pairs, and the `Debug` line was dropped because the default minimum level is `INFO`. The error is rendered with its message.
- The JSON handler wrote one object per line. The `Password` value was replaced through its `LogValue` method.
- `With` added `request_id` to the line, `Group` produced `http.method` and `http.status` in text and a nested object in JSON, and `WithGroup("db")` put the attributes after it under `db`.
- Changing the `LevelVar` at runtime changed what was printed, without rebuilding the logger.
- `ReplaceAttr` redacted a value by its key. The odd number of arguments became the attribute `!BADKEY=orphan`, which makes the mistake visible in the output.

{{< part "ops" "Logging in production" >}}

- **Log to standard output, as JSON,** and let the platform collect it (Docker, Kubernetes, systemd). Do not write log files and rotate them yourself unless you must.
- **Create the logger once in `main`, set the default, and pass it or derive child loggers,** for example one with `service` and `version` attributes, and one per request with `request_id`. Put the request logger in the request context to reach it from deep code.
- **Pick levels with intent.** `ERROR` means a human should look. `WARN` is unexpected but handled. `INFO` is the normal story, and `DEBUG` is off in production unless you are investigating.
- **Never log secrets or personal data.** Passwords, tokens, API keys, authorization headers, card numbers and full request bodies stay out. Use `LogValuer` types and `ReplaceAttr` as a safety net, but the first defense is not passing them at all.
- **Do not log and return the same error.** Log an error where you handle it, not at every layer it passes through, or one failure produces ten lines.
- **Keep attribute names stable,** such as `user_id`, `request_id`, `duration_ms`, so that queries and alerts keep working. Use `slog.Duration` or milliseconds consistently.
- **Mind the cost.** Logging on a hot path allocates. Use `Enabled` for expensive values, `LogAttrs` for fewer allocations, and sample noisy messages.
- **Keep the time in production logs** (the demos drop it to keep their output stable). Handlers add it by default, in the local time zone. Prefer UTC in servers.

{{< part "impact" "What you can do now" >}}

- Log with levels and key-value attributes in text or JSON, with a runtime-adjustable level.
- Build child loggers and groups, and carry request-scoped fields.
- Keep secrets out of logs with `LogValuer` and `ReplaceAttr`.

{{< callout type="exercise" title="Exercise: A request logger middleware" >}}
Write `Logging(logger *slog.Logger) func(http.Handler) http.Handler` that wraps a handler and logs one `INFO` line `request` per request with the attributes `method`, `path`, `status` and `bytes` (the response body size). Capture the status and size with a `ResponseWriter` wrapper that also has an `Unwrap` method. Handlers that never call `WriteHeader` count as `200`. Test with a JSON handler that writes to a `bytes.Buffer`: decode the log line and check each attribute for a handler that writes `hello` and for a handler that answers `404`. Remove the `time` attribute in the test so that you can compare values.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"bytes"
	"encoding/json"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"testing"
)

type recorder struct {
	http.ResponseWriter
	status int
	bytes  int
}

func (r *recorder) WriteHeader(code int) {
	r.status = code
	r.ResponseWriter.WriteHeader(code)
}

func (r *recorder) Write(p []byte) (int, error) {
	n, err := r.ResponseWriter.Write(p)
	r.bytes += n
	return n, err
}

func (r *recorder) Unwrap() http.ResponseWriter { return r.ResponseWriter }

func Logging(logger *slog.Logger) func(http.Handler) http.Handler {
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			rec := &recorder{ResponseWriter: w, status: http.StatusOK}
			next.ServeHTTP(rec, r)
			logger.Info("request",
				"method", r.Method,
				"path", r.URL.Path,
				"status", rec.status,
				"bytes", rec.bytes,
			)
		})
	}
}

func TestLogging(t *testing.T) {
	tests := []struct {
		name    string
		handler http.HandlerFunc
		status  float64
		bytes   float64
	}{
		{"implicit 200", func(w http.ResponseWriter, r *http.Request) { w.Write([]byte("hello")) }, 200, 5},
		{"explicit 404", func(w http.ResponseWriter, r *http.Request) { http.Error(w, "nope", 404) }, 404, 5},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			var buffer bytes.Buffer
			logger := slog.New(slog.NewJSONHandler(&buffer, &slog.HandlerOptions{
				ReplaceAttr: func(groups []string, a slog.Attr) slog.Attr {
					if len(groups) == 0 && a.Key == slog.TimeKey {
						return slog.Attr{}
					}
					return a
				},
			}))
			handler := Logging(logger)(tt.handler)
			handler.ServeHTTP(httptest.NewRecorder(), httptest.NewRequest("GET", "/x", nil))

			var line map[string]any
			if err := json.Unmarshal(buffer.Bytes(), &line); err != nil {
				t.Fatalf("log line %q is not JSON: %v", buffer.String(), err)
			}
			if line["msg"] != "request" || line["level"] != "INFO" || line["method"] != "GET" || line["path"] != "/x" {
				t.Errorf("unexpected line %v", line)
			}
			if line["status"] != tt.status || line["bytes"] != tt.bytes {
				t.Errorf("status/bytes = %v/%v, want %v/%v", line["status"], line["bytes"], tt.status, tt.bytes)
			}
		})
	}
}
```

</details>

{{< quiz id="slog1" q="Which slog feature keeps a password out of every log line, whatever code logs it?" options="A type that implements LogValue and returns a redacted value|Calling logger.Debug instead of logger.Info|Using the text handler instead of the JSON handler" answer="0" explain="A LogValuer decides how its own value is rendered, so the secret never reaches the handler. ReplaceAttr is a safety net by key, and not logging secrets at all is the first defense." >}}

**Further reading**

- [Package log/slog](https://pkg.go.dev/log/slog)
- [Go Blog: Structured Logging with slog](https://go.dev/blog/slog)
- [Go Blog: A Guide to Writing slog Handlers](https://github.com/golang/example/blob/master/slog-handler-guide/README.md)
