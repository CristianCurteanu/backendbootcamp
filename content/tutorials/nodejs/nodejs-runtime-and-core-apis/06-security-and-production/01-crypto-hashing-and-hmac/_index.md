---
title: "Hashing, HMAC and Constant-Time Comparison"
linkTitle: "Hashing, HMAC and Constant-Time Comparison"
description: "Use node:crypto for SHA-256 hashing, HMAC signatures and timingSafeEqual, and sign and verify webhook payloads and expiring tokens without common mistakes."
weight: 1
---

{{< part "concept" "Three tools that are often confused" >}}

- **A hash** (`createHash("sha256")`) turns any data into a fixed-size fingerprint. It checks **integrity**: did these bytes change? Anyone can compute it, so a hash alone does **not** prove who produced the data.
- **An HMAC** (`createHmac("sha256", key)`) is a hash **mixed with a secret key**. Only holders of the key can produce a valid tag, so it proves **integrity and authenticity**. Webhook signatures (GitHub, Stripe) work this way.
- **Constant-time comparison** (`crypto.timingSafeEqual`) compares two secrets without leaking, through timing, how many leading bytes matched. A normal `===` can return faster on an early mismatch, which an attacker may measure.

What these are **not**:
- **Not encryption.** A hash cannot be reversed to read the data, and an HMAC does not hide the message. For confidentiality use an authenticated cipher (AES-256-GCM through `createCipheriv`) with a fresh random nonce, or a reviewed library.
- **Not for passwords.** `sha256(password)` is **too fast**. An attacker who steals the database can try billions of guesses per second. Passwords need a slow, salted function. The next lesson covers it.
- **MD5 and SHA-1 are broken for security.** Use SHA-256 or stronger. Keep them only for non-security checksums, such as cache keys.

A `Hash` object is a **stream**, so you can hash a file without loading it into memory: pipe the file into it.

The sender signs the body with a shared key, and the receiver recomputes the signature and compares in constant time.

```mermaid
sequenceDiagram
  participant S as Sender
  participant R as Receiver
  S->>S: sig = HMAC-SHA256(key, body)
  S->>R: body and sig
  R->>R: expected = HMAC-SHA256(key, body)
  R->>R: timingSafeEqual(sig, expected)
  R-->>S: 200 accepted, or 401 rejected
```

{{< part "code" "Hash a stream, sign a payload, verify safely" >}}

```js {output=auto}
import { createHash, createHmac, timingSafeEqual } from "node:crypto";
import { createReadStream } from "node:fs";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pipeline } from "node:stream/promises";

const sha256 = (data) => createHash("sha256").update(data).digest("hex");

// A hash is deterministic, has a fixed size, and changes completely with one character.
console.log('sha256("hello") =', sha256("hello"));
console.log('sha256("hellp") =', sha256("hellp"));
console.log("empty input is hashed too:", sha256("").slice(0, 8) + "...");
console.log("digest length in hex characters:", sha256("any amount of data").length);

// Hash a file as a stream, so memory use does not depend on the file size.
const directory = await mkdtemp(join(tmpdir(), "hash-"));
const file = join(directory, "data.txt");
await writeFile(file, "hello");
const hash = createHash("sha256");
await pipeline(createReadStream(file), hash);
console.log("streamed file digest equals the hash of its content:", hash.digest("hex") === sha256("hello"));
await rm(directory, { recursive: true });

// HMAC: a keyed hash, as used to sign webhook payloads.
const sign = (key, message) => createHmac("sha256", key).update(message).digest("hex");

function verify(key, message, signatureHex) {
  if (!/^[0-9a-f]{64}$/.test(signatureHex)) return false;            // wrong shape: reject before comparing
  const expected = Buffer.from(sign(key, message), "hex");
  const given = Buffer.from(signatureHex, "hex");
  return timingSafeEqual(expected, given);                           // both buffers have 32 bytes here
}

const key = "shared-secret";
const body = '{"event":"paid","amount":4200}';
const signature = sign(key, body);
console.log("signature:", signature);
console.log("valid signature accepted:  ", verify(key, body, signature));
console.log("changed body rejected:     ", !verify(key, '{"event":"paid","amount":9999}', signature));
console.log("wrong key rejected:        ", !verify("other-key", body, signature));
console.log("garbage signature rejected:", !verify(key, body, "not-hex"));

// timingSafeEqual requires buffers of the same length, and throws otherwise.
try {
  timingSafeEqual(Buffer.from("short"), Buffer.from("longer value"));
} catch (error) {
  console.log("different lengths throw:", error.code);
}
```

```text {filename="Output"}
sha256("hello") = 2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824
sha256("hellp") = fdd7585e08c4e2afd71dcabdb4636c89d557a3f42db9e2040c8bbd1708aa4ce7
empty input is hashed too: e3b0c442...
digest length in hex characters: 64
streamed file digest equals the hash of its content: true
signature: 28cf2f25b444b011e596a01edd1923a30abdfd91b1af0a6cb28d844daf59a22a
valid signature accepted:   true
changed body rejected:      true
wrong key rejected:         true
garbage signature rejected: true
different lengths throw: ERR_CRYPTO_TIMING_SAFE_EQUAL_LENGTH
```

Read the results:
- The two hashes share nothing visible although the inputs differ by one letter. The same input always gives the same digest, which is why a plain hash is wrong for passwords.
- Hashing through a stream gave the same digest as hashing the whole string, with constant memory.
- The HMAC accepted only the exact body with the exact key. A different body, a different key and a malformed signature were rejected.
- `timingSafeEqual` **throws** when the buffers differ in length. That is why `verify` first checks the shape of the signature (64 hex characters) and only then compares.

{{< part "ops" "Applying it safely" >}}

- **Verify against the raw body.** Compute the HMAC over the **exact bytes received**. If a framework parses the JSON first and you serialize it again, whitespace or key order can change and the signature will not match. Keep the raw `Buffer` for verification.
- **Defend against replay.** A valid signed request can be sent again by an attacker. Sign a **timestamp** together with the payload, reject old ones (for example older than five minutes), and keep processed IDs when the operation is not idempotent.
- **Never compare MACs or tokens with `===`.** Use `timingSafeEqual` on equal-length buffers. A trick that hides the length is to compare HMACs of both values instead of the raw values.
- **Use long random keys** (32 bytes or more from `randomBytes`), keep them in the environment or a secret store, and plan **rotation**: accept the old and the new key for a while.
- **Do not invent a token format.** Random session tokens that you store hashed on the server are simpler and safer than home-made signed strings. If you need signed claims, use an established format such as JWT through a maintained library, and fix the accepted algorithm on the server.
- **Store high-entropy secrets as hashes.** An API key can be stored as `sha256(key)`, so a database leak reveals no usable keys. This is fine for **random** keys and wrong for human passwords.
- **Add a domain-separation prefix** when one key signs several kinds of messages (`"password-reset|..."`), so that a signature for one purpose cannot be replayed for another.
- **Do not roll your own cryptography.** `node:crypto` wraps OpenSSL. Prefer high-level, misuse-resistant constructions to assembling primitives.

{{< part "impact" "What you can do now" >}}

- Choose between a hash, an HMAC and encryption for a given problem.
- Hash streams, sign payloads with HMAC-SHA256, and compare secrets with `timingSafeEqual`.
- Avoid the classic mistakes: fast hashes for passwords, `===` on secrets, and signatures without replay protection.

{{< callout type="exercise" title="Exercise: A signed, expiring token" >}}
Write `sign(key, userId, expiresAtMs)` returning `userId.expiry.hexMac` and `verify(key, token, nowMs)` returning the user ID. The MAC covers a version prefix, the user ID and the expiry (HMAC-SHA256), and is compared with `timingSafeEqual`. Throw errors with `code` set to `"MALFORMED"`, `"BAD_SIGNATURE"` or `"EXPIRED"`. Reject user IDs that contain a `.` when signing. Test: a valid token; a changed user ID; a changed expiry; expiry exactly at `now` (expired); a wrong key; and several malformed strings.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { createHmac, timingSafeEqual } from "node:crypto";

class TokenError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}

const mac = (key, userId, expiry) =>
  createHmac("sha256", key).update(`token-v1|${userId}|${expiry}`).digest();

function sign(key, userId, expiresAtMs) {
  if (userId.includes(".")) throw new TypeError("user id must not contain a dot");
  return `${userId}.${expiresAtMs}.${mac(key, userId, expiresAtMs).toString("hex")}`;
}

function verify(key, token, nowMs) {
  const parts = token.split(".");
  if (parts.length !== 3 || parts[0] === "" || !/^\d+$/.test(parts[1]) || !/^[0-9a-f]{64}$/.test(parts[2])) {
    throw new TokenError("MALFORMED", "malformed token");
  }
  const [userId, expiry, signature] = parts;
  if (!timingSafeEqual(mac(key, userId, expiry), Buffer.from(signature, "hex"))) {
    throw new TokenError("BAD_SIGNATURE", "bad signature");
  }
  if (nowMs >= Number(expiry)) throw new TokenError("EXPIRED", "token expired");
  return userId;
}

const key = "0123456789abcdef0123456789abcdef";
const now = 1_700_000_000_000;
const token = sign(key, "ada", now + 3_600_000);

assert.equal(verify(key, token, now), "ada");
assert.throws(() => verify(key, token.replace("ada", "bob"), now), { code: "BAD_SIGNATURE" });
const [, , signature] = token.split(".");
assert.throws(() => verify(key, `ada.99999999999999.${signature}`, now), { code: "BAD_SIGNATURE" });
assert.throws(() => verify(key, token, now + 3_600_000), { code: "EXPIRED" });
assert.throws(() => verify("another key", token, now), { code: "BAD_SIGNATURE" });
for (const garbage of ["", "a.b", "a.b.c.d", "ada.x.00", `ada.1.${"z".repeat(64)}`, `.1.${signature}`]) {
  assert.throws(() => verify(key, garbage, now), { code: "MALFORMED" }, garbage);
}
assert.throws(() => sign(key, "a.b", now), TypeError);
console.log("tokens verify, expire and reject tampering and garbage");
```

</details>

{{< quiz id="hmac1" q="What does an HMAC prove that a plain SHA-256 hash does not?" options="That the sender knew the secret key, so the data is authentic as well as unchanged|That the data is encrypted|That the data is smaller" answer="0" explain="Anyone can compute a plain hash. An HMAC needs the secret key, so a valid tag shows the data came from a key holder and was not altered. Neither hides the data." >}}

**Further reading**

- [Node.js documentation: Crypto](https://nodejs.org/api/crypto.html)
- [OWASP Cryptographic Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html)
- [RFC 2104: HMAC](https://www.rfc-editor.org/rfc/rfc2104)
