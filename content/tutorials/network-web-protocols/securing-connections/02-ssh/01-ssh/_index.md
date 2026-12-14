---
title: "SSH"
linkTitle: "SSH"
description: "Learn how SSH gives safe remote access with key-based login and tunnels, how keys and host verification work, and how to harden a server."
weight: 1
---

{{< part "concept" "Why SSH" >}}

To manage a server you need a shell on it, often from far away. Old tools (`telnet`, `rsh`) sent everything, including passwords, in clear text. **SSH** (Secure Shell) replaces them with an **encrypted** channel. It also does file transfer (SFTP, SCP) and **port forwarding** (tunnels).

How SSH proves identities:
- **The server proves itself** with a **host key**. The first time you connect, you accept its fingerprint, and the client stores it in `~/.ssh/known_hosts`. If the key later changes, the client **warns you**: this may be an attack.
- **You prove yourself** with a **key pair**, better than a password. The **private key** stays on your machine. The **public key** goes into `~/.ssh/authorized_keys` on the server. The server sends a random challenge, and your client signs it with the private key.

Why keys are better than passwords: they cannot be guessed by trying common passwords, and the secret never travels to the server.

**Tunnels** forward a port through the encrypted connection. For example `ssh -L 5432:db.internal:5432 bastion` makes the database on a private network available on `localhost:5432`.

The client checks the host key, then proves its identity with a key pair.

```mermaid
sequenceDiagram
  participant C as Client
  participant S as Server
  S-->>C: host key
  Note over C: compare with known_hosts
  C->>S: public key offer
  S-->>C: challenge
  C->>S: signature made with the private key
  S-->>C: access granted
```

{{< part "code" "Create a key, and build a tunnel" >}}

`ssh-keygen` creates a key pair. This example makes one in a temporary folder.

```python {output=auto}
import base64
import os
import stat
import subprocess
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:
    key = Path(folder, "id_demo")
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "demo@example", "-f", str(key)], check=True)

    print("private key mode:", oct(stat.S_IMODE(key.stat().st_mode)))
    public = key.with_suffix(".pub").read_text().split()
    print("public key line has 3 parts:", len(public) == 3, "| type:", public[0], "| comment:", public[2])

    blob = base64.b64decode(public[1])                       # the public key blob starts with the key type
    type_length = int.from_bytes(blob[:4], "big")
    print("type stored inside the blob:", blob[4:4 + type_length].decode())

    fingerprint = subprocess.run(["ssh-keygen", "-lf", str(key.with_suffix(".pub"))], capture_output=True, text=True).stdout
    print("fingerprint format:", fingerprint.split()[1].startswith("SHA256:"))
```

```text {filename="Output"}
private key mode: 0o600
public key line has 3 parts: True | type: ssh-ed25519 | comment: demo@example
type stored inside the blob: ssh-ed25519
fingerprint format: True
```

- The **private key** file must be readable only by you (`600`). SSH refuses to use it otherwise.
- The **public key** line is `type base64-key comment`. This is the line you add to `authorized_keys`.

A tunnel is a forwarder: it accepts a connection on one port and **copies bytes** to another place. This is what `ssh -L` does inside an encrypted channel. Here is the idea without encryption:

```python {output=auto}
import socket
import threading

def pipe(source: socket.socket, target: socket.socket) -> None:
    while data := source.recv(4096):
        target.sendall(data)
    target.shutdown(socket.SHUT_WR)

def forward(listener: socket.socket, target_address: tuple[str, int]) -> None:
    client, _ = listener.accept()
    upstream = socket.create_connection(target_address)
    threading.Thread(target=pipe, args=(client, upstream), daemon=True).start()
    pipe(upstream, client)

private_service = socket.socket()                      # a service that is "not reachable" directly
private_service.bind(("127.0.0.1", 0))
private_service.listen()
threading.Thread(target=lambda: (lambda c: c[0].sendall(b"secret: " + c[0].recv(100)))(private_service.accept()), daemon=True).start()

entrance = socket.socket()                             # the local end of the tunnel
entrance.bind(("127.0.0.1", 0))
entrance.listen()
threading.Thread(target=forward, args=(entrance, private_service.getsockname()), daemon=True).start()

with socket.create_connection(entrance.getsockname(), timeout=5) as client:
    client.sendall(b"hello through the tunnel")
    client.shutdown(socket.SHUT_WR)
    print(client.recv(100))
```

```text {filename="Output"}
b'secret: hello through the tunnel'
```

{{< part "ops" "Safe SSH use" >}}

- **Permissions:** `~/.ssh` must be `700`, private keys `600`, and `authorized_keys` not writable by others. Wrong modes make SSH ignore keys.
- **Check host keys.** Do not blindly answer "yes" for new hosts, and never delete the warning by editing `known_hosts` without finding out **why** the key changed.
- **Harden the server** (`/etc/ssh/sshd_config`): `PasswordAuthentication no`, `PermitRootLogin no`, allow only the needed users (`AllowUsers`), and keep OpenSSH updated. Tools like `fail2ban` slow brute-force attempts.
- **Protect private keys** with a passphrase and an `ssh-agent`. Use **agent forwarding** (`-A`) only with hosts you trust: a root user on the remote host can use your forwarded agent. Prefer **jump hosts** (`ssh -J bastion target`).
- **Tunnels bypass firewalls.** They are useful and also a way to hide traffic. Log and limit who may create them (`AllowTcpForwarding`).
- **Rotate and remove keys** when people leave.

```bash {norun=true}
ssh-copy-id -i ~/.ssh/id_ed25519.pub user@server          # install your public key
ssh -J bastion.example.com user@10.0.0.5                  # jump through a bastion host
ssh -L 5432:db.internal:5432 user@bastion.example.com     # local port forward
sshd -T | grep -E "passwordauthentication|permitrootlogin" # the effective server settings
```

| Symptom | Likely cause | First action |
|---|---|---|
| `Permission denied (publickey)` | Key not installed, wrong user, or wrong modes | `ssh -v`, check `~/.ssh` modes and `authorized_keys` |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` | Server was rebuilt, or an attack | Verify the new fingerprint through another channel before you update `known_hosts` |
| Connection drops when idle | NAT or firewall time-out | Set `ServerAliveInterval 30` |

{{< part "impact" "What you can do now" >}}

- Explain how SSH proves the server and the user, and why keys beat passwords.
- Create a key pair, read the public key format, and explain a tunnel.
- Harden SSH with safe modes, host key checks, no passwords and careful forwarding.

{{< callout type="exercise" title="Exercise: Validate an authorized_keys line" >}}
Write `check_public_key(line)` that returns `True` only if: the line has at least two parts, the key type is one of `ssh-ed25519`, `ecdsa-sha2-nistp256` or `ssh-rsa`, the second part is valid Base64, and the **type stored inside the decoded blob matches** the type in the line. Test it with a key that you create with `ssh-keygen`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import base64
import binascii
import subprocess
import tempfile
from pathlib import Path

ALLOWED = {"ssh-ed25519", "ecdsa-sha2-nistp256", "ssh-rsa"}

def check_public_key(line: str) -> bool:
    parts = line.split()
    if len(parts) < 2 or parts[0] not in ALLOWED:
        return False
    try:
        blob = base64.b64decode(parts[1], validate=True)
    except binascii.Error:
        return False
    if len(blob) < 4:
        return False
    length = int.from_bytes(blob[:4], "big")
    return blob[4:4 + length].decode(errors="replace") == parts[0]

with tempfile.TemporaryDirectory() as folder:
    key = Path(folder, "k")
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    line = key.with_suffix(".pub").read_text().strip()
    assert check_public_key(line) is True
    assert check_public_key(line.replace("ssh-ed25519", "ssh-rsa", 1)) is False      # type does not match the blob
    assert check_public_key("ssh-ed25519 not-base64!!") is False
    assert check_public_key("ssh-dss AAAA") is False
    assert check_public_key("ssh-ed25519") is False
```

</details>

{{< quiz id="ssh1" q="Which SSH key file must stay private?" options="The private key|The public key|authorized_keys" answer="1" explain="The private key proves your identity. Only the public key may be shared." >}}

**Further reading**

- [RFC 4251: The Secure Shell (SSH) Protocol Architecture](https://www.rfc-editor.org/rfc/rfc4251)
- [OpenSSH manual pages](https://www.openssh.com/manual.html)
- [Linux man-pages: ssh-keygen](https://man7.org/linux/man-pages/man1/ssh-keygen.1.html)
