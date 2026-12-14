---
title: "Control Flow and Errors"
linkTitle: "Control Flow and Errors"
description: "Control a program with conditions and loops, and handle failure with exceptions, custom error classes, error causes and finally."
weight: 6
---

{{< part "concept" "Why failure needs a plan" >}}

Code does not run in a straight line. **Control flow** decides which lines run: `if`/`else`, `switch`, and loops (`for`, `for...of`, `while`). Programs also fail: a file is missing, a value is invalid, a service does not answer. A program that does not plan for failure crashes at a bad moment, or worse, carries on with wrong data.

JavaScript reports failure with **exceptions**. `throw` stops the current function, and the exception travels up the call stack until a `try`/`catch` handles it. If nothing handles it, the process crashes with the error printed.

Use these rules:
- **Throw `Error` objects**, never strings. An `Error` carries a **stack trace** that shows where it happened.
- **Create your own error classes** (`class ValidationError extends Error`) so that callers can tell failures apart with `instanceof`.
- **Keep the original** by passing `{ cause: originalError }` when you wrap an error, so that no information is lost.
- **Use `finally`** for cleanup that must happen on success and on failure.
- **Handle an error only where you can do something about it.** Otherwise let it travel up.

{{< part "code" "Conditions, loops and a custom error" >}}

### Conditions and loops

Ternaries, switch and the loops that Node.js programs use most.

```js {output=auto}
const grade = (score) => (score >= 90 ? "A" : score >= 75 ? "B" : "C");
console.log("conditions:", [95, 80, 10].map(grade).join(""));

const kind = (value) => {
  switch (typeof value) {
    case "number":
    case "bigint":
      return "numeric";
    case "string":
      return "text";
    default:
      return "other";
  }
};
console.log("switch:", [1, 2n, "x", null].map(kind).join(" "));

const items = ["a", "b", "c", "d"];
for (const [index, item] of items.entries()) {
  if (item === "b") continue;          // skip this one
  if (item === "d") break;             // stop the loop
  console.log("loop:", index, item);
}
console.log("the keys of an array are index text:", Object.keys(["x", "y"]), "| for...of gives the values instead");

```

### Custom errors and validation

A subclass of Error carries extra detail, and a validator throws it.

```js {cont=true}
class ValidationError extends Error {
  constructor(field, message, options) {
    super(message, options);
    this.name = "ValidationError";
    this.field = field;
  }
}

function parseAge(input) {
  const age = Number(input);
  if (!Number.isInteger(age) || age < 0) throw new ValidationError("age", `age must be a non-negative integer, got ${JSON.stringify(input)}`);
  return age;
}

for (const input of ["42", "-1", "x"]) {
  try {
    console.log("parsed:", parseAge(input));
  } catch (error) {
    if (error instanceof ValidationError) console.log(`${error.name} on ${error.field}: ${error.message}`);
    else throw error;                  // not ours: do not hide it
  }
}

```

### Rethrowing and cleanup

catch can inspect and rethrow, and finally runs whatever happens.

```js {cont=true}
function load(text) {
  try {
    return JSON.parse(text);
  } catch (error) {
    throw new Error("configuration is not valid JSON", { cause: error });
  }
}
try {
  load("{oops");
} catch (error) {
  console.log("wrapped:", error.message, "| cause:", error.cause.name);
}

function withCleanup() {
  const log = [];
  try {
    log.push("work");
    throw new Error("fail");
  } catch {
    log.push("catch");
  } finally {
    log.push("finally");
  }
  return log.join(" > ");
}
console.log("order:", withCleanup());

try {
  throw "a string";
} catch (error) {
  console.log("a thrown string has no stack:", typeof error, error instanceof Error);
}
```

```text {filename="Output"}
conditions: ABC
switch: numeric numeric text other
loop: 0 a
loop: 2 c
the keys of an array are index text: [ '0', '1' ] | for...of gives the values instead
parsed: 42
ValidationError on age: age must be a non-negative integer, got "-1"
ValidationError on age: age must be a non-negative integer, got "x"
wrapped: configuration is not valid JSON | cause: SyntaxError
order: work > catch > finally
a thrown string has no stack: string false
```

Read the results:
- The `ValidationError` carries a `field` and works with `instanceof`. The `catch` re-throws errors it does not recognise instead of hiding them.
- `{ cause }` keeps the original `SyntaxError` behind the friendlier message.
- `finally` ran after `catch`, and it also runs when a `return` or a throw leaves the block.

{{< part "ops" "Error handling that helps at 3 a.m." >}}

- **Do not swallow errors.** An empty `catch {}` hides the failure and makes the later symptom impossible to trace. At least log it, or re-throw.
- **Catch narrowly.** Put only the risky line in `try`, and check the error type. Re-throw what you do not understand.
- **Write messages for the person who reads the log.** Include the operation, the input (without secrets) and the reason: `failed to parse config /etc/app.json: Unexpected token`.
- **Separate operational errors from programmer errors.** A missing file or a timeout is expected, and you handle it. A `TypeError` from a bug means the program state is doubtful; log it, and let the process restart under a supervisor.
- **Use `error.code` for system errors.** Node.js errors have stable codes such as `ENOENT` and `ECONNREFUSED`. Check the `code`, not the message text.
- **Never send raw errors to users.** Stack traces reveal paths and library versions. Return a safe message and an identifier, and log the details on the server.
- **`finally` for resources.** Close files, release locks and end timers there. A `return` inside `finally` overrides the result, so avoid it.
- **Do not use exceptions for normal control flow.** A missing optional value is usually a return value of `null`, not a throw.
- **Preserve the cause.** Wrap with `{ cause }` as you cross layers, so that the log shows the whole chain.

| Symptom | Likely cause | First action |
|---|---|---|
| The program continues with wrong data | An error was swallowed | Remove the empty `catch`, log or re-throw |
| No stack trace in the log | A string or plain object was thrown | Throw `Error` objects |
| Checks on `error.message` break after an upgrade | The message text changed | Check `error.code` or the class |
| A secret appears in an error response | The raw error was returned | Return a safe message, log the details |

{{< part "impact" "What you can do now" >}}

- Use conditions, `switch` and loops, with `break` and `continue`.
- Define error classes, wrap errors with `cause`, and clean up with `finally`.
- Decide where an error should be handled and where it should travel on.

{{< callout type="exercise" title="Exercise: A validator with typed errors" >}}
Write `validateUser(input)` that returns `{ name, age }` or throws `ValidationError` (define the class, with a `field` property). `name` must be a non-empty string after trimming, and `age` must be an integer from 0 to 150. The error must name the field. Then write `tryValidate(input)` that returns `{ ok: true, value }` or `{ ok: false, field, message }`, and re-throws any error that is **not** a `ValidationError`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

class ValidationError extends Error {
  constructor(field, message) {
    super(message);
    this.name = "ValidationError";
    this.field = field;
  }
}

function validateUser(input) {
  const name = typeof input?.name === "string" ? input.name.trim() : "";
  if (name === "") throw new ValidationError("name", "name must be a non-empty string");
  const age = input.age;
  if (!Number.isInteger(age) || age < 0 || age > 150) throw new ValidationError("age", "age must be an integer from 0 to 150");
  return { name, age };
}

function tryValidate(input) {
  try {
    return { ok: true, value: validateUser(input) };
  } catch (error) {
    if (error instanceof ValidationError) return { ok: false, field: error.field, message: error.message };
    throw error;
  }
}

assert.deepEqual(tryValidate({ name: " Ada ", age: 36 }), { ok: true, value: { name: "Ada", age: 36 } });
assert.equal(tryValidate({ name: "  ", age: 3 }).field, "name");
assert.equal(tryValidate({ name: "Bo", age: 200 }).field, "age");
assert.equal(tryValidate({ name: "Bo", age: "7" }).ok, false);
assert.equal(tryValidate(null).field, "name");
assert.throws(() => tryValidate({ get name() { throw new RangeError("boom"); } }), RangeError);
console.log(tryValidate({ name: "Cy", age: -1 }));
```

</details>

{{< quiz id="err1" q="Why pass { cause: error } when you wrap an error?" options="It keeps the original error for debugging|It hides the original error|It makes the program faster" answer="0" explain="The cause property links the new error to the original one, so the full chain appears in logs." >}}

**Further reading**

- [MDN: Control flow and error handling](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Control_flow_and_error_handling)
- [MDN: Error](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Error)
- [Node.js documentation: Errors](https://nodejs.org/api/errors.html)
