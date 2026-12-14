---
title: "Mutual TLS"
linkTitle: "Mutual TLS"
description: "Learn how mutual TLS makes both sides prove identity with certificates, how a server requires client certificates, and how to authorize clients."
weight: 2
---

{{< part "concept" "Why both sides need an identity" >}}

In normal TLS, only the **server** proves who it is. The client stays anonymous at the TLS level, and proves itself later with a password or a token. Between **services** inside a company, you want something stronger: the server must know **which service** is calling.

**Mutual TLS (mTLS)** adds this. During the handshake the server asks for a **client certificate** (`CertificateRequest`). The client sends its certificate and proves that it owns the private key. The server verifies it against a **CA that it trusts**.

Result: both sides are authenticated, and the connection is encrypted. This is a base for **zero trust** networks: "do not trust a request because of where it comes from; trust it because of **who it proves to be**".

Two ideas to keep apart:
- **Authentication:** who are you? (the certificate, checked by TLS)
- **Authorization:** what may you do? (your code or policy: is this identity allowed to call this API?)

The server also requests a certificate from the client.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: ClientHello
  S-->>C: ServerHello, server certificate, CertificateRequest
  C->>S: client certificate, proof of the private key
  Note over S: verify against the trusted CA, then authorize
```

{{< part "code" "Require a client certificate" >}}

Three certificates are created: a CA, a server certificate, and a client certificate for `alice`.

```python {output=auto}
import socket
import ssl
import subprocess
import tempfile
import threading
from pathlib import Path

def run(*command: str) -> None:
    subprocess.run(command, check=True, capture_output=True)

def issue(d: Path, name: str, common_name: str, san: str = "") -> None:
    run("openssl", "req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
        "-keyout", f"{d}/{name}.key", "-out", f"{d}/{name}.csr", "-subj", f"/CN={common_name}")
    (d / f"{name}.ext").write_text((f"subjectAltName={san}\n" if san else "") + "basicConstraints=CA:FALSE\n")
    run("openssl", "x509", "-req", "-in", f"{d}/{name}.csr", "-CA", f"{d}/ca.pem", "-CAkey", f"{d}/ca.key",
        "-CAcreateserial", "-out", f"{d}/{name}.pem", "-days", "30", "-extfile", f"{d}/{name}.ext")

with tempfile.TemporaryDirectory() as folder:
    d = Path(folder)
    run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
        "-keyout", f"{d}/ca.key", "-out", f"{d}/ca.pem", "-days", "30", "-subj", "/CN=Demo CA")
    issue(d, "server", "localhost", "DNS:localhost,IP:127.0.0.1")
    issue(d, "client", "alice")

    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(f"{d}/server.pem", f"{d}/server.key")
    server_ctx.verify_mode = ssl.CERT_REQUIRED                  # the server demands a client certificate
    server_ctx.load_verify_locations(f"{d}/ca.pem")              # ...signed by this CA

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()

    def serve() -> None:
        for _ in range(2):
            connection, _ = listener.accept()
            try:
                with server_ctx.wrap_socket(connection, server_side=True) as tls:
                    identity = dict(item[0] for item in tls.getpeercert()["subject"])["commonName"]
                    tls.sendall(f"hello {identity}".encode())
            except ssl.SSLError:
                pass

    threading.Thread(target=serve, daemon=True).start()
    port = listener.getsockname()[1]

    anonymous = ssl.create_default_context(cafile=f"{d}/ca.pem")
    try:
        with socket.create_connection(("127.0.0.1", port)) as raw:
            with anonymous.wrap_socket(raw, server_hostname="localhost") as tls:
                tls.recv(100)
    except ssl.SSLError as error:
        print("without a client certificate:", error.reason)

    with_cert = ssl.create_default_context(cafile=f"{d}/ca.pem")
    with_cert.load_cert_chain(f"{d}/client.pem", f"{d}/client.key")
    with socket.create_connection(("127.0.0.1", port)) as raw:
        with with_cert.wrap_socket(raw, server_hostname="localhost") as tls:
            print("with a client certificate:", tls.recv(100))
```

```text {filename="Output"}
without a client certificate: TLSV13_ALERT_CERTIFICATE_REQUIRED
with a client certificate: b'hello alice'
```

- The anonymous client was **rejected during the handshake**: the server demanded a certificate.
- With `alice`'s certificate, the server learned the identity `alice` from the verified certificate.

{{< part "ops" "Running mTLS in real systems" >}}

- **Authentication is not authorization.** TLS only proves that the certificate is valid. Your service must still check **which identity** may call **which endpoint**. Use the certificate's identity (a SAN such as a URI, or the common name) against an allow-list.
- **Use short-lived certificates** (hours or days), issued automatically (for example by a service mesh, or by a system that uses SPIFFE identities). Revocation of long-lived certificates is hard to do in practice.
- **Protect private keys.** A stolen key lets someone act as the service. Keep keys out of images and Git.
- **Common places:** service meshes (Istio, Linkerd), API gateways, database connections, and partner APIs. In nginx: `ssl_verify_client on;` with `ssl_client_certificate`.
- **Expiry causes outages:** monitor certificate lifetimes and automate rotation.

| Symptom | Likely cause | First action |
|---|---|---|
| `alert certificate required` on the client | The client sent no certificate | Configure the client key and certificate |
| `unknown ca` | The server does not trust the client's CA | Add the CA to the server's client-CA file |
| Works for hours, then fails everywhere | Certificates expired, rotation failed | Check the validity dates, fix the renewal job |

{{< part "impact" "What you can do now" >}}

- Explain mutual TLS, and the difference between authentication and authorization.
- Create a CA, a server and a client certificate, and require client certificates in a TLS server.
- Plan identities, short-lived certificates and monitoring for service-to-service traffic.

{{< callout type="exercise" title="Exercise: Authorize a client by its certificate" >}}
Write `authorize(peer_cert, allowed)` for the dict from `getpeercert()` (the subject is a tuple of tuples of `(name, value)` pairs). It returns `True` only if the common name is in the set `allowed`, and the certificate is not missing. Add `identity(peer_cert)` that returns the common name or `None`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def identity(peer_cert: dict | None) -> str | None:
    if not peer_cert:
        return None
    for group in peer_cert.get("subject", ()):
        for name, value in group:
            if name == "commonName":
                return value
    return None

def authorize(peer_cert: dict | None, allowed: set[str]) -> bool:
    who = identity(peer_cert)
    return who is not None and who in allowed

alice = {"subject": ((("commonName", "alice"),),), "notAfter": "Jan 13 12:50:42 2027 GMT"}
mallory = {"subject": ((("organizationName", "Evil"),), (("commonName", "mallory"),))}
assert identity(alice) == "alice" and identity(mallory) == "mallory"
assert authorize(alice, {"alice", "bob"}) is True
assert authorize(mallory, {"alice", "bob"}) is False
assert authorize(None, {"alice"}) is False
assert authorize({"subject": ()}, {"alice"}) is False
```

</details>

{{< quiz id="mtls1" q="What does mutual TLS add to normal TLS?" options="The client also proves its identity with a certificate|A faster handshake|Compression" answer="1" explain="In mTLS both the server and the client authenticate with certificates." >}}

**Further reading**

- [RFC 8446, Section 4.3.2: Certificate Request](https://www.rfc-editor.org/rfc/rfc8446#section-4.3.2)
- [Python Library: ssl, client-side operation and verify_mode](https://docs.python.org/3/library/ssl.html#ssl.SSLContext.verify_mode)
- [SPIFFE: Secure Production Identity Framework for Everyone](https://spiffe.io/docs/latest/spiffe-about/overview/)
