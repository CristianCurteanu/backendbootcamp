---
title: "POP3"
linkTitle: "POP3"
description: "Learn how POP3 downloads mail from a server with a small set of commands, how it differs from IMAP, and when its simple model is still a good fit."
weight: 2
---

{{< part "concept" "Why POP3 is still around" >}}

**POP3** (Post Office Protocol, version 3) is the simpler way to read mail: the client **connects, downloads the messages, and (usually) deletes them from the server**. After that the mail lives on one device. It was made for the time when people dialed in, and it is still used by simple tools and by systems that must **collect mail into an application**.

Compare with IMAP:
- **POP3:** one mailbox (no folders), commands are few, and messages are **downloaded**. Flags and folders are not shared between devices.
- **IMAP:** many folders, flags and searching **on the server**, made for several devices.

How it works:
- Server replies start with `+OK` or `-ERR`. There are no tags or codes.
- Commands: `USER`, `PASS`, `STAT` (count and total size), `LIST` (size of each message), `RETR n` (get message n), `DELE n` (mark for deletion), `QUIT`.
- **Multi-line replies** (such as `LIST` and `RETR`) end with a line that holds only a dot. A message line that starts with a dot has a second dot added (**byte-stuffing**).
- Deleted messages are **removed only after `QUIT`**. If the connection breaks first, they stay.

The client downloads the messages, then the server deletes them.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: USER and PASS
  C->>S: STAT, LIST
  C->>S: RETR 1
  S-->>C: message, then a lone dot
  C->>S: DELE 1
  C->>S: QUIT
  Note over S: deletion is applied now
```

{{< part "code" "Download and delete" >}}

```python {output=auto}
import poplib
import socketserver
import threading

MAILBOX = {1: "Subject: One\r\n\r\nFirst.\r\n.a dotted line\r\n", 2: "Subject: Two\r\n\r\nSecond.\r\n"}
log: list[str] = []

class Handler(socketserver.StreamRequestHandler):
    def send(self, text: str) -> None:
        self.wfile.write(text.encode() + b"\r\n")

    def handle(self) -> None:
        deleted: set[int] = set()
        self.send("+OK POP3 ready")
        while line := self.rfile.readline():
            command, _, arg = line.decode().rstrip("\r\n").partition(" ")
            command = command.upper()
            log.append(command)
            live = {n: m for n, m in MAILBOX.items() if n not in deleted}
            if command in ("USER", "PASS"):
                self.send("+OK")
            elif command == "STAT":
                self.send(f"+OK {len(live)} {sum(len(m) for m in live.values())}")
            elif command == "LIST":
                self.send("+OK")
                for number, text in live.items():
                    self.send(f"{number} {len(text)}")
                self.send(".")
            elif command == "RETR":
                self.send("+OK")
                for text_line in MAILBOX[int(arg)].split("\r\n")[:-1]:
                    self.send("." + text_line if text_line.startswith(".") else text_line)     # byte-stuffing
                self.send(".")
            elif command == "DELE":
                deleted.add(int(arg))
                self.send("+OK marked")
            elif command == "QUIT":
                self.send("+OK bye")
                log.append(f"(server removes {sorted(deleted)})")
                return
            else:
                self.send("-ERR unknown command")

class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

server = Server(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

box = poplib.POP3("127.0.0.1", server.server_address[1])
box.user("alice")
box.pass_("secret")
print("STAT:", box.stat())
print("LIST:", box.list()[1])
response, lines, octets = box.retr(1)
print("message 1 lines:", [line.decode() for line in lines])
box.dele(1)
box.quit()
server.shutdown()
print("server saw:", log)
```

```text {filename="Output"}
STAT: (2, 65)
LIST: [b'1 40', b'2 25']
message 1 lines: ['Subject: One', '', 'First.', '.a dotted line']
server saw: ['USER', 'PASS', 'STAT', 'LIST', 'RETR', 'DELE', 'QUIT', '(server removes [1])']
```

- `poplib` removed the extra dot from `.a dotted line`.
- The delete takes effect when the client sends `QUIT`.

{{< part "ops" "Using POP3 well" >}}

- **Use TLS:** port **995** (`poplib.POP3_SSL`). Port 110 is plain text.
- **Do not delete before you have stored the message.** Save the message safely first, then send `DELE`, then `QUIT`. If your program crashes in between, you may get the message twice, so make processing **idempotent** with the `UIDL` command (a unique ID per message) and a list of IDs that you have handled.
- **Leave a copy on the server** when several clients read the same box. POP3 has no shared read flags.
- **Large mailboxes are slow:** `RETR` moves the whole message. Use `TOP n 0` to get only the headers.
- **Providers limit or disable POP3.** Check the provider's rules and use OAuth or app passwords.
- For new designs that need an inbox, a **provider API** or **IMAP** usually fits better.

| Symptom | Likely cause | First action |
|---|---|---|
| The same mail is downloaded again | Mail was not deleted, or `QUIT` was never sent | Track `UIDL` values, always end with `QUIT` |
| Message lost after a crash | Deleted before it was saved | Save first, then delete |
| `-ERR` after `PASS` | Wrong login, or the mailbox is locked by another session | Check the credentials, close other sessions |

{{< part "impact" "What you can do now" >}}

- Explain the POP3 model and choose between POP3 and IMAP.
- Read the `STAT`, `LIST`, `RETR` and `DELE` conversation, and handle byte-stuffing.
- Build a safe collector: TLS, save before delete, and use `UIDL` to avoid duplicates.

{{< callout type="exercise" title="Exercise: Read a multi-line POP3 response" >}}
Write `read_multiline(lines)` that takes a list of lines (without the line ends) and returns the lines of the response **up to the final lone dot**, with byte-stuffing removed (`..text` becomes `.text`). Raise `ValueError` when the end marker is missing. Add `parse_list(lines)` that turns `["1 120", "2 80"]` into `{1: 120, 2: 80}`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def read_multiline(lines: list[str]) -> list[str]:
    result = []
    for line in lines:
        if line == ".":
            return result
        result.append(line[1:] if line.startswith("..") else line)
    raise ValueError("missing end marker")

def parse_list(lines: list[str]) -> dict[int, int]:
    return {int(number): int(size) for number, size in (line.split() for line in lines)}

assert read_multiline(["Subject: x", "", "..hidden", "text", "."]) == ["Subject: x", "", ".hidden", "text"]
assert read_multiline(["."]) == []
assert read_multiline(["a", ".", "ignored"]) == ["a"]
try:
    read_multiline(["a", "b"])
except ValueError:
    pass
else:
    raise AssertionError("expected an error")
assert parse_list(["1 120", "2 80"]) == {1: 120, 2: 80}
assert sum(parse_list(["1 120", "2 80"]).values()) == 200
```

</details>

{{< quiz id="pop1" q="When does a POP3 server remove messages marked with DELE?" options="After the client sends QUIT|At once|After 24 hours" answer="0" explain="Deletions are applied when the session ends normally with QUIT." >}}

**Further reading**

- [RFC 1939: Post Office Protocol, Version 3](https://www.rfc-editor.org/rfc/rfc1939)
- [Python Library: poplib](https://docs.python.org/3/library/poplib.html)
- [RFC 8314: Use of TLS for Email Submission and Access](https://www.rfc-editor.org/rfc/rfc8314)
