---
title: "Hashing, HMAC and Constant-Time Comparison"
linkTitle: "Hashing, HMAC and Constant-Time Comparison"
description: "Use crypto/sha256 for integrity, HMAC for authenticity, subtle.ConstantTimeCompare for secrets, and sign and verify webhook payloads and tokens correctly."
weight: 3
---

{{< part "concept" "Three tools that are often confused" >}}

- **A hash** (`sha256.Sum256`) turns any data into a fixed-size fingerprint. It checks **integrity**: did these bytes change? Anyone can compute it, so a hash alone does **not** prove who made the data.
- **An HMAC** (`hmac.New(sha256.New, key)`) is a hash **with a secret key**. Only holders of the key can produce a valid tag, so it proves **integrity and authenticity**. Webhook signatures (GitHub, Stripe) and signed cookies use it.
- **Constant-time comparison** (`hmac.Equal`, `subtle.ConstantTimeCompare`) compares secrets without leaking, through timing, how many leading bytes matched. A normal `==` returns faster on an early mismatch, and an attacker can measure that.

What these are **not**:
- **Not encryption.** A hash cannot be reversed to read the data, and an HMAC does not hide the message. For confidentiality, use an authenticated cipher such as AES-GCM or ChaCha20-Poly1305 (`crypto/cipher`) with a random nonce, or better, a well-reviewed library.
- **Not for passwords.** `sha256(password)` is **too fast**: an attacker with a stolen database tries billions per second. Passwords need a deliberately slow, salted function (bcrypt, scrypt, Argon2). The next lesson covers it.
- **MD5 and SHA-1 are broken for security.** Use SHA-256 or better. They remain acceptable only for non-security checksums.

`hash.Hash` is also an `io.Writer`, so you can hash a file in a stream without loading it into memory.

The sender signs the body with a shared key, and the receiver recomputes the signature and compares it in constant time.

```mermaid
sequenceDiagram
  participant S as Sender
  participant R as Receiver
  S->>S: sig = HMAC-SHA256(key, body)
  S->>R: body and sig
  R->>R: expected = HMAC-SHA256(key, body)
  R->>R: hmac.Equal(sig, expected)
  R-->>S: 200 accepted, or 401 rejected
```

{{< part "code" "Hash a stream, sign a payload, verify safely" >}}

```go {output=auto}
package main

import (
	"crypto/hmac"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"fmt"
	"io"
	"strings"
)

func sign(key, message []byte) string {
	mac := hmac.New(sha256.New, key)
	mac.Write(message)
	return hex.EncodeToString(mac.Sum(nil))
}

func verify(key, message []byte, signatureHex string) bool {
	given, err := hex.DecodeString(signatureHex)
	if err != nil {
		return false
	}
	mac := hmac.New(sha256.New, key)
	mac.Write(message)
	return hmac.Equal(given, mac.Sum(nil)) // constant time
}

func main() {
	// A hash is deterministic, fixed size, and changes completely with one character.
	fmt.Printf("sha256(\"hello\")  = %x\n", sha256.Sum256([]byte("hello")))
	fmt.Printf("sha256(\"hellp\")  = %x\n", sha256.Sum256([]byte("hellp")))
	empty := sha256.Sum256(nil)
	fmt.Println("empty input is hashed too:", hex.EncodeToString(empty[:4])+"...")

	// Hash a stream without loading it all: a Hash is an io.Writer.
	h := sha256.New()
	n, _ := io.Copy(h, strings.NewReader("hello"))
	whole := sha256.Sum256([]byte("hello"))
	fmt.Printf("streamed %d bytes, same digest as hashing it whole: %v\n", n, hex.EncodeToString(h.Sum(nil)) == hex.EncodeToString(whole[:]))

	// HMAC: a keyed hash, as used to sign webhook payloads.
	key := []byte("shared-secret")
	body := []byte(`{"event":"paid","amount":4200}`)
	signature := sign(key, body)
	fmt.Println("signature:", signature)
	fmt.Println("valid signature accepted:  ", verify(key, body, signature))
	fmt.Println("changed body rejected:     ", !verify(key, []byte(`{"event":"paid","amount":9999}`), signature))
	fmt.Println("wrong key rejected:        ", !verify([]byte("other-key"), body, signature))
	fmt.Println("garbage signature rejected:", !verify(key, body, "not-hex"))

	// Constant-time comparison of two secrets of the same length.
	a, b := []byte("token-AAAA"), []byte("token-AAAB")
	fmt.Println("ConstantTimeCompare equal:", subtle.ConstantTimeCompare(a, a), "| different:", subtle.ConstantTimeCompare(a, b))
	fmt.Println("different lengths compare as unequal:", subtle.ConstantTimeCompare(a, []byte("short")))
}
```

```text {filename="Output"}
sha256("hello")  = 2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824
sha256("hellp")  = fdd7585e08c4e2afd71dcabdb4636c89d557a3f42db9e2040c8bbd1708aa4ce7
empty input is hashed too: e3b0c442...
streamed 5 bytes, same digest as hashing it whole: true
signature: 28cf2f25b444b011e596a01edd1923a30abdfd91b1af0a6cb28d844daf59a22a
valid signature accepted:   true
changed body rejected:      true
wrong key rejected:         true
garbage signature rejected: true
ConstantTimeCompare equal: 1 | different: 0
different lengths compare as unequal: 0
```

Read the results:
- The two hashes share nothing visible although the inputs differ by one letter. The same input always gives the same digest, which is the point of a hash and also why it is unsuitable for passwords.
- Streaming through `io.Copy` into the hash gave the same digest as hashing the whole value.
- The HMAC accepted only the exact body with the exact key. A different body, a different key and a malformed signature were all rejected, and `verify` compares with `hmac.Equal`.
- `ConstantTimeCompare` returns `1` for equal and `0` otherwise, and `0` immediately when the lengths differ (the length is not secret here).

{{< part "ops" "Applying it safely" >}}

- **Verify before you parse.** For webhooks, compute the HMAC over the **raw request body bytes** exactly as received. Re-serialized JSON may differ and fail to match.
- **Defend against replay.** A valid signed request can be sent again. Include a **timestamp** in the signed data and reject old ones (for example older than five minutes), and keep seen IDs if the operation is not idempotent.
- **Always compare MACs and tokens with `hmac.Equal` or `subtle.ConstantTimeCompare`,** never with `==`, `bytes.Equal` or `strings.EqualFold`.
- **Use a long random key** (at least 32 bytes from `crypto/rand`), keep it in the environment or a secret store, and plan **rotation**: accept two keys for a while.
- **Do not invent a token format.** For sessions and API tokens, random bytes stored (hashed) on the server are simpler and safer than home-made signed strings. If you need signed claims, use an established format and library (for example JWT with a maintained package), and fix the allowed algorithm on the server.
- **Hash secrets you store for lookup.** An API key can be stored as `sha256(key)`: a database leak then reveals no usable keys. This is fine for **high-entropy random** keys, and wrong for human passwords.
- **Add a domain-separation prefix** if one key signs several kinds of messages, so a signature for one purpose cannot be reused for another.
- **Go's `crypto` packages cover the primitives,** and the extended `golang.org/x/crypto` module covers more (bcrypt, argon2, chacha20poly1305). Prefer high-level, misuse-resistant constructions to composing primitives yourself.

{{< part "impact" "What you can do now" >}}

- Choose between a hash, an HMAC and encryption for a given problem.
- Sign and verify payloads with HMAC-SHA256, and compare secrets in constant time.
- Avoid the classic mistakes: fast hashes for passwords, `==` on secrets, and signatures without replay protection.

{{< callout type="exercise" title="Exercise: A signed, expiring token" >}}
Write `Sign(key []byte, userID string, expires time.Time) string` returning `userID.unixExpiry.hexMAC`, and `Verify(key []byte, token string, now time.Time) (userID string, err error)`. The MAC covers `userID` and the expiry (HMAC-SHA256, compared in constant time). Reject malformed tokens, bad signatures and expired tokens with distinct errors (`ErrMalformed`, `ErrBadSignature`, `ErrExpired`). Because the user ID is part of the token with `.` as the separator, reject IDs that contain `.`. Test: a valid token, a modified user ID (signature fails), a modified expiry, expiry exactly at `now` (expired), a wrong key, and garbage.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"strconv"
	"strings"
	"testing"
	"time"
)

var (
	ErrMalformed    = errors.New("malformed token")
	ErrBadSignature = errors.New("bad signature")
	ErrExpired      = errors.New("token expired")
)

func mac(key []byte, userID string, expiry int64) []byte {
	m := hmac.New(sha256.New, key)
	fmt.Fprintf(m, "token-v1|%s|%d", userID, expiry)
	return m.Sum(nil)
}

func Sign(key []byte, userID string, expires time.Time) string {
	if strings.Contains(userID, ".") {
		panic("user id must not contain a dot")
	}
	expiry := expires.Unix()
	return fmt.Sprintf("%s.%d.%s", userID, expiry, hex.EncodeToString(mac(key, userID, expiry)))
}

func Verify(key []byte, token string, now time.Time) (string, error) {
	parts := strings.Split(token, ".")
	if len(parts) != 3 || parts[0] == "" {
		return "", ErrMalformed
	}
	expiry, err := strconv.ParseInt(parts[1], 10, 64)
	if err != nil {
		return "", ErrMalformed
	}
	given, err := hex.DecodeString(parts[2])
	if err != nil {
		return "", ErrMalformed
	}
	if !hmac.Equal(given, mac(key, parts[0], expiry)) {
		return "", ErrBadSignature
	}
	if !now.Before(time.Unix(expiry, 0)) {
		return "", ErrExpired
	}
	return parts[0], nil
}

func TestToken(t *testing.T) {
	key := []byte("0123456789abcdef0123456789abcdef")
	now := time.Date(2025, 1, 1, 12, 0, 0, 0, time.UTC)
	token := Sign(key, "ada", now.Add(time.Hour))

	if id, err := Verify(key, token, now); err != nil || id != "ada" {
		t.Fatalf("valid token: %q, %v", id, err)
	}
	if _, err := Verify(key, strings.Replace(token, "ada", "bob", 1), now); !errors.Is(err, ErrBadSignature) {
		t.Errorf("changed user: %v", err)
	}
	parts := strings.Split(token, ".")
	changed := parts[0] + ".99999999999." + parts[2]
	if _, err := Verify(key, changed, now); !errors.Is(err, ErrBadSignature) {
		t.Errorf("changed expiry: %v", err)
	}
	if _, err := Verify(key, token, now.Add(time.Hour)); !errors.Is(err, ErrExpired) {
		t.Errorf("expiry at now: %v", err)
	}
	if _, err := Verify([]byte("another key another key another!"), token, now); !errors.Is(err, ErrBadSignature) {
		t.Errorf("wrong key: %v", err)
	}
	for _, garbage := range []string{"", "a.b", "a.b.c.d", "ada.x.00", "ada.1.zz", ".1.00"} {
		if _, err := Verify(key, garbage, now); !errors.Is(err, ErrMalformed) {
			t.Errorf("%q: %v, want malformed", garbage, err)
		}
	}
}
```

</details>

{{< quiz id="hmac1" q="What does an HMAC prove that a plain SHA-256 hash does not?" options="That the sender knew the secret key, so the data is authentic as well as unchanged|That the data is encrypted|That the data is smaller" answer="0" explain="Anyone can compute a plain hash. An HMAC needs the secret key, so a valid tag shows the data came from a key holder and was not altered. Neither hides the data." >}}

**Further reading**

- [Package crypto/hmac](https://pkg.go.dev/crypto/hmac)
- [Package crypto/subtle](https://pkg.go.dev/crypto/subtle)
- [OWASP Cryptographic Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html)
