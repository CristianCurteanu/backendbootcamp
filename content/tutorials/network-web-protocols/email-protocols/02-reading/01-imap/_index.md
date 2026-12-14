---
title: "IMAP"
linkTitle: "IMAP"
description: "Learn how IMAP keeps mail on the server and lets many devices share one mailbox, how commands are tagged, and how to search and fetch messages in code."
weight: 1
---

{{< part "concept" "Why IMAP" >}}

You read mail on a phone, a laptop and in a browser, and you expect to see the same folders, and the same read and unread marks everywhere. **IMAP** (Internet Message Access Protocol) makes this possible because **the mail stays on the server**. Clients ask the server to search, list or fetch messages, and to change flags.

How a session works:
- A connection is in a **state**: not authenticated, authenticated, **selected** (a mailbox is open), logout.
- Every client command starts with a **tag** that the client chooses (`a1`, `a2`). The server answers with **untagged** lines starting with `*` (data), and finishes with a **tagged** line (`a2 OK ...`, `NO` or `BAD`). The tag lets a client match answers to commands.
- Useful commands: `LOGIN`, `SELECT` (open a mailbox), `SEARCH` (find message numbers), `FETCH` (get parts of a message), `STORE` (change flags such as `\Seen`), `LOGOUT`.
- Messages have **flags** (`\Seen`, `\Answered`, `\Flagged`, `\Deleted`) and a unique **UID** that stays stable, while **sequence numbers** change when messages are removed.

You can fetch only the headers, or only one attachment, without downloading everything. This saves data on slow links.

The mail stays on the server, and every device sees the same state.

```mermaid
flowchart LR
  S["Mail server: folders, flags, messages"]
  P["Phone"] <--> S
  L["Laptop"] <--> S
  W["Webmail"] <--> S
```

{{< part "code" "A client and a small server" >}}

The server below understands just enough IMAP for `imaplib`: capability, login, select, search, fetch and logout.

### A scripted IMAP server

A small server answers LOGIN, SELECT, SEARCH, FETCH and LOGOUT from an in-memory mailbox.

```python {output=auto}
import imaplib
import socketserver
import threading

MESSAGES = {
    1: ("Hello", "From: bob@example.org\r\nSubject: Hello\r\n\r\nHi there.\r\n", True),
    2: ("Invoice 42", "From: shop@example.org\r\nSubject: Invoice 42\r\n\r\nPay soon.\r\n", False),
}
log: list[str] = []

class Handler(socketserver.StreamRequestHandler):
    def send(self, text: str) -> None:
        self.wfile.write(text.encode() + b"\r\n")

    def handle(self) -> None:
        self.send("* OK IMAP4rev1 ready")
        while line := self.rfile.readline():
            text = line.decode().rstrip("\r\n")
            tag, _, rest = text.partition(" ")
            command, _, args = rest.partition(" ")
            log.append(f"{command.upper()}")
            command = command.upper()
            if command == "CAPABILITY":
                self.send("* CAPABILITY IMAP4rev1")
                self.send(f"{tag} OK CAPABILITY completed")
            elif command == "LOGIN":
                self.send(f"{tag} OK LOGIN completed")
            elif command == "SELECT":
                self.send(f"* {len(MESSAGES)} EXISTS")
                self.send(f"{tag} OK [READ-WRITE] SELECT completed")
            elif command in ("SEARCH", "UID"):
                unseen = [str(n) for n, (_, _, seen) in MESSAGES.items() if not seen]
                self.send("* SEARCH " + " ".join(unseen))
                self.send(f"{tag} OK SEARCH completed")
            elif command == "FETCH":
                number = int(args.split()[0])
                header = MESSAGES[number][1].split("\r\n\r\n")[0] + "\r\n\r\n"
                self.wfile.write(f"* {number} FETCH (BODY[HEADER] {{{len(header)}}}\r\n".encode() + header.encode() + b")\r\n")
                self.send(f"{tag} OK FETCH completed")
            elif command == "LOGOUT":
                self.send("* BYE")
                self.send(f"{tag} OK LOGOUT completed")
                return
            else:
                self.send(f"{tag} BAD unknown command")

class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

```

### Read mail with imaplib

The standard client logs in, lists messages and fetches one.

```python {cont=true}
server = Server(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

mail = imaplib.IMAP4("127.0.0.1", server.server_address[1])
print(mail.login("alice", "secret")[0])
status, data = mail.select("INBOX")
print("messages in INBOX:", data[0].decode())
status, data = mail.search(None, "UNSEEN")
unread = data[0].split()
print("unread message numbers:", [int(n) for n in unread])
status, data = mail.fetch(unread[0], "(BODY[HEADER])")
print(data[0][1].decode().splitlines()[1])
mail.logout()
server.shutdown()
print("commands seen by the server:", log)
```

```text {filename="Output"}
OK
messages in INBOX: 2
unread message numbers: [2]
Subject: Invoice 42
commands seen by the server: ['CAPABILITY', 'LOGIN', 'SELECT', 'SEARCH', 'FETCH', 'LOGOUT']
```

- The client got **only the header** of the unread message. The body was never sent.
- `imaplib` created the tags for you. The server answered each command with a tagged `OK`.

{{< part "ops" "Using IMAP in applications" >}}

- **Use TLS:** port **993** (TLS from the start) or **143** with `STARTTLS`. Use `imaplib.IMAP4_SSL` in Python. Never send a password in clear text.
- **Prefer OAuth 2.0** (`AUTHENTICATE XOAUTH2`) or app passwords. Large providers are turning off plain password login.
- **Use UIDs** (`UID SEARCH`, `UID FETCH`) when you keep references between runs. Sequence numbers change when messages are expunged.
- **Fetch little:** ask for headers or for one part (`BODY.PEEK[HEADER]`). `BODY[...]` marks the message as read, `BODY.PEEK[...]` does not.
- **Mailboxes are shared state.** If a program marks mail `\Seen` or deletes it, the user sees this. Test on a spare mailbox.
- **Long waits:** the `IDLE` command lets the server push new-mail notices, so you do not poll every few seconds.
- **Time-outs and reconnects:** servers close idle connections. Handle `imaplib.IMAP4.abort` and reconnect.

| Symptom | Likely cause | First action |
|---|---|---|
| `LOGIN failed` | Password login disabled, or two-factor is on | Use an app password or OAuth |
| Messages become "read" after a script runs | `BODY[...]` instead of `BODY.PEEK[...]` | Use `PEEK` |
| Wrong message after a delete | Stored a sequence number | Store and use UIDs |

{{< part "impact" "What you can do now" >}}

- Explain why IMAP suits several devices, and how tags, untagged data and flags work.
- Log in, select a mailbox, search and fetch only headers with `imaplib`.
- Avoid common problems: plain logins, sequence numbers and unintended read marks.

{{< callout type="exercise" title="Exercise: Parse an IMAP command line" >}}
Write `parse_command(line)` that returns `(tag, command, args)`. The tag stays as given, the command is upper case, and arguments in double quotes may contain spaces. `a1 login "ann smith" "p w"` gives `("a1", "LOGIN", ["ann smith", "p w"])`. Raise `ValueError` if there is no command, or if a quote is not closed.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import shlex

def parse_command(line: str) -> tuple[str, str, list[str]]:
    try:
        parts = shlex.split(line.strip())
    except ValueError as error:
        raise ValueError("unbalanced quotes") from error
    if len(parts) < 2:
        raise ValueError("a tag and a command are required")
    return parts[0], parts[1].upper(), parts[2:]

assert parse_command('a1 login "ann smith" "p w"') == ("a1", "LOGIN", ["ann smith", "p w"])
assert parse_command("a2 SELECT INBOX\r\n") == ("a2", "SELECT", ["INBOX"])
assert parse_command("a3 logout") == ("a3", "LOGOUT", [])
for bad in ("a4", '', 'a5 LOGIN "open'):
    try:
        parse_command(bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)
```

</details>

{{< quiz id="imap1" q="Why use UIDs and not sequence numbers between sessions?" options="Sequence numbers change when messages are removed|UIDs are shorter|Sequence numbers are encrypted" answer="0" explain="A UID stays the same for a message, but sequence numbers shift after an expunge." >}}

**Further reading**

- [RFC 9051: IMAP4rev2](https://www.rfc-editor.org/rfc/rfc9051)
- [Python Library: imaplib](https://docs.python.org/3/library/imaplib.html)
- [RFC 3501: IMAP4rev1](https://www.rfc-editor.org/rfc/rfc3501)
