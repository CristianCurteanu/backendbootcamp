---
title: "Passwords and Secure Randomness"
linkTitle: "Passwords and Secure Randomness"
description: "Generate unguessable tokens with node:crypto, tell it apart from Math.random, and store passwords with salted scrypt hashes that are slow on purpose."
weight: 2
---

{{< part "concept" "Predictable versus unguessable" >}}

JavaScript has two kinds of randomness, and mixing them up is a security bug:
- **`Math.random()`** is fast and **predictable**: given a few outputs, the rest can be computed. Use it for animations and sampling, never for secrets.
- **`node:crypto`** reads the operating system's secure random source. Use **`randomBytes(n)`**, **`randomUUID()`** and **`randomInt(min, max)`** for tokens, IDs that must not be guessed, salts and keys.

**Tokens** (session IDs, reset links, API keys) need at least **128 bits** of randomness. Show the token to the user once. The server keeps only a **hash** of it, and compares the hash of what the client sends.

**Passwords** are different, because people choose short, guessable ones. The stored value must be **slow to compute**, and **unique per user**:
- A random **salt** per password, so equal passwords give different hashes and precomputed tables are useless.
- A **slow, memory-hard function**. Node.js includes **`scrypt`** in `node:crypto`. Argon2id and bcrypt are alternatives that need a package.
- **Parameters stored with the hash** (the cost and the salt), so you can raise the cost later and still verify old hashes.

Use the **asynchronous** `scrypt`, because the work runs on a thread-pool thread, and the synchronous version would block the event loop for tens of milliseconds per login.

A password is hashed with a random salt and a slow function, and verification repeats the work with the stored salt.

```mermaid
flowchart LR
  P["Password"] --> H["scrypt with random salt and cost"] --> S["Stored: algorithm, cost, salt, hash"]
  L["Login attempt"] --> V["scrypt with the stored salt and cost"] --> Q{"timingSafeEqual with stored hash?"}
  S --> V
  Q -->|yes| OK["Accept"]
  Q -->|no| NO["Reject"]
```

{{< part "code" "Tokens, scrypt hashing and verification" >}}

```js {output=auto}
import { randomBytes, randomUUID, randomInt, scrypt, timingSafeEqual, createHash } from "node:crypto";
import { promisify } from "node:util";

const scryptAsync = promisify(scrypt);

// Random values: right size, URL-safe encoding, different every time.
const token = randomBytes(32).toString("base64url");
console.log("token length:", token.length, "| two tokens differ:", token !== randomBytes(32).toString("base64url"));
console.log("randomUUID looks like a v4 UUID:", /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(randomUUID()));
const roll = randomInt(1, 7);                                        // 1 to 6, without modulo bias
console.log("secure die roll is within 1..6:", roll >= 1 && roll <= 6);

// The server stores only a hash of the token: a leaked table holds no usable tokens.
const sha256 = (value) => createHash("sha256").update(value).digest("hex");
const stored = sha256(token);
console.log("stored value is a 64 character hash:", stored.length === 64, "| matches the client's token:", sha256(token) === stored);

// Password hashing with scrypt. The format stores the parameters next to the hash.
const COST = { N: 2 ** 14, r: 8, p: 1 };
const KEY_LENGTH = 64;

async function hashPassword(password) {
  const salt = randomBytes(16);
  const key = await scryptAsync(password, salt, KEY_LENGTH, COST);
  return ["scrypt", COST.N, COST.r, COST.p, salt.toString("base64"), key.toString("base64")].join("$");
}

async function verifyPassword(password, stored) {
  const [name, N, r, p, saltText, keyText] = stored.split("$");
  if (name !== "scrypt") return false;
  const expected = Buffer.from(keyText, "base64");
  const key = await scryptAsync(password, Buffer.from(saltText, "base64"), expected.length, { N: Number(N), r: Number(r), p: Number(p) });
  return timingSafeEqual(key, expected);
}

const started = performance.now();
const first = await hashPassword("correct horse battery staple");
const elapsed = performance.now() - started;
const second = await hashPassword("correct horse battery staple");

console.log("stored format starts with the algorithm and cost:", first.split("$").slice(0, 4).join("$"));
console.log("same password, different stored values:", first !== second);
console.log("right password accepted:", await verifyPassword("correct horse battery staple", first));
console.log("wrong password rejected:", !(await verifyPassword("Correct horse battery staple", first)));
console.log("hashing is deliberately slow (more than 5 ms):", elapsed > 5);
```

```text {filename="Output"}
token length: 43 | two tokens differ: true
randomUUID looks like a v4 UUID: true
secure die roll is within 1..6: true
stored value is a 64 character hash: true | matches the client's token: true
stored format starts with the algorithm and cost: scrypt$16384$8$1
same password, different stored values: true
right password accepted: true
wrong password rejected: true
hashing is deliberately slow (more than 5 ms): true
```

Read the results:
- A 32-byte token encodes to 43 URL-safe characters, and two tokens never repeat in practice. `randomInt` gives a uniform number without the bias that `% 6` would add.
- The stored hash of the token is what the database keeps. The original token exists only in the user's hands.
- The stored password string carries the algorithm and the cost parameters. Hashing the same password twice produced different strings, because each call chose a new random salt.
- Verification re-runs `scrypt` with the stored salt and parameters, and compares in constant time. One hash costs real time on purpose, which is what slows down an attacker who has stolen the table.

{{< part "ops" "Passwords and tokens in production" >}}

- **Choose the cost from measurements.** Aim for roughly 100 ms per hash on your production hardware, and raise it as hardware improves. `scrypt` memory use is about `128 * N * r` bytes (16 MiB for the parameters above), so check how many logins can run at once. Re-hash a password at login when the stored parameters are weaker than the current ones.
- **Protect the login path.** Rate limit attempts per account and per IP, give the same message for a wrong user and a wrong password, and do the same amount of hashing for unknown users, so response time does not reveal which accounts exist.
- **Limit the password length** you accept (a few hundred characters). Hashing megabytes of input is a denial-of-service vector. Do not forbid spaces or symbols, and allow passphrases.
- **Prefer a proven identity provider or session library** to writing your own. If you write sessions: random IDs of 128 bits or more, stored hashed, with expiry and rotation after login, in cookies marked `HttpOnly`, `Secure` and `SameSite`.
- **Never use `Math.random` for security,** and never derive tokens from timestamps, counters or user IDs.
- **Password reset tokens** are random, short-lived, single-use, stored hashed, and invalidated when the password changes.
- **Consider a pepper:** a server-side secret mixed in with HMAC and kept outside the database. It helps when only the database leaks. Plan how you rotate it before you adopt it.
- **Do not log passwords or tokens,** not even on failure. The logging lesson shows how to redact.

{{< part "impact" "What you can do now" >}}

- Generate tokens, UUIDs and random integers with `node:crypto`, and know why `Math.random` is not allowed for secrets.
- Store tokens hashed and passwords with a salted, slow `scrypt` hash with parameters stored beside it.
- Verify passwords in constant time, without blocking the event loop.

{{< callout type="exercise" title="Exercise: An API key store" >}}
Write `createKeyStore()` with `issue(owner)` and `lookup(key)`. `issue` makes a key `bb_` plus 32 random bytes in base64url, stores **only the SHA-256 hash** of the key mapped to the owner, and returns the key once. `lookup` hashes the given key and returns the owner or `undefined`. Test that issued keys are unique and have the expected length, `lookup` works, an unknown key and a key with one character changed return `undefined`, and the plaintext key does not appear in the store's internal map (expose `size()` and `_entries()` for the test).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";

const hashKey = (key) => createHash("sha256").update(key).digest("hex");

function createKeyStore() {
  const owners = new Map();                                          // sha256(key) -> owner
  return {
    issue(owner) {
      const key = `bb_${randomBytes(32).toString("base64url")}`;
      owners.set(hashKey(key), owner);
      return key;
    },
    lookup(key) {
      return typeof key === "string" ? owners.get(hashKey(key)) : undefined;
    },
    size: () => owners.size,
    _entries: () => [...owners.entries()],
  };
}

const store = createKeyStore();
const first = store.issue("ada");
const second = store.issue("bob");

assert.notEqual(first, second);
assert.equal(first.length, 3 + 43);
assert.ok(first.startsWith("bb_"));
assert.equal(store.lookup(first), "ada");
assert.equal(store.lookup(second), "bob");
assert.equal(store.lookup("bb_unknown"), undefined);
assert.equal(store.lookup(undefined), undefined);

const lastCharacter = first.at(-1) === "A" ? "B" : "A";
assert.equal(store.lookup(first.slice(0, -1) + lastCharacter), undefined);

for (const [hash, owner] of store._entries()) {
  assert.ok(!hash.includes(first) && !owner.includes(first), "the plaintext key leaked");
  assert.match(hash, /^[0-9a-f]{64}$/);
}
assert.equal(store.size(), 2);
console.log("keys are random, stored only as hashes, and looked up by hash");
```

</details>

{{< quiz id="rand1" q="Which function must generate a password reset token?" options="crypto.randomBytes, because the token must be unguessable|Math.random, because it is faster|Date.now, because it is unique" answer="0" explain="Only node:crypto draws from the operating system's secure random source. Math.random output is predictable and timestamps are guessable." >}}

**Further reading**

- [Node.js documentation: crypto.scrypt](https://nodejs.org/api/crypto.html#cryptoscryptpassword-salt-keylen-options-callback)
- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [Node.js documentation: crypto.randomBytes](https://nodejs.org/api/crypto.html#cryptorandombytessize-callback)
