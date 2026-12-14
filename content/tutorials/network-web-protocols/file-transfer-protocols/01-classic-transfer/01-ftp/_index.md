---
title: "FTP"
linkTitle: "FTP"
description: "Learn how FTP uses a control channel and separate data connections, the difference between active and passive mode, and why plain FTP is unsafe today."
weight: 1
---

{{< part "concept" "Why FTP is different" >}}

**FTP** (File Transfer Protocol) is one of the oldest internet protocols (1971, standardised in RFC 959). It is still found in older business systems, devices and hosting accounts. You may have to read or replace an FTP integration, so you should know how it works.

FTP is special because it uses **two connections**:
- The **control connection** (port 21) carries text commands and replies, like `USER`, `PASS`, `PWD`, `RETR` (download), `STOR` (upload), `QUIT`. Replies are numbered, like SMTP (`230` logged in, `226` transfer done).
- A **data connection** is opened **for each file or listing**. Who opens it depends on the mode:
  - **Active mode:** the client says `PORT` with its own address, and the **server connects back** to the client. This fails behind NAT and firewalls.
  - **Passive mode:** the client says `PASV`, the server opens a **random port** and replies `227 Entering Passive Mode (h1,h2,h3,h4,p1,p2)`, and the **client connects**. The port is `p1 * 256 + p2`. This is the usual mode.

**Plain FTP is not encrypted.** The user name, the password and the files are visible to anyone on the path. **FTPS** adds TLS to FTP. **SFTP** (next lesson) is a different protocol, based on SSH.

FTP uses a control connection for commands and a new data connection for each transfer.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  C->>S: control connection, port 21
  C->>S: PASV
  S-->>C: 227 address and data port
  C->>S: RETR file
  C-->>S: opens the data connection
  S-->>C: file bytes on the data connection
  S-->>C: 226 Transfer complete
```

{{< part "code" "Watch the control commands" >}}

This small FTP server supports login, passive mode and download. `ftplib` is the standard client.

### A scripted FTP server

A small server handles the control commands and sends a file over a second connection.

```python {output=auto}
import ftplib
import socket
import socketserver
import threading

FILES = {"report.txt": b"quarterly numbers\n"}
seen: list[str] = []

class Handler(socketserver.StreamRequestHandler):
    def send(self, text: str) -> None:
        self.wfile.write(text.encode() + b"\r\n")

    def handle(self) -> None:
        passive: socket.socket | None = None
        self.send("220 demo FTP ready")
        while line := self.rfile.readline():
            command, _, arg = line.decode().rstrip("\r\n").partition(" ")
            command = command.upper()
            seen.append(f"{command} {arg}".strip())
            if command == "USER":
                self.send("331 Password required")
            elif command == "PASS":
                self.send("230 Logged in")
            elif command == "TYPE":
                self.send("200 Type set")
            elif command == "PWD":
                self.send('257 "/" is the current directory')
            elif command == "PASV":
                passive = socket.socket()
                passive.bind(("127.0.0.1", 0))
                passive.listen(1)
                port = passive.getsockname()[1]
                self.send(f"227 Entering Passive Mode (127,0,0,1,{port >> 8},{port & 255})")
            elif command == "RETR" and passive:
                self.send("150 Opening data connection")
                data, _ = passive.accept()
                data.sendall(FILES[arg])
                data.close()
                passive.close()
                self.send("226 Transfer complete")
            elif command == "QUIT":
                self.send("221 Goodbye")
                return
            else:
                self.send("502 Not implemented")

class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

```

### Download with ftplib

The standard client logs in and retrieves the file.

```python {cont=true}
server = Server(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

ftp = ftplib.FTP(timeout=5)
print(ftp.connect("127.0.0.1", server.server_address[1]))
print(ftp.login("alice", "s3cret"))
chunks: list[bytes] = []
ftp.retrbinary("RETR report.txt", chunks.append)
print("downloaded:", b"".join(chunks))
ftp.quit()
server.shutdown()
print("commands on the control connection:")
for entry in seen:
    print("  ", entry)
```

```text {filename="Output"}
220 demo FTP ready
230 Logged in
downloaded: b'quarterly numbers\n'
commands on the control connection:
   USER alice
   PASS s3cret
   TYPE I
   PASV
   RETR report.txt
   QUIT
```

- The password `s3cret` crossed the network as the text `PASS s3cret`. Anyone who can read the traffic can read it.
- `retrbinary` sent `TYPE I` (binary mode), then `PASV`, then `RETR`. The file itself came on a **second connection**, to the port that the server announced.

{{< part "ops" "Handling FTP in real systems" >}}

- **Avoid plain FTP** for anything that matters. Use **SFTP** or **FTPS**, or an object store (S3 compatible) with signed URLs.
- **Firewalls and NAT** are the common problem: the data port is random. Servers must have a **fixed passive port range**, and the firewall must allow it. Behind NAT, the server must announce its **public address** in the `PASV` reply.
- **Use binary mode** (`TYPE I`) for files that are not text. ASCII mode changes line endings and breaks binary files.
- **Anonymous FTP** and weak accounts are often attacked. Lock users to their home directory (chroot), and log every login.
- **Check what arrived.** FTP has no built-in integrity check. Compare sizes or checksums, and upload to a temporary name, then rename when the upload is complete, so that other programs never read a half-written file.
- **FTPS has two forms:** *explicit* (`AUTH TLS` on port 21) and *implicit* (TLS from the start, port 990). In Python: `ftplib.FTP_TLS`, then `prot_p()` to protect the data connection as well.

| Symptom | Likely cause | First action |
|---|---|---|
| Login works, but listing hangs | The data connection is blocked | Use passive mode, open the passive port range |
| The client connects to a private address | The server announces its internal address | Configure the public address for passive mode |
| An image is corrupt after download | ASCII transfer mode | Use binary mode |
| Another job reads a partial file | The file is read during the upload | Upload to a temporary name, then rename |

{{< part "impact" "What you can do now" >}}

- Explain the control and data connections, and active versus passive mode.
- Read an FTP command session, and decode a `227` reply.
- Decide when FTP is acceptable, and plan a move to SFTP, FTPS or object storage.

{{< callout type="exercise" title="Exercise: Parse a PASV reply" >}}
Write `parse_pasv(reply)` that takes a line like `227 Entering Passive Mode (192,168,1,20,19,137)` and returns `("192.168.1.20", 5001)`. Raise `ValueError` if the reply is not a `227` or the numbers are not valid (six numbers, each from 0 to 255). Add `format_pasv(host, port)` that builds such a reply.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import re

def parse_pasv(reply: str) -> tuple[str, int]:
    if not reply.startswith("227"):
        raise ValueError("not a 227 reply")
    match = re.search(r"\((\d+(?:,\d+){5})\)", reply)
    if not match:
        raise ValueError("no address in the reply")
    numbers = [int(n) for n in match.group(1).split(",")]
    if any(n > 255 for n in numbers):
        raise ValueError("number out of range")
    return ".".join(map(str, numbers[:4])), numbers[4] * 256 + numbers[5]

def format_pasv(host: str, port: int) -> str:
    return f"227 Entering Passive Mode ({host.replace('.', ',')},{port >> 8},{port & 255})"

assert parse_pasv("227 Entering Passive Mode (192,168,1,20,19,137)") == ("192.168.1.20", 5001)
assert format_pasv("192.168.1.20", 5001) == "227 Entering Passive Mode (192,168,1,20,19,137)"
assert parse_pasv(format_pasv("10.0.0.5", 40000)) == ("10.0.0.5", 40000)
for bad in ("200 OK", "227 Entering Passive Mode (1,2,3,4,5)", "227 Entering Passive Mode (1,2,3,4,5,300)"):
    try:
        parse_pasv(bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)
```

</details>

{{< quiz id="ftp1" q="In passive mode, who opens the data connection?" options="The client connects to a port the server announced|The server connects to the client|Nobody, data uses the control connection" answer="0" explain="The PASV reply gives an address and port, and the client connects to it." >}}

**Further reading**

- [RFC 959: File Transfer Protocol](https://www.rfc-editor.org/rfc/rfc959)
- [Python Library: ftplib](https://docs.python.org/3/library/ftplib.html)
- [RFC 4217: Securing FTP with TLS](https://www.rfc-editor.org/rfc/rfc4217)
