---
title: "Configuration and Secrets"
linkTitle: "Configuration and Secrets"
description: "Configure Node.js services from defaults, environment variables and flags with util.parseArgs and --env-file, validate at startup, and keep secrets out of logs."
weight: 3
---

{{< part "concept" "Configuration is input, validated like input" >}}

A service runs in several places (laptop, CI, staging, production) and must behave differently in each **without a code change**. The twelve-factor approach keeps configuration in the **environment**. In Node.js:
- **`process.env`** holds the environment variables. Every value is a **string** (or `undefined`), so `"false"` is truthy, and numbers need parsing.
- **`--env-file=.env`** (Node.js 20.6 and later) loads a file of `KEY=value` lines into `process.env` before your code runs, which is handy for local development. Real environment variables win over the file only if you list the file first. In Node.js 22 you can repeat the flag, and later files override earlier ones.
- **`util.parseArgs`** parses command-line flags without a package, with types, defaults and short options.

A reliable pattern:
1. One **`loadConfig(argv, env)`** function that takes the arguments and the environment **as parameters**, so tests do not touch the real process.
2. **Precedence**: flag, then environment variable, then default.
3. **Validate everything once at startup**, report all problems together, and exit with a non-zero code. A service that starts with a bad configuration and fails an hour later is worse than one that refuses to start.
4. **Secrets come from the environment or a mounted file, not from flags** (flags appear in `ps` output and shell history) **and never from the repository.**
5. **Freeze** the result (`Object.freeze`), so no part of the program changes it by accident.

{{< part "code" "A testable loader with flags, environment and validation" >}}

### The loader

loadConfig merges flags, environment and defaults, and validates everything.

```js {output=auto}
import { parseArgs } from "node:util";
import { spawnSync } from "node:child_process";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

class ConfigError extends Error {
  constructor(problems) {
    super(`invalid configuration:\n- ${problems.join("\n- ")}`);
    this.problems = problems;
  }
}

function loadConfig(argv, env) {
  const problems = [];
  const { values, positionals } = parseArgs({
    args: argv,
    allowPositionals: true,
    options: {
      port: { type: "string" },
      "log-level": { type: "string" },
      debug: { type: "boolean" },
    },
  });
  if (positionals.length > 0) problems.push(`unexpected arguments: ${positionals.join(" ")}`);

  const port = Number(values.port ?? env.APP_PORT ?? "8080");
  if (!Number.isInteger(port) || port < 0 || port > 65535) problems.push(`port must be an integer from 0 to 65535, got ${values.port ?? env.APP_PORT}`);

  const logLevel = values["log-level"] ?? env.APP_LOG_LEVEL ?? "info";
  if (!["debug", "info", "warn", "error"].includes(logLevel)) problems.push(`log level must be debug, info, warn or error, got ${logLevel}`);

  const rawDebug = env.APP_DEBUG ?? "false";                         // environment values are strings
  if (!["true", "false"].includes(rawDebug)) problems.push(`APP_DEBUG must be true or false, got ${rawDebug}`);
  const debug = values.debug ?? rawDebug === "true";

  const databaseUrl = env.APP_DATABASE_URL;                          // a secret: environment only
  if (!databaseUrl) problems.push("APP_DATABASE_URL is required");

  if (problems.length > 0) throw new ConfigError(problems);

  return Object.freeze({
    port, logLevel, debug, databaseUrl,
    toJSON() { return { port, logLevel, debug, databaseUrl: "[REDACTED]" }; },   // never print the secret
  });
}

```

### Try it

Five calls show defaults, environment, precedence, bad values and extra arguments.

```js {cont=true}
const env = { APP_DATABASE_URL: "postgres://user:pw@db/app" };

const show = (label, argv, vars) => {
  try {
    console.log(`${label}:`, JSON.stringify(loadConfig(argv, vars)));
  } catch (error) {
    console.log(`${label}: ${error.message}`);
  }
};

show("defaults", [], env);
show("environment", [], { ...env, APP_PORT: "9000", APP_DEBUG: "true" });
show("flag beats env", ["--port", "7000", "--log-level=warn"], { ...env, APP_PORT: "9000" });
show("bad values", ["--log-level", "loud"], { APP_PORT: "lots", APP_DEBUG: "yes" });
show("extra arguments", ["serve"], env);

// The string "false" is truthy: a classic bug that parsing avoids.
console.log('Boolean("false") is', Boolean("false"), "| parsed value is", loadConfig([], { ...env, APP_DEBUG: "false" }).debug);

```

### Load an env file

A child process started with --env-file reads values from a file.

```js {cont=true}
// --env-file loads KEY=value lines into process.env before the program starts.
const directory = await mkdtemp(join(tmpdir(), "env-"));
const envFile = join(directory, ".env");
await writeFile(envFile, "# local settings\nGREETING=hello from the file\nQUOTED=\"two words\"\n");
const child = spawnSync(process.execPath, [`--env-file=${envFile}`, "-e", "console.log(process.env.GREETING + ' | ' + process.env.QUOTED)"], { encoding: "utf8", env: { PATH: process.env.PATH } });
console.log("child process saw:", child.stdout.trim());
await rm(directory, { recursive: true });
```

```text {filename="Output"}
defaults: {"port":8080,"logLevel":"info","debug":false,"databaseUrl":"[REDACTED]"}
environment: {"port":9000,"logLevel":"info","debug":true,"databaseUrl":"[REDACTED]"}
flag beats env: {"port":7000,"logLevel":"warn","debug":false,"databaseUrl":"[REDACTED]"}
bad values: invalid configuration:
- port must be an integer from 0 to 65535, got lots
- log level must be debug, info, warn or error, got loud
- APP_DEBUG must be true or false, got yes
- APP_DATABASE_URL is required
extra arguments: invalid configuration:
- unexpected arguments: serve
Boolean("false") is true | parsed value is false
child process saw: hello from the file | two words
```

Read the results:
- With only the secret set, every other setting takes its default. Environment values replace defaults, and a flag overrides an environment variable.
- The bad configuration produced **one error with every problem**, so you can fix everything in one go. Unknown positional arguments are reported too.
- `JSON.stringify` of the config shows `[REDACTED]` for the database URL because of the `toJSON` method, so logging the configuration cannot leak it.
- `Boolean("false")` is `true`, and the loader's explicit parsing avoids that.
- The child process started with `--env-file` read the variables from the file, including the quoted value.

{{< part "ops" "Configuration in production" >}}

- **Fail fast, with a clear message and a non-zero exit code.** In `main`, catch the error, print it to standard error, and `process.exit(1)` (or set `process.exitCode`, and let the process end naturally).
- **Do not commit `.env` files.** Add `.env` to `.gitignore`, and commit a `.env.example` with fake values and comments. In production, inject real variables through the platform, not a file inside the image.
- **Prefer mounted secret files for the most sensitive values** (`/run/secrets/...` in Docker and Kubernetes). Environment variables leak through crash reports, `/proc/<pid>/environ`, child processes (as in the demo, where we passed a minimal environment on purpose) and debug endpoints.
- **Pass only the environment a child process needs** (`spawn(..., { env })`). The default is to inherit all of it, including your secrets.
- **Give secrets no defaults in code.** A forgotten production password that defaults to `changeme` will eventually be used.
- **Name variables with a prefix** (`APP_`) to avoid clashes, and document every variable and its default in the README.
- **Use units or clear names for numbers:** `APP_READ_TIMEOUT_MS`, not `APP_READ_TIMEOUT`.
- **Do not read `process.env` throughout the code.** Load and validate once, then pass the frozen config to the parts that need it. Tests then control it directly.
- **For richer needs** (schemas, nested files, live reload), packages such as `zod` for validation help, but the standard library covers most services.

{{< part "impact" "What you can do now" >}}

- Load configuration from defaults, environment variables, an env file and flags with a clear precedence.
- Validate it once, report every problem together, and fail fast.
- Keep secrets out of flags, logs, child processes and source control.

{{< callout type="exercise" title="Exercise: Secrets from files" >}}
Write `readSecret(name, env, readFile)` that returns the secret as follows: if `${name}_FILE` is set, read that file with `readFile(path)` (a function returning a string, possibly asynchronous) and trim trailing whitespace and newlines; otherwise use `env[name]`; if both are set throw an error (ambiguous); if neither is set throw an error that names the variable. Errors from `readFile` must be wrapped, with the original in `cause`. Test all four cases and the wrapping.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

async function readSecret(name, env, readFile) {
  const direct = env[name];
  const path = env[`${name}_FILE`];
  if (direct && path) throw new Error(`both ${name} and ${name}_FILE are set, use only one`);
  if (path) {
    try {
      return (await readFile(path)).trimEnd();
    } catch (error) {
      throw new Error(`reading ${name}_FILE failed`, { cause: error });
    }
  }
  if (direct) return direct;
  throw new Error(`${name} (or ${name}_FILE) is not set`);
}

const files = async (path) => {
  if (path === "/run/secrets/db") return "s3cret\n";
  throw new Error("no such file");
};

assert.equal(await readSecret("DB", { DB: "direct" }, files), "direct");
assert.equal(await readSecret("DB", { DB_FILE: "/run/secrets/db" }, files), "s3cret");
await assert.rejects(readSecret("DB", { DB: "x", DB_FILE: "/run/secrets/db" }, files), /both DB and DB_FILE/);
await assert.rejects(readSecret("DB", {}, files), /DB \(or DB_FILE\) is not set/);

const underlying = new Error("boom");
await assert.rejects(
  readSecret("DB", { DB_FILE: "/missing" }, async () => { throw underlying; }),
  (error) => error.cause === underlying && /DB_FILE/.test(error.message),
);
console.log("secrets come from a file or the environment, never both, and errors keep their cause");
```

</details>

{{< quiz id="cfg1" q="Why is Boolean(process.env.APP_DEBUG) wrong for reading a flag?" options="Every environment value is a string, and the text false is still a truthy string|process.env is always empty|Boolean cannot convert strings" answer="0" explain="Environment variables are strings. Any non-empty string, including the text false, is truthy, so compare against the expected text explicitly." >}}

**Further reading**

- [Node.js documentation: util.parseArgs](https://nodejs.org/api/util.html#utilparseargsconfig)
- [Node.js documentation: Environment variables and --env-file](https://nodejs.org/api/environment_variables.html)
- [The Twelve-Factor App: Config](https://12factor.net/config)
