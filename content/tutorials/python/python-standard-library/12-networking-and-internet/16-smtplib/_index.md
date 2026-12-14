---
title: 'SMTP protocol client'
description: 'Send email with smtplib and EmailMessage. Use STARTTLS or SSL, authenticate safely, handle errors and avoid header injection.'
linkTitle: 'SMTP protocol client'
weight: 16
---

{{< part "concept" "Why smtplib" >}}

**SMTP** is the protocol that sends mail. The **smtplib** module is the client. You build the message with `email.message.EmailMessage` (the previous lessons), then hand it to an SMTP server, such as your company mail server or a mail API provider.

Use a real mail service for production mail (password resets, receipts). Sending from your own server often ends in the spam folder.

{{< part "code" "Build and send a message" >}}

Building the message needs no server:

```python {output=auto}
from email.message import EmailMessage

message = EmailMessage()
message["From"] = "noreply@example.com"
message["To"] = "ana@example.com"
message["Subject"] = "Password reset"
message.set_content("Open this link to reset your password: https://example.com/reset/abc")

print(message["To"], len(message.as_bytes()) > 0)
```

```text {filename="Output"}
ana@example.com True
```

Sending needs a server, so it is not run here:

```python {norun=true}
import os
import smtplib
import ssl

context = ssl.create_default_context()
with smtplib.SMTP("smtp.example.com", 587, timeout=15) as server:
    server.starttls(context=context)          # encrypt the connection
    server.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
    server.send_message(message)
```

Default ports:

```python {output=auto}
import smtplib

print(smtplib.SMTP_PORT, smtplib.SMTP_SSL_PORT)
```

```text {filename="Output"}
25 465
```

- Port **587** with `starttls()` is the standard for sending mail. Port **465** uses `SMTP_SSL` (encrypted from the start).
- `send_message(msg)` reads the From and To headers for you.
- Always pass an `ssl` context from `create_default_context()`, so the certificate is checked.

{{< part "ops" "Pitfalls and checks" >}}

- Authenticate **after** `starttls()`. If you log in first, the password is sent in clear text.
- Catch `smtplib.SMTPException` and its subclasses, for example `SMTPAuthenticationError` and `SMTPRecipientsRefused`.
- Never put user text with line breaks in headers. `EmailMessage` blocks this, so do not bypass it.
- Do not send mail inside a web request. Put it in a background job with retries.
- Keep the password in environment variables or a secrets manager.

| Error | Likely cause | First action |
|---|---|---|
| `SMTPAuthenticationError` | Wrong login or app password | Check the credentials |
| `SMTPServerDisconnected` | Time-out, or TLS mismatch | Check port and `starttls` |
| `SMTPRecipientsRefused` | Address rejected | Validate and log the address |

{{< part "impact" "What you can do now" >}}

- Send mail over an encrypted connection.
- Handle the common SMTP errors.
- Keep mail sending out of the request path.

{{< quiz id="smtp1" q="When do you call login() with starttls?" options="Before starttls|After starttls|Never" answer="2" explain="Log in only after the connection is encrypted." >}}
