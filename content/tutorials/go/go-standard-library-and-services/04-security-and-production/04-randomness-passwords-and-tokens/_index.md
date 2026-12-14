---
title: "Randomness, Passwords and Tokens"
linkTitle: "Randomness, Passwords and Tokens"
description: "Generate secure random tokens with crypto/rand, tell it from math/rand, store passwords with slow salted hashes, and create and check session tokens safely."
weight: 4
---

{{< part "concept" "Two random generators, two purposes" >}}

Go has two random number sources, and using the wrong one is a security bug:
- **`math/rand` and `math/rand/v2`** are fast and **predictable**. Good for simulations, shuffling and tests. Never for tokens, session IDs, passwords or keys.
- **`crypto/rand`** reads from the operating system's secure source (`getrandom`, `/dev/urandom`). Use it for **anything an attacker must not guess**. `rand.Read` fills a byte slice, and Go 1.24 added **`rand.Text()`**, which returns a ready-made random string (26 base32 characters, 128 bits). This course's examples declare Go 1.23, so they build tokens from `rand.Read` instead. In Go 1.24 and later, a failing system source is fatal, so `Read` does not need error handling in normal code.

**Tokens** (session IDs, reset links, API keys): at least **128 bits** of randomness. Show the token to the user once. The server stores only a **hash** of it (`sha256` is fine, because the token is random, not a human password), and compares with the hash of what the client sends.

**Passwords** are different, because people choose short, guessable ones. The stored value must be **slow to compute** and **unique per user**:
- A random **salt** per password (so equal passwords differ, and precomputed tables are useless).
- A **slow, memory-hard function** with a tunable cost: **Argon2id** is the current recommendation, with **scrypt** and **bcrypt** as accepted alternatives.
- These live in the **`golang.org/x/crypto`** module, not in the standard library, so they need `go get` and are shown here but not run. This lesson builds a **fully runnable** salted password scheme on the standard library to show the structure, and states clearly why you should use Argon2id or bcrypt in production.

The client keeps the token, the server stores only its hash, and a lookup hashes what the client sends.

```mermaid
flowchart LR
  G["crypto/rand: 32 random bytes"] --> T["Token shown to the user once"]
  T -->|"sha256"| H["Hash stored in the database"]
  C["Client sends token later"] -->|"sha256"| Q["Hash compared with the stored one"] --> H
```

{{< part "code" "Tokens, salts, and the shape of password storage" >}}

### Random tokens and their hashes

crypto/rand makes unguessable tokens, and the server stores only their hash.

```go {output=auto}
package main

import (
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/base64"
	"encoding/hex"
	"fmt"
	"math/big"
	mathrand "math/rand/v2"
)

// newToken returns a URL-safe token with 256 bits of randomness.
func newToken() string {
	b := make([]byte, 32)
	rand.Read(b)
	return base64.RawURLEncoding.EncodeToString(b)
}

func hashToken(token string) string {
	sum := sha256.Sum256([]byte(token))
	return hex.EncodeToString(sum[:])
}

```

### A teaching password scheme

A salted, iterated hash shows the structure of password storage, and why production code should use Argon2id or bcrypt.

```go {cont=true}
// A teaching-only password scheme: salted, iterated SHA-256. In production use
// Argon2id or bcrypt from golang.org/x/crypto, which are memory-hard and tuned.
const rounds = 100_000

func derive(password string, salt []byte) []byte {
	sum := sha256.Sum256(append(append([]byte{}, salt...), password...))
	for i := 1; i < rounds; i++ {
		sum = sha256.Sum256(append(sum[:], salt...))
	}
	return sum[:]
}

func hashPassword(password string) (salt, hash []byte) {
	salt = make([]byte, 16)
	rand.Read(salt)
	return salt, derive(password, salt)
}

func checkPassword(password string, salt, stored []byte) bool {
	return subtle.ConstantTimeCompare(derive(password, salt), stored) == 1
}

```

### Use them

The demo checks token properties, secure integers, a seeded generator, and password hashing.

```go {cont=true}
func main() {
	// Token properties: the right length, URL-safe, and different every time.
	t1, t2 := newToken(), newToken()
	fmt.Println("token length:", len(t1), "| two tokens differ:", t1 != t2)

	// The server keeps only the hash of the token.
	stored := hashToken(t1)
	fmt.Println("stored hash length:", len(stored), "| client token matches:", hashToken(t1) == stored, "| other token matches:", hashToken(t2) == stored)

	// Random integers in a range, securely and without modulo bias.
	n, _ := rand.Int(rand.Reader, big.NewInt(6))
	fmt.Println("secure die roll is in 0..5:", n.Int64() >= 0 && n.Int64() < 6)

	// math/rand is seeded and reproducible: fine for tests, wrong for secrets.
	a := mathrand.New(mathrand.NewPCG(1, 2))
	b := mathrand.New(mathrand.NewPCG(1, 2))
	fmt.Println("math/rand with the same seed repeats:", a.IntN(1000) == b.IntN(1000) && a.IntN(1000) == b.IntN(1000))

	// Password storage: a unique salt means the same password gives different hashes.
	salt1, hash1 := hashPassword("correct horse battery staple")
	salt2, hash2 := hashPassword("correct horse battery staple")
	fmt.Println("same password, different salts and hashes:", string(salt1) != string(salt2), hex.EncodeToString(hash1) != hex.EncodeToString(hash2))
	fmt.Println("right password accepted:", checkPassword("correct horse battery staple", salt1, hash1))
	fmt.Println("wrong password rejected:", !checkPassword("Correct horse battery staple", salt1, hash1))
}
```

```text {filename="Output"}
token length: 43 | two tokens differ: true
stored hash length: 64 | client token matches: true | other token matches: false
secure die roll is in 0..5: true
math/rand with the same seed repeats: true
same password, different salts and hashes: true true
right password accepted: true
wrong password rejected: true
```

Read the results:
- A 32-byte token encodes to 43 URL-safe characters, and two tokens never repeat in practice.
- The server-side value is the SHA-256 hash of the token. A leaked table of hashes does not reveal usable tokens, because they cannot be turned back into the originals.
- The seeded `math/rand` generators produced the same sequence, which is exactly why they must not make secrets.
- The same password with different salts produced different stored hashes. Verification recomputes with the stored salt and compares in constant time.

With the real library (illustrative, `golang.org/x/crypto` is not part of the lesson module, so this is not run):

```text
package main

import (
	"fmt"

	"golang.org/x/crypto/bcrypt"
)

func main() {
	hash, err := bcrypt.GenerateFromPassword([]byte("correct horse battery staple"), bcrypt.DefaultCost)
	if err != nil {
		panic(err)
	}
	// The hash embeds the algorithm, cost and salt, so it is the only thing to store.
	fmt.Println(bcrypt.CompareHashAndPassword(hash, []byte("correct horse battery staple")) == nil)
}
```

{{< part "ops" "Passwords and tokens in production" >}}

- **Use Argon2id (`argon2.IDKey`) or bcrypt, and store the parameters with the hash.** Pick a cost so that one check takes about 100 to 500 ms on your hardware, and raise it over time. Re-hash at login when the stored parameters are outdated.
- **bcrypt only reads the first 72 bytes** of a password. Reject longer inputs or pre-hash them with care. Allow long passphrases and do not forbid spaces or symbols.
- **Passwords are verified on a slow path, so protect it.** Rate limit login attempts per account and per IP, return the same message for a wrong user and a wrong password, and consider the time difference between "no such user" and "wrong password".
- **Add a "pepper" only if you can manage it:** a secret key kept outside the database, mixed in with HMAC. It helps if the database leaks and the application server does not.
- **Prefer a proven session mechanism** or identity provider to writing your own. If you do write sessions: random 128-bit or larger IDs from `crypto/rand`, stored hashed, with expiry, rotation after login, and cookies with `HttpOnly`, `Secure` and `SameSite` set.
- **Never use `math/rand` for security,** and watch for code that seeds a generator with the current time. In Go 1.20 and later, the global `math/rand` functions are randomly seeded, which is still not suitable for secrets.
- **`crypto/rand.Read` is documented never to return an error on supported platforms,** so there is no need to handle one in normal code. Go 1.24 made a failure to read the system source fatal.
- **Password reset tokens** are short-lived, single-use, random, stored hashed, and invalidated when the password changes.

{{< part "impact" "What you can do now" >}}

- Pick `crypto/rand` for secrets and `math/rand/v2` for everything else, and generate random tokens.
- Store tokens hashed, and compare them safely.
- Describe how passwords must be stored (unique salt, slow memory-hard function, stored parameters) and use bcrypt or Argon2id in real code.

{{< callout type="exercise" title="Exercise: An API key store" >}}
Write a type `Keys` with `Issue(owner string) (plaintext string)` that creates a random key of the form `bb_` followed by 32 random bytes in base64url, stores **only its SHA-256 hash** mapped to the owner, and returns the key once. `Lookup(key string) (owner string, ok bool)` finds the owner by hashing the given key. Keep the map safe for concurrent use. Test that: issued keys are unique, `Lookup` works, an unknown key and a key with one character changed fail, the plaintext key never appears in the store (check the map keys and values), and issuing from 50 goroutines at once works under the race detector.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true race=true}
package main

import (
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"strings"
	"sync"
	"testing"
)

type Keys struct {
	mu     sync.RWMutex
	owners map[string]string // sha256(key) -> owner
}

func NewKeys() *Keys { return &Keys{owners: map[string]string{}} }

func hashKey(key string) string {
	sum := sha256.Sum256([]byte(key))
	return hex.EncodeToString(sum[:])
}

func (k *Keys) Issue(owner string) string {
	secret := make([]byte, 32)
	rand.Read(secret)
	key := "bb_" + base64.RawURLEncoding.EncodeToString(secret)
	k.mu.Lock()
	k.owners[hashKey(key)] = owner
	k.mu.Unlock()
	return key
}

func (k *Keys) Lookup(key string) (string, bool) {
	k.mu.RLock()
	defer k.mu.RUnlock()
	owner, ok := k.owners[hashKey(key)]
	return owner, ok
}

func TestKeys(t *testing.T) {
	keys := NewKeys()
	first, second := keys.Issue("ada"), keys.Issue("bob")
	if first == second || !strings.HasPrefix(first, "bb_") || len(first) != 3+43 {
		t.Fatalf("unexpected keys %q and %q", first, second)
	}
	if owner, ok := keys.Lookup(first); !ok || owner != "ada" {
		t.Errorf("Lookup(first) = %q, %v", owner, ok)
	}
	if _, ok := keys.Lookup("bb_unknown"); ok {
		t.Error("unknown key must fail")
	}
	changed := first[:len(first)-1] + "A"
	if first[len(first)-1] == 'A' {
		changed = first[:len(first)-1] + "B"
	}
	if _, ok := keys.Lookup(changed); ok {
		t.Error("a key with one character changed must fail")
	}
	for hash, owner := range keys.owners {
		if strings.Contains(hash, first) || strings.Contains(owner, first) {
			t.Error("the plaintext key leaked into the store")
		}
		if len(hash) != 64 {
			t.Errorf("stored key %q is not a SHA-256 hex digest", hash)
		}
	}
}

func TestKeysConcurrent(t *testing.T) {
	keys := NewKeys()
	var wg sync.WaitGroup
	for i := 0; i < 50; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			key := keys.Issue("user")
			if _, ok := keys.Lookup(key); !ok {
				t.Error("issued key not found")
			}
		}()
	}
	wg.Wait()
	if len(keys.owners) != 50 {
		t.Errorf("stored %d keys, want 50", len(keys.owners))
	}
}
```

</details>

{{< quiz id="rand1" q="Which package must generate a password reset token?" options="crypto/rand, because the token must be unguessable|math/rand/v2, because it is faster|time, using the current timestamp" answer="0" explain="Only crypto/rand draws from the operating system's secure source. math/rand output is predictable, and timestamps are guessable." >}}

**Further reading**

- [Package crypto/rand](https://pkg.go.dev/crypto/rand)
- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [Package golang.org/x/crypto/argon2](https://pkg.go.dev/golang.org/x/crypto/argon2)
