---
title: "SMTP"
linkTitle: "SMTP"
description: "Learn how SMTP moves email with a short text dialogue, how the envelope differs from the message headers, and why delivery needs more than a send."
weight: 1
---

{{< part "concept" "Why SMTP matters to a backend developer" >}}

Almost every application sends email: sign-up confirmations, password resets, receipts. **SMTP** (Simple Mail Transfer Protocol) is the protocol that carries a message **from a client to a server, and from server to server**, until it reaches the mailbox provider. Reading mail is a different job (IMAP and POP3, next lesson).

SMTP is a **text dialogue**. The client sends commands, and the server answers with a **three-digit code**:
- `2xx` success, `3xx` "send more" (for example `354` after `DATA`), `4xx` **temporary** failure (try again later), `5xx` **permanent** failure (do not retry).
- `EHLO` introduces the client. `MAIL FROM` and `RCPT TO` set the **envelope**. `DATA` sends the message. `QUIT` ends.

The **envelope** (who the mail is really for) is separate from the **headers** inside the message (`From:`, `To:`, `Subject:`). This is why a **Bcc** recipient can get a copy without appearing in any header: the address is only in an `RCPT TO` command.

Ports: **25** is for server-to-server delivery. **587** is for your application to **submit** mail to a provider, with **STARTTLS** and a login. **465** is submission over TLS from the first byte.

The client names the sender and recipients, then sends the message.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  S-->>C: 220 ready
  C->>S: EHLO client.example
  S-->>C: 250 OK
  C->>S: MAIL FROM and RCPT TO
  S-->>C: 250 OK
  C->>S: DATA, then the message and a lone dot
  S-->>C: 250 queued
  C->>S: QUIT
```

{{< part "code" "Watch a real SMTP dialogue" >}}

This is a small SMTP server that records every command it receives. `smtplib` is the real client from the standard library.

### A scripted SMTP server

A small server that speaks just enough SMTP to receive one message and record the conversation.

```python {output=auto}
import smtplib
import socketserver
import threading
from email.message import EmailMessage

log: list[str] = []
inbox: list[tuple[dict, str]] = []

class Handler(socketserver.StreamRequestHandler):
    def reply(self, text: str) -> None:
        self.wfile.write(text.encode() + b"\r\n")

    def handle(self) -> None:
        envelope = {"from": "", "to": []}
        self.reply("220 localhost ESMTP demo")
        while line := self.rfile.readline():
            command = line.decode().rstrip("\r\n")
            verb = command.split(" ", 1)[0].upper()
            log.append(command if verb != "DATA" else "DATA")
            if verb in ("EHLO", "HELO"):
                self.wfile.write(b"250-localhost\r\n250 8BITMIME\r\n")
            elif verb == "MAIL":
                envelope["from"] = command.split(":", 1)[1].strip(" <>")
                self.reply("250 OK")
            elif verb == "RCPT":
                envelope["to"].append(command.split(":", 1)[1].strip(" <>"))
                self.reply("250 OK")
            elif verb == "DATA":
                self.reply("354 End data with <CR><LF>.<CR><LF>")
                lines = []
                while (text := self.rfile.readline().decode()) != ".\r\n":
                    lines.append(text[1:] if text.startswith("..") else text)   # undo dot-stuffing
                inbox.append((dict(envelope), "".join(lines)))
                self.reply("250 OK queued")
            elif verb == "QUIT":
                self.reply("221 Bye")
                return
            else:
                self.reply("502 Command not implemented")

class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

```

### Send a message with smtplib

The standard client talks to it, and the recorded dialogue shows each command and reply.

```python {cont=true}
server = Server(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

message = EmailMessage()
message["From"] = "app@example.com"
message["To"] = "alice@example.org"
message["Subject"] = "Welcome"
message.set_content("Hello Alice.\n.this line starts with a dot\nBye.")

with smtplib.SMTP("127.0.0.1", server.server_address[1], local_hostname="client.example") as client:
    client.send_message(message, to_addrs=["alice@example.org", "audit@example.com"])   # the second address is a Bcc

server.shutdown()
print("\n".join(log))
envelope, text = inbox[0]
print("envelope:", envelope)
print("To header:", [line for line in text.splitlines() if line.startswith("To:")])
print("dot line arrived intact:", ".this line starts with a dot" in text)
```

```text {filename="Output"}
ehlo client.example
mail FROM:<app@example.com>
rcpt TO:<alice@example.org>
rcpt TO:<audit@example.com>
DATA
QUIT
envelope: {'from': 'app@example.com', 'to': ['alice@example.org', 'audit@example.com']}
To header: ['To: alice@example.org']
dot line arrived intact: True
```

- Every command got a numeric reply. The client followed the order `EHLO`, `MAIL`, `RCPT`, `DATA`, `QUIT`. The library writes the commands in lower case. SMTP command names are not case-sensitive.
- The audit address is in the **envelope** but not in the `To:` header. That is how Bcc works.
- A message line that starts with a dot is **dot-stuffed** (an extra dot is added) so it is not mistaken for the end marker `.`. The library did that, and the server removed it.

{{< part "ops" "Delivering email in production" >}}

- **Do not run your own mail server** unless that is your business. Use a mail provider or an email API. Mail from a new server is often marked as spam.
- **Authenticate your domain.** Publish **SPF** (which servers may send for you), **DKIM** (a signature on each message) and **DMARC** (what to do when checks fail) as DNS records. Without them, large providers may reject or hide your mail.
- **Always use TLS** when submitting mail (`starttls()` on port 587, or `SMTP_SSL` on 465), and never send a password on a plain connection.
- **Handle failures by code class:** retry `4xx` later with growing delays, and stop on `5xx`. Do not send email inside a web request: put it in a **queue** and send from a worker.
- **Bounces and complaints:** remove addresses that bounce permanently, or your reputation drops.
- **Test safely.** Never use real customer addresses in tests. Use a local capture server or a sandbox from your provider.

```bash {norun=true}
dig +short TXT example.com | grep spf                    # the SPF policy of a domain
dig +short MX example.com                                # where mail for the domain is delivered
openssl s_client -starttls smtp -connect smtp.example.com:587   # test STARTTLS by hand
```

| Symptom | Likely cause | First action |
|---|---|---|
| Mail goes to spam | No SPF, DKIM or DMARC, or a new IP address | Publish the records, check the sender reputation |
| `535` authentication failed | Wrong login, or the account needs an app password | Check credentials and the provider's rules |
| `421` or `450` replies | Temporary limit or greylisting | Retry later with backoff |
| `550` user unknown | The address does not exist | Mark the address invalid, do not retry |

{{< part "impact" "What you can do now" >}}

- Read an SMTP dialogue, and explain reply code classes.
- Explain the envelope versus headers, and Bcc.
- Send mail from an application safely: TLS, a queue, retries by code class, and domain authentication.

{{< callout type="exercise" title="Exercise: Parse an SMTP reply" >}}
Write `parse_reply(data)` that takes the bytes of a server reply and returns `(code, texts)`. A reply can span several lines: `250-first` continues, and `250 last` ends it. Raise `ValueError` if the reply is not finished (the last line uses `-`), or if the codes of the lines differ. Add `is_temporary(code)` for `4xx` codes.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def parse_reply(data: bytes) -> tuple[int, list[str]]:
    lines = data.decode().split("\r\n")
    if lines and lines[-1] == "":
        lines.pop()
    if not lines:
        raise ValueError("empty reply")
    codes, texts = set(), []
    for index, line in enumerate(lines):
        if len(line) < 4 or not line[:3].isdigit() or line[3] not in " -":
            raise ValueError(f"bad line: {line!r}")
        codes.add(int(line[:3]))
        texts.append(line[4:])
        last = index == len(lines) - 1
        if (line[3] == " ") != last:
            raise ValueError("reply is not finished" if last else "a final line came too early")
    if len(codes) != 1:
        raise ValueError("codes differ")
    return codes.pop(), texts

def is_temporary(code: int) -> bool:
    return 400 <= code < 500

assert parse_reply(b"250-localhost\r\n250-8BITMIME\r\n250 SIZE 1000\r\n") == (250, ["localhost", "8BITMIME", "SIZE 1000"])
assert parse_reply(b"354 End data with <CR><LF>.<CR><LF>\r\n") == (354, ["End data with <CR><LF>.<CR><LF>"])
for bad in (b"250-more\r\n", b"250-a\r\n251 b\r\n", b"hello\r\n"):
    try:
        parse_reply(bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)
assert is_temporary(451) and not is_temporary(550) and not is_temporary(250)
```

</details>

{{< quiz id="smtp1" q="What should a sender do after a 5xx SMTP reply?" options="Stop and treat it as a permanent failure|Retry at once|Retry forever" answer="1" explain="5xx replies are permanent. 4xx replies are temporary and worth retrying later." >}}

**Further reading**

- [RFC 5321: Simple Mail Transfer Protocol](https://www.rfc-editor.org/rfc/rfc5321)
- [RFC 5322: Internet Message Format](https://www.rfc-editor.org/rfc/rfc5322)
- [Python Library: smtplib](https://docs.python.org/3/library/smtplib.html)
