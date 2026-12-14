---
title: "TLS and SSL"
linkTitle: "TLS and SSL"
description: "Learn how TLS encrypts a connection and proves the server's identity with certificates, what the handshake does, and how to read verification errors."
weight: 1
---

{{< part "concept" "Why TLS" >}}

Data crossing the internet passes through many machines you do not control. Without protection, anyone on the path could **read** it, **change** it, or **pretend to be** the server. **TLS** (Transport Layer Security) gives three guarantees:

- **Confidentiality:** the data is **encrypted**.
- **Integrity:** changes are detected.
- **Authentication:** the client can check **who the server is**, using a **certificate**.

**SSL** was the name of the older protocol. All SSL versions and TLS 1.0 and 1.1 are retired. Use **TLS 1.2 or 1.3** (prefer 1.3). People still say "SSL certificate" for a TLS certificate.

A short view of the **TLS 1.3 handshake**:
1. The client says `ClientHello`: supported versions and cipher suites, the **server name** (SNI), and a key share.
2. The server answers `ServerHello` with its key share. Both can now derive **session keys**. The rest of the handshake is already encrypted.
3. The server sends its **certificate chain** and a proof that it owns the private key.
4. The client **verifies** the chain (signed by a trusted CA, not expired, valid for this host name). Both send `Finished`. Application data flows.

A **certificate** binds a **name** to a **public key**, signed by a **certificate authority (CA)** that clients trust. A chain goes from the server certificate, through intermediates, to a **root** in the client's trust store.

The TLS 1.3 handshake takes one round trip.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: ClientHello: versions, SNI, key share
  S-->>C: ServerHello: key share
  S-->>C: encrypted: certificate, Finished
  C->>S: Finished
  Note over C,S: application data, encrypted
```

{{< part "code" "A TLS connection, step by step" >}}

This creates a small private CA and a server certificate with `openssl`, runs a TLS server, and connects to it.

### Create a throw-away certificate authority

OpenSSL commands make a certificate authority and a server certificate in a temporary folder.

```python {output=auto}
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from pathlib import Path

def run(*command: str) -> None:
    subprocess.run(command, check=True, capture_output=True)

with tempfile.TemporaryDirectory() as folder:
    d = Path(folder)
    run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
        "-keyout", f"{d}/ca.key", "-out", f"{d}/ca.pem", "-days", "30", "-subj", "/CN=Demo CA")
    run("openssl", "req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
        "-keyout", f"{d}/server.key", "-out", f"{d}/server.csr", "-subj", "/CN=localhost")
    (d / "server.ext").write_text("subjectAltName=DNS:localhost,IP:127.0.0.1\nbasicConstraints=CA:FALSE\n")
    run("openssl", "x509", "-req", "-in", f"{d}/server.csr", "-CA", f"{d}/ca.pem", "-CAkey", f"{d}/ca.key",
        "-CAcreateserial", "-out", f"{d}/server.pem", "-days", "30", "-extfile", f"{d}/server.ext")

```

### Run a TLS server

This continues inside the function above. The server wraps its socket with the certificate and answers one connection.

```python {cont=true}
    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(f"{d}/server.pem", f"{d}/server.key")
    server_ctx.set_alpn_protocols(["h2", "http/1.1"])
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()

    def serve() -> None:
        for _ in range(3):
            connection, _ = listener.accept()
            try:
                with server_ctx.wrap_socket(connection, server_side=True) as tls:
                    tls.sendall(b"secure hello")
            except ssl.SSLError:
                pass

    threading.Thread(target=serve, daemon=True).start()
    port = listener.getsockname()[1]

```

### Connect: trusted, untrusted and wrong name

This continues inside the function above. The same server is contacted three ways, to show what verification checks.

```python {cont=true}
    try:                                                        # 1. the default trust store does not know our CA
        with socket.create_connection(("127.0.0.1", port)) as raw:
            ssl.create_default_context().wrap_socket(raw, server_hostname="localhost")
    except ssl.SSLCertVerificationError as error:
        print("1. rejected:", error.verify_message)

    client_ctx = ssl.create_default_context(cafile=f"{d}/ca.pem")           # 2. trust our CA
    client_ctx.set_alpn_protocols(["h2", "http/1.1"])
    with socket.create_connection(("127.0.0.1", port)) as raw:
        with client_ctx.wrap_socket(raw, server_hostname="localhost") as tls:
            print("2. version:", tls.version(), "| cipher starts with TLS_:", tls.cipher()[0].startswith("TLS_"))
            print("   negotiated protocol (ALPN):", tls.selected_alpn_protocol(), "| data:", tls.recv(100))
            certificate = tls.getpeercert()
            print("   subject:", dict(item[0] for item in certificate["subject"]))
            print("   days until expiry:", round((ssl.cert_time_to_seconds(certificate["notAfter"]) - time.time()) / 86400))

    try:                                                        # 3. the right CA, but the wrong host name
        with socket.create_connection(("127.0.0.1", port)) as raw:
            client_ctx.wrap_socket(raw, server_hostname="other.example")
    except ssl.SSLCertVerificationError as error:
        print("3. rejected:", error.verify_message)
```

```text {filename="Output"}
1. rejected: unable to get local issuer certificate
2. version: TLSv1.3 | cipher starts with TLS_: True
   negotiated protocol (ALPN): h2 | data: b'secure hello'
   subject: {'commonName': 'localhost'}
   days until expiry: 30
3. rejected: Hostname mismatch, certificate is not valid for 'other.example'.
```

- **Step 1** fails because the certificate chain ends at an unknown CA. This is correct behavior.
- **Step 2** works: version TLS 1.3, and the client and server agreed on `h2` with the **ALPN** extension.
- **Step 3** fails because the certificate is not valid for `other.example`. The name check stops someone from using a valid certificate of another site.

{{< part "ops" "Certificates in production" >}}

- **Never turn verification off** (`verify=False`, `CERT_NONE`, `curl -k`). The connection is then open to attackers. Fix the cause: a missing intermediate certificate, the wrong host name, or a clock that is wrong.
- **Certificates expire.** An expired certificate stops your service. Automate renewal (for example with Let's Encrypt and `certbot`), and **monitor the days left**.
- **Serve the full chain:** your certificate **plus** the intermediates. Browsers may cope with a missing intermediate, but many API clients do not.
- **Use TLS 1.2 as a minimum,** and follow a maintained recommendation (such as the Mozilla one) for cipher suites.
- **SNI** lets one IP address serve many certificates. A client that does not send the server name may get the wrong certificate.

```bash {norun=true}
openssl s_client -connect example.com:443 -servername example.com </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -dates
curl -vI https://example.com 2>&1 | grep -E "SSL|TLS|subject|expire"
```

| Error | Likely cause | First action |
|---|---|---|
| `unable to get local issuer certificate` | Unknown CA, or a missing intermediate | Serve the full chain, or add the CA to the trust store |
| `Hostname mismatch` | The name in the URL is not in the certificate | Use a name from the certificate, or get a correct certificate |
| `certificate has expired` | The certificate expired, or the clock is wrong | Renew it, and check the system time |

{{< part "impact" "What you can do now" >}}

- Explain what TLS guarantees, and the main steps of the TLS 1.3 handshake.
- Create a test CA and certificate, run a TLS server and verify it from a client.
- Read verification errors, and avoid the shortcut of disabling verification.

{{< callout type="exercise" title="Exercise: Check how long a certificate is still valid" >}}
Write `days_until_expiry(cert, now)` for the dict returned by `getpeercert()`. It reads `cert["notAfter"]` (text like `Jan 13 12:50:42 2027 GMT`), and returns the number of **whole days** left at the time `now` (seconds since 1970). It returns a negative number for an expired certificate. Add `needs_renewal(cert, now, margin=14)`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import ssl

def days_until_expiry(cert: dict, now: float) -> int:
    expires = ssl.cert_time_to_seconds(cert["notAfter"])
    return int((expires - now) // 86400)

def needs_renewal(cert: dict, now: float, margin: int = 14) -> bool:
    return days_until_expiry(cert, now) < margin

cert = {"notAfter": "Jan 13 12:50:42 2027 GMT"}
now = ssl.cert_time_to_seconds("Dec 14 12:50:42 2026 GMT")
assert days_until_expiry(cert, now) == 30
assert needs_renewal(cert, now) is False
later = ssl.cert_time_to_seconds("Jan 05 00:00:00 2027 GMT")
assert days_until_expiry(cert, later) == 8 and needs_renewal(cert, later) is True
assert days_until_expiry(cert, ssl.cert_time_to_seconds("Jan 20 00:00:00 2027 GMT")) < 0
```

</details>

{{< quiz id="tls1" q="What does a client check in a server certificate?" options="That a trusted CA signed it, it is not expired, and the name matches|Only that it exists|The server's IP speed" answer="1" explain="All three checks are needed: trusted issuer, validity period and host name." >}}

**Further reading**

- [RFC 8446: The Transport Layer Security (TLS) Protocol Version 1.3](https://www.rfc-editor.org/rfc/rfc8446)
- [Python Library: ssl](https://docs.python.org/3/library/ssl.html)
- [Mozilla: Server Side TLS recommendations](https://wiki.mozilla.org/Security/Server_Side_TLS)
