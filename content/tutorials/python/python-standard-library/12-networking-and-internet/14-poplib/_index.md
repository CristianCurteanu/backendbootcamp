---
title: 'POP3 protocol client'
description: 'Read mail from a POP3 server with poplib, see why IMAP or an API is usually better, and use POP3_SSL for safe connections.'
linkTitle: 'POP3 protocol client'
weight: 14
---

{{< part "concept" "Why poplib" >}}

**POP3** downloads e-mail from a server, and usually deletes it there. The **poplib** module is a POP3 client. It is simple, but it has no folders and no search, so most new systems use **IMAP** (next lesson) or a provider API (Gmail, Microsoft Graph).

Use POP3 only when the mail provider offers nothing else.

{{< part "code" "List and read messages" >}}

This code needs a mail server, so it is not run here.

```python {norun=true}
import os
import poplib
from email import message_from_bytes, policy

box = poplib.POP3_SSL("pop.example.com", timeout=15)
box.user(os.environ["MAIL_USER"])
box.pass_(os.environ["MAIL_PASSWORD"])

count, size = box.stat()
print(count, "messages,", size, "bytes")

for number in range(1, min(count, 3) + 1):
    _response, lines, _octets = box.retr(number)
    message = message_from_bytes(b"\r\n".join(lines), policy=policy.default)
    print(message["Subject"])
box.quit()
```

Default ports, no server needed:

```python {output=auto}
import poplib

print(poplib.POP3_PORT, poplib.POP3_SSL_PORT)
```

```text {filename="Output"}
110 995
```

- `POP3_SSL` uses TLS on port 995. Plain `POP3` (port 110) sends passwords in the clear.
- `retr(n)` gets message number `n`. Parse it with the `email` package.
- Numbers start at `1`.

{{< part "ops" "Pitfalls and checks" >}}

- Do not call `dele()` until you have saved the message. Deletion is applied when you call `quit()`.
- Never print passwords or full message bodies in logs.
- Wrap the session in `try/finally` and call `quit()`. An open session can lock the mailbox.
- Mail from outside is untrusted input. Do not open attachments automatically.

| Need | Use |
|---|---|
| Read mail, keep folders | `imaplib` |
| Read mail from Gmail or Microsoft | The provider API |
| Send mail | `smtplib` |

{{< part "impact" "What you can do now" >}}

- Read the structure of a POP3 session.
- Open a safe `POP3_SSL` connection.
- Decide when IMAP or an API is better.

{{< quiz id="pop1" q="Which class gives an encrypted POP3 connection?" options="POP3|POP3_SSL|POP3_PLAIN" answer="2" explain="`POP3_SSL` uses TLS on port 995." >}}
