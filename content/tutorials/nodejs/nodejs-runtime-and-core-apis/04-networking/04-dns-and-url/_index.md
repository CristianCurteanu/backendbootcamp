---
title: "DNS and URLs"
linkTitle: "DNS and URLs"
description: "Resolve names with node:dns, understand lookup versus resolve, parse and build URLs safely with the URL API, and guard against SSRF and open redirects."
weight: 4
---

{{< part "concept" "Why names and URLs matter in a backend" >}}

Services find each other by **names**, not addresses, and they exchange **URLs**. Two things go wrong in practice: **name resolution** (slow, cached wrongly, different on each machine) and **URL handling** (string concatenation that breaks on special characters, or that lets an attacker redirect your server to a place you did not intend).

**DNS** in Node.js has two different paths:
- **`dns.lookup(name)`** asks the **operating system** (`getaddrinfo`), so it follows `/etc/hosts` and the system's resolver settings. It runs in the **libuv thread pool**, and it is what `net`, `http` and `fetch` use when they connect by name.
- **`dns.resolve*()`** (`resolve4`, `resolveMx`, `resolveTxt`) sends DNS queries **directly** over the network and ignores `/etc/hosts`. They do not use the thread pool, and they return records with TTLs.

The **`URL`** class (the web standard) parses and builds URLs. `URLSearchParams` handles query strings, with correct encoding. Always use them instead of string concatenation.

{{< part "code" "Resolve locally, parse and build URLs" >}}

These examples avoid the network, so they give the same result everywhere. They resolve names that every machine knows, and parse URLs.

```js {output=auto}
import dns from "node:dns/promises";
import net from "node:net";

const local = await dns.lookup("localhost", { all: true });
console.log("localhost resolves to loopback:", local.every((entry) => entry.address === "127.0.0.1" || entry.address === "::1"));
console.log("a literal IP needs no lookup:", await dns.lookup("127.0.0.1"));
console.log("IP checks:", net.isIP("10.0.0.1"), net.isIP("::1"), net.isIP("example.org"), net.isIPv4("999.1.1.1"));
console.log("an unknown name fails with:", await dns.lookup("this-name-does-not-exist.invalid").catch((error) => error.code));
console.log("resolvers configured (a list of addresses):", Array.isArray(dns.getServers()));

const url = new URL("https://user:pass@Example.ORG:8443/a/b/../c?q=a+b&tag=x&tag=y#top");
console.log("parts:", { protocol: url.protocol, host: url.host, hostname: url.hostname, port: url.port, pathname: url.pathname, hash: url.hash, origin: url.origin });
console.log("user info is parsed, so never log a URL as is:", url.username, url.password);
console.log("query:", url.searchParams.get("q"), url.searchParams.getAll("tag"), [...url.searchParams.keys()]);

const built = new URL("/search", "https://api.example.org/v1/");
built.searchParams.set("q", "a&b=c d");
built.searchParams.append("page", 2);
console.log("building safely encodes values:", built.href);
console.log("relative resolution:", new URL("../x", "https://example.org/a/b/c").href, "|", new URL("//cdn.example.org/lib.js", "https://example.org").href);
console.log("default ports are dropped:", new URL("https://example.org:443/").port === "", "| host is lower-cased:", new URL("HTTP://EXAMPLE.org").host);
console.log("invalid URLs throw:", (() => { try { new URL("not a url"); } catch (error) { return error.code; } })(), "| canParse:", URL.canParse("https://x.org"), URL.canParse("x"));
console.log("tricky host: 'https://example.org@evil.example/' has hostname", new URL("https://example.org@evil.example/").hostname);
console.log("encoded dots still normalise:", new URL("https://example.org/a/%2e%2e/b").pathname, "|", new URL("https://example.org/a/../b").pathname);

// Guard for user-supplied URLs (a first line of defence against SSRF).
const PRIVATE = [/^127\./, /^10\./, /^192\.168\./, /^172\.(1[6-9]|2\d|3[01])\./, /^169\.254\./, /^0\./];
function isPrivateAddress(address) {
  if (address === "::1" || /^f[cd][0-9a-f]{2}:/i.test(address) || /^fe80:/i.test(address)) return true;
  const mapped = address.replace(/^::ffff:/i, "");
  return net.isIPv4(mapped) && PRIVATE.some((pattern) => pattern.test(mapped));
}
async function checkTarget(input, { allowedHosts }) {
  const target = new URL(input);
  if (target.protocol !== "https:") throw new Error("only https is allowed");
  if (target.username || target.password) throw new Error("credentials in URLs are not allowed");
  if (!allowedHosts.includes(target.hostname)) throw new Error(`host not allowed: ${target.hostname}`);
  const addresses = await dns.lookup(target.hostname, { all: true });
  if (addresses.some(({ address }) => isPrivateAddress(address))) throw new Error("resolves to a private address");
  return target;
}
for (const candidate of ["http://example.org/", "https://u:p@example.org/", "https://localhost/admin", "https://evil.example/", "https://169.254.169.254/latest/meta-data/"]) {
  try { await checkTarget(candidate, { allowedHosts: ["example.org", "localhost", "169.254.169.254"] }); console.log("allowed:", candidate); }
  catch (error) { console.log("blocked:", candidate, "->", error.message); }
}
```

```text {filename="Output"}
localhost resolves to loopback: true
a literal IP needs no lookup: { address: '127.0.0.1', family: 4 }
IP checks: 4 6 0 false
an unknown name fails with: ENOTFOUND
resolvers configured (a list of addresses): true
parts: {
  protocol: 'https:',
  host: 'example.org:8443',
  hostname: 'example.org',
  port: '8443',
  pathname: '/a/c',
  hash: '#top',
  origin: 'https://example.org:8443'
}
user info is parsed, so never log a URL as is: user pass
query: a b [ 'x', 'y' ] [ 'q', 'tag', 'tag' ]
building safely encodes values: https://api.example.org/search?q=a%26b%3Dc+d&page=2
relative resolution: https://example.org/a/x | https://cdn.example.org/lib.js
default ports are dropped: true | host is lower-cased: example.org
invalid URLs throw: ERR_INVALID_URL | canParse: true false
tricky host: 'https://example.org@evil.example/' has hostname evil.example
encoded dots still normalise: /b | /b
blocked: http://example.org/ -> only https is allowed
blocked: https://u:p@example.org/ -> credentials in URLs are not allowed
blocked: https://localhost/admin -> resolves to a private address
blocked: https://evil.example/ -> host not allowed: evil.example
blocked: https://169.254.169.254/latest/meta-data/ -> resolves to a private address
```

Read the results:
- `localhost` resolves from the operating system's own configuration, so `lookup` needs no network. The unknown name failed with `ENOTFOUND`, and invalid URLs throw `ERR_INVALID_URL`.
- `URLSearchParams` encoded `&`, `=` and the space in the value, so the user's text could not add parameters. This is why you never concatenate query strings by hand.
- `https://example.org@evil.example/` really points to **evil.example**. Everything before the `@` is user information. Only the parsed `hostname` is the truth.
- `checkTarget` allowed nothing that was private or not allow-listed, and even an allow-listed name that **resolves** to a private address was blocked.

{{< part "ops" "DNS and URLs in production" >}}

- **Resolve once and connect to that address when checking.** The check above resolves the name, and a later `fetch` resolves it **again**. An attacker who controls DNS can answer with a public address for the check, and a private one for the connection (**DNS rebinding**). For real SSRF protection, connect to the **checked IP** (a custom `lookup` function in the agent that validates every resolved address), or route outgoing calls through a proxy that enforces the rules.
- **Use an allow-list, not a deny-list.** Listing "bad" addresses misses encodings (`0x7f.1`, `2130706433`, IPv6-mapped IPv4). The `URL` class normalises many of them, but the rule should be "only these hosts".
- **Disable or re-check redirects.** A redirect from an allowed host to an internal one defeats the check. Use `redirect: "manual"` and validate each hop.
- **DNS is slow and can fail.** `lookup` uses the shared **thread pool** (four threads by default), so many slow lookups delay file operations. Cache results for a short time (respect TTLs), or run a local caching resolver. Handle `ENOTFOUND`, `EAI_AGAIN` (temporary failure) and time-outs, and retry the temporary ones.
- **Container and cluster DNS has quirks.** Kubernetes uses a search path and `ndots` setting that can turn one lookup into several. Use fully qualified names (with a trailing dot) for external hosts if lookups are slow.
- **Do not pin IPs in code.** Addresses change. Use names, and let the platform manage them. Do the checks on **where** you connect, not **what** you hard-coded.
- **Validate user-supplied redirect targets.** A login page that redirects to a `next` parameter without checks is an **open redirect**, which is used in phishing. Allow only relative paths on your own origin, or an allow-list of hosts.
- **Compare origins with `URL.origin`,** not with `startsWith`. `https://example.org.evil.example` starts with `https://example.org`.
- **Never log full URLs with credentials or tokens.** Strip `username`, `password` and secret query parameters before logging.
- **Build URLs with `new URL(path, base)` and `searchParams`.** Never concatenate user data into a URL string. Encode path segments with `encodeURIComponent`.
- **Use `URL.canParse`** for a quick validity check without exceptions.
- **IPv6 is real.** `localhost` can resolve to `::1` first. A server bound only to `127.0.0.1` is unreachable through `::1`, which looks like a random `ECONNREFUSED`. Set the address family on purpose, or bind both.

| Symptom | Likely cause | First action |
|---|---|---|
| `getaddrinfo ENOTFOUND name` | The name does not resolve (typo, wrong DNS, service not created) | `dig`/`nslookup` from the same host or container |
| `EAI_AGAIN` | A temporary DNS failure | Retry with backoff, check the resolver |
| Slow first request, then fast | A DNS lookup on each new connection | Reuse connections, cache lookups |
| `ECONNREFUSED ::1:3000` while the server runs | Server bound to IPv4 only, client resolved IPv6 | Bind both families, or use `127.0.0.1` |
| An attacker reaches internal services through your fetch | SSRF | Allow-list hosts, validate resolved IPs at connection time |

{{< part "impact" "What you can do now" >}}

- Choose between `dns.lookup` and `dns.resolve`, and know how each uses the system and the thread pool.
- Parse and build URLs correctly, and use only the parsed hostname for decisions.
- Apply SSRF and open-redirect defences, and know where simple checks stop being enough.

{{< callout type="exercise" title="Exercise: A safe redirect target" >}}
Write `safeRedirect(next, { origin, allowedHosts = [] })` that returns a **path or URL to redirect to** after login, or `"/"` when `next` is unsafe. Allow: relative paths that start with a single `/` (not `//` and not `/\`), and absolute `https` URLs whose hostname is in `allowedHosts` or whose origin equals `origin`. Reject: `javascript:` and other schemes, protocol-relative URLs (`//evil.example`), backslash tricks (`/\evil.example`), look-alike hosts (`https://example.org.evil.example`), URLs with credentials, and non-strings. Test all of these.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

function safeRedirect(next, { origin, allowedHosts = [] } = {}) {
  if (typeof next !== "string" || next === "" || /[\u0000-\u001f\\]/.test(next)) return "/";
  if (next.startsWith("/")) return next.startsWith("//") ? "/" : next;            // a relative path on our own origin
  let target;
  try { target = new URL(next); } catch { return "/"; }
  if (target.protocol !== "https:" || target.username || target.password) return "/";
  if (target.origin === origin || allowedHosts.includes(target.hostname)) return target.href;
  return "/";
}

const options = { origin: "https://example.org", allowedHosts: ["partner.example"] };
assert.equal(safeRedirect("/dashboard?tab=1", options), "/dashboard?tab=1");
assert.equal(safeRedirect("https://example.org/account", options), "https://example.org/account");
assert.equal(safeRedirect("https://partner.example/cb", options), "https://partner.example/cb");
for (const bad of ["//evil.example", "/\\evil.example", "https://example.org.evil.example/", "javascript:alert(1)", "http://example.org/", "https://u:p@example.org/", "https://example.org@evil.example/", "", "dashboard", null, 42, "/ok\n//evil.example"]) {
  assert.equal(safeRedirect(bad, options), "/", String(bad));
}
console.log("only same-origin paths and allow-listed https hosts are accepted");
```

</details>

{{< quiz id="dns1" q="Why is checking a host and then fetching it by name not enough against SSRF?" options="The name can resolve differently between the check and the connection|fetch ignores DNS|URLs cannot contain host names" answer="0" explain="DNS rebinding lets an attacker return a public address for your check and an internal address for the real connection, so validate the address you actually connect to." >}}

**Further reading**

- [Node.js documentation: dns](https://nodejs.org/api/dns.html)
- [WHATWG URL Standard](https://url.spec.whatwg.org/)
- [OWASP: Server-Side Request Forgery Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)
