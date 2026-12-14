---
title: 'IMAP4 protocol client'
description: 'Read and search mail with imaplib over IMAP4_SSL. Select folders, search by criteria, fetch messages and parse them safely.'
linkTitle: 'IMAP4 protocol client'
weight: 15
---

{{< part "concept" "Why imaplib" >}}

**IMAP** keeps mail on the server and gives you folders, flags (read, starred) and search. The **imaplib** module is the IMAP client. Use it for tools that read a mailbox: support inboxes, report processors, e-mail archives.

For Gmail and Microsoft 365, an official API is often better because they are moving away from passwords for IMAP.

{{< part "code" "Search and fetch" >}}

This code needs a mail server, so it is not run here.

```python {norun=true}
import imaplib
import os
from email import message_from_bytes, policy

with imaplib.IMAP4_SSL("imap.example.com", timeout=15) as imap:
    imap.login(os.environ["MAIL_USER"], os.environ["MAIL_PASSWORD"])
    imap.select("INBOX", readonly=True)

    status, data = imap.search(None, "UNSEEN", "FROM", '"billing@example.com"')
    for number in data[0].split()[:3]:
        status, parts = imap.fetch(number, "(RFC822)")
        message = message_from_bytes(parts[0][1], policy=policy.default)
        print(message["Subject"])
```

Parsing a fetched message needs no server:

```python {output=auto}
import imaplib
from email import message_from_bytes, policy

raw = b"From: billing@example.com\r\nSubject: Invoice 42\r\n\r\nPlease pay."
message = message_from_bytes(raw, policy=policy.default)
print(message["Subject"], "|", message.get_content().strip())
print(imaplib.IMAP4_SSL_PORT)
```

```text {filename="Output"}
Invoice 42 | Please pay.
993
```

- `IMAP4_SSL` uses TLS on port 993.
- `select("INBOX", readonly=True)` stops you from changing flags by accident.
- `search(None, criteria...)` returns message numbers. Criteria are words like `UNSEEN`, `SINCE 01-Dec-2026`, `FROM`.
- `fetch(number, "(RFC822)")` returns the full raw message.

{{< part "ops" "Pitfalls and checks" >}}

- Each reply is `(status, data)`. Check that `status == "OK"` before you use `data`.
- Message numbers can change. For stable references, use UIDs: `imap.uid("SEARCH", ...)`.
- Quote search values that contain spaces or special characters.
- Call `logout()` (or use `with`). Servers limit the number of open sessions.
- Use app passwords or OAuth tokens. Never put a real password in code.

{{< part "impact" "What you can do now" >}}

- Search a mailbox and fetch messages.
- Parse raw messages with the `email` package.
- Use read-only mode and UIDs for safe automation.

{{< quiz id="imap1" q="Which option stops you from changing flags when you select a folder?" options="safe=True|readonly=True|lock=True" answer="2" explain="`select(folder, readonly=True)` opens the folder without write access." >}}
