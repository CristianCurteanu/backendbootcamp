---
title: "Configuration with Flags and Environment Variables"
linkTitle: "Configuration with Flags and Environment Variables"
description: "Configure Go services from flags and environment variables with the flag package: precedence, validation, defaults, durations, and keeping secrets out of code."
weight: 2
---

{{< part "concept" "Configuration is input, validated like input" >}}

A service runs in several places (laptop, CI, staging, production) and must behave differently in each **without a rebuild**. The twelve-factor approach keeps configuration out of the code and in the **environment**. In Go you will mostly use two sources:

- **Environment variables** (`os.Getenv`, `os.LookupEnv`): the usual way containers and orchestrators pass settings and **secrets**. `LookupEnv` tells *unset* from *empty*, which `Getenv` cannot.
- **Command-line flags** (the `flag` package): good for tools and for overriding a default in a one-off run. `flag.Duration`, `flag.Int`, `flag.Bool` and `flag.String` parse and validate types for you, and `-h` prints usage.

A reliable pattern:
1. A single **`Config` struct** with every setting.
2. A function `Load(args []string, getenv func(string) string) (Config, error)` that takes the arguments and the environment **as parameters**, so tests do not touch the real process state.
3. **Precedence**: flag, then environment variable, then built-in default.
4. **Validate once at startup** and fail fast with a clear message and a non-zero exit code. A server that starts with a bad config and fails an hour later is worse than one that refuses to start.
5. **Secrets come from the environment or a mounted file, never from flags** (flags show up in `ps` output and shell history) **and never from the repository.**

Use **`flag.NewFlagSet`** instead of the global `flag.CommandLine`, so the function is testable and can be called several times.

{{< part "code" "A testable Config loader" >}}

### The Config type, printed safely

One struct holds every setting, and its String method hides the secret.

```go {output=auto}
package main

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"strconv"
	"time"
)

type Config struct {
	Addr         string
	LogLevel     string
	ReadTimeout  time.Duration
	MaxBodyBytes int64
	Debug        bool
	DatabaseURL  string // a secret: environment only
}

func (c Config) String() string { // never print secrets
	return fmt.Sprintf("addr=%s level=%s read=%s body=%d debug=%t db=%s",
		c.Addr, c.LogLevel, c.ReadTimeout, c.MaxBodyBytes, c.Debug, mask(c.DatabaseURL))
}

func mask(s string) string {
	if s == "" {
		return "(unset)"
	}
	return "[REDACTED]"
}

```

### Defaults and environment variables

Load starts from defaults, then applies each environment variable, collecting parse errors.

```go {cont=true}
func Load(args []string, getenv func(string) string) (Config, error) {
	// Defaults, then the environment.
	cfg := Config{Addr: ":8080", LogLevel: "info", ReadTimeout: 5 * time.Second, MaxBodyBytes: 1 << 20}
	var errs []error
	if v := getenv("APP_ADDR"); v != "" {
		cfg.Addr = v
	}
	if v := getenv("APP_LOG_LEVEL"); v != "" {
		cfg.LogLevel = v
	}
	if v := getenv("APP_READ_TIMEOUT"); v != "" {
		d, err := time.ParseDuration(v)
		if err != nil {
			errs = append(errs, fmt.Errorf("APP_READ_TIMEOUT: %w", err))
		} else {
			cfg.ReadTimeout = d
		}
	}
	if v := getenv("APP_MAX_BODY_BYTES"); v != "" {
		n, err := strconv.ParseInt(v, 10, 64)
		if err != nil {
			errs = append(errs, fmt.Errorf("APP_MAX_BODY_BYTES: %w", err))
		} else {
			cfg.MaxBodyBytes = n
		}
	}
	if v := getenv("APP_DEBUG"); v != "" {
		b, err := strconv.ParseBool(v)
		if err != nil {
			errs = append(errs, fmt.Errorf("APP_DEBUG: %w", err))
		} else {
			cfg.Debug = b
		}
	}
	cfg.DatabaseURL = getenv("APP_DATABASE_URL")

```

### Flags override the environment

This continues inside the function above. A FlagSet uses the current values as defaults, so a flag wins.

```go {cont=true}
	// Flags override the environment. The current values become the defaults.
	fs := flag.NewFlagSet("app", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	fs.StringVar(&cfg.Addr, "addr", cfg.Addr, "listen address")
	fs.StringVar(&cfg.LogLevel, "log-level", cfg.LogLevel, "debug, info, warn or error")
	fs.DurationVar(&cfg.ReadTimeout, "read-timeout", cfg.ReadTimeout, "request read timeout")
	fs.Int64Var(&cfg.MaxBodyBytes, "max-body", cfg.MaxBodyBytes, "maximum request body in bytes")
	fs.BoolVar(&cfg.Debug, "debug", cfg.Debug, "enable debug mode")
	if err := fs.Parse(args); err != nil {
		return Config{}, err
	}
	if fs.NArg() > 0 {
		errs = append(errs, fmt.Errorf("unexpected arguments: %v", fs.Args()))
	}

```

### Validate and report every problem

This continues inside the function above. After parsing, the checks run and all problems are returned together.

```go {cont=true}
	// Validate everything and report every problem at once.
	switch cfg.LogLevel {
	case "debug", "info", "warn", "error":
	default:
		errs = append(errs, fmt.Errorf("log level %q is not one of debug, info, warn, error", cfg.LogLevel))
	}
	if cfg.ReadTimeout <= 0 {
		errs = append(errs, errors.New("read timeout must be positive"))
	}
	if cfg.MaxBodyBytes < 1 {
		errs = append(errs, errors.New("max body must be at least 1 byte"))
	}
	if len(errs) > 0 {
		return Config{}, errors.Join(errs...)
	}
	return cfg, nil
}

```

### Try it

Six calls show defaults, environment, precedence, bad values, an unknown flag and extra arguments.

```go {cont=true}
func env(values map[string]string) func(string) string {
	return func(key string) string { return values[key] }
}

func main() {
	show := func(name string, args []string, vars map[string]string) {
		cfg, err := Load(args, env(vars))
		if err != nil {
			fmt.Printf("%s: error:\n%v\n", name, err)
			return
		}
		fmt.Printf("%s: %s\n", name, cfg)
	}

	show("defaults", nil, nil)
	show("environment", nil, map[string]string{
		"APP_ADDR": ":9000", "APP_READ_TIMEOUT": "30s", "APP_DEBUG": "true", "APP_DATABASE_URL": "postgres://user:pw@db/app",
	})
	show("flag beats env", []string{"-addr", ":7000", "-read-timeout=1m"}, map[string]string{"APP_ADDR": ":9000", "APP_READ_TIMEOUT": "30s"})
	show("bad values", []string{"-log-level", "loud"}, map[string]string{"APP_READ_TIMEOUT": "soon", "APP_MAX_BODY_BYTES": "lots"})
	show("unknown flag", []string{"-nope"}, nil)
	show("extra arguments", []string{"-debug", "serve"}, nil)
}
```

```text {filename="Output"}
defaults: addr=:8080 level=info read=5s body=1048576 debug=false db=(unset)
environment: addr=:9000 level=info read=30s body=1048576 debug=true db=[REDACTED]
flag beats env: addr=:7000 level=info read=1m0s body=1048576 debug=false db=(unset)
bad values: error:
APP_READ_TIMEOUT: time: invalid duration "soon"
APP_MAX_BODY_BYTES: strconv.ParseInt: parsing "lots": invalid syntax
log level "loud" is not one of debug, info, warn, error
unknown flag: error:
flag provided but not defined: -nope
extra arguments: error:
unexpected arguments: [serve]
```

Read the results:
- With nothing set, the defaults apply. With variables set, they replace the defaults, and the database URL appears only as `[REDACTED]` because `Config.String` masks it.
- A flag beats the environment variable for the same setting. This works because the environment values are the **defaults** that the flag set was created with.
- The invalid values produced **one error with every problem**, built with `errors.Join`, so you can fix the configuration in one go.
- Unknown flags and leftover arguments are reported, and `flag.ContinueOnError` returns the error instead of calling `os.Exit`, which is what makes the function testable.

{{< part "ops" "Configuration in production" >}}

- **Fail fast, with a clear message and a non-zero exit.** In `main`, print the error to standard error and `os.Exit(2)` (the conventional code for usage errors).
- **Never print the secret configuration.** Give the struct a `String` or `LogValue` that redacts, as the demo does, and log the effective configuration at startup.
- **Prefer a mounted file for the most sensitive secrets** (`/run/secrets/...`, supported by Docker and Kubernetes). Environment variables leak through crash dumps, `/proc/<pid>/environ` for the same user, child processes and debug endpoints.
- **Do not put defaults for secrets in code.** A forgotten production password that defaults to `changeme` will eventually be used.
- **Use durations with units** (`30s`, `5m`) and not bare numbers, so nobody has to guess whether a timeout is in seconds or milliseconds.
- **Name variables with a prefix** (`APP_`) to avoid clashes, and document them in the README or in `-h`.
- **Keep configuration separate from code paths.** Pass the `Config` (or the part a component needs) into constructors. Do not read `os.Getenv` deep inside the code, where tests cannot control it. In tests, `t.Setenv` sets a variable and restores it afterwards.
- **For richer needs** (files, nested structures, live reload), third-party packages exist (for example `envconfig`, `viper` or `koanf`). The standard library is enough for most services.

{{< part "impact" "What you can do now" >}}

- Load configuration from defaults, environment variables and flags with a clear precedence.
- Validate it once at startup, report all problems together, and fail fast.
- Keep secrets out of flags, logs and source code, and write a loader that tests can drive.

{{< callout type="exercise" title="Exercise: Config with a secret file" >}}
Extend the idea: write `LoadSecret(getenv func(string) string, readFile func(string) ([]byte, error), name string) (string, error)` that returns the secret for `name` as follows: if `name_FILE` is set, read that file and trim trailing whitespace and newlines; otherwise use the variable `name`; if both are set it is an **error** (ambiguous); if neither is set it is an error that names the variable. Test all four cases and a failing `readFile` (the error must wrap the underlying one).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"errors"
	"fmt"
	"strings"
	"testing"
)

func LoadSecret(getenv func(string) string, readFile func(string) ([]byte, error), name string) (string, error) {
	direct := getenv(name)
	path := getenv(name + "_FILE")
	switch {
	case direct != "" && path != "":
		return "", fmt.Errorf("both %s and %s_FILE are set, use only one", name, name)
	case path != "":
		data, err := readFile(path)
		if err != nil {
			return "", fmt.Errorf("reading %s_FILE: %w", name, err)
		}
		return strings.TrimRight(string(data), " \t\r\n"), nil
	case direct != "":
		return direct, nil
	default:
		return "", fmt.Errorf("%s (or %s_FILE) is not set", name, name)
	}
}

func TestLoadSecret(t *testing.T) {
	env := func(values map[string]string) func(string) string {
		return func(key string) string { return values[key] }
	}
	files := func(path string) ([]byte, error) {
		if path == "/run/secrets/db" {
			return []byte("s3cret\n"), nil
		}
		return nil, errors.New("no such file")
	}

	if got, err := LoadSecret(env(map[string]string{"DB": "direct"}), files, "DB"); err != nil || got != "direct" {
		t.Errorf("direct: %q, %v", got, err)
	}
	if got, err := LoadSecret(env(map[string]string{"DB_FILE": "/run/secrets/db"}), files, "DB"); err != nil || got != "s3cret" {
		t.Errorf("file: %q, %v", got, err)
	}
	if _, err := LoadSecret(env(map[string]string{"DB": "x", "DB_FILE": "/run/secrets/db"}), files, "DB"); err == nil {
		t.Error("both set: want an error")
	}
	if _, err := LoadSecret(env(nil), files, "DB"); err == nil || !strings.Contains(err.Error(), "DB") {
		t.Errorf("neither set: %v, want an error naming DB", err)
	}
	underlying := errors.New("boom")
	failing := func(string) ([]byte, error) { return nil, underlying }
	if _, err := LoadSecret(env(map[string]string{"DB_FILE": "/missing"}), failing, "DB"); !errors.Is(err, underlying) {
		t.Errorf("read failure: %v, want it to wrap the underlying error", err)
	}
}
```

</details>

{{< quiz id="cfg1" q="Why should secrets not be passed as command-line flags?" options="Flags are visible in process listings and shell history|Flags cannot hold strings|The flag package encrypts them incorrectly" answer="0" explain="Command lines are readable by other users through the process list and are stored in shell history. Use environment variables or mounted secret files instead." >}}

**Further reading**

- [The Twelve-Factor App: Config](https://12factor.net/config)
- [Package flag](https://pkg.go.dev/flag)
- [Package os: Getenv and LookupEnv](https://pkg.go.dev/os#LookupEnv)
