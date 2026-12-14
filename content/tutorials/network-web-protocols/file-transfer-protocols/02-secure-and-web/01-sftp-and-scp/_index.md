---
title: "SFTP and SCP"
linkTitle: "SFTP and SCP"
description: "Learn how SFTP and SCP move files safely over SSH, how SFTP packets are built, and how to make uploads safe with temporary names, checksums and renames."
weight: 1
---

{{< part "concept" "Why SFTP replaces FTP" >}}

**SFTP** (SSH File Transfer Protocol) moves files over an **SSH connection**. You get the SSH security you learned before: the server is verified by its host key, you log in with a key pair or password, and **everything is encrypted**. There is **one connection and one port (22)**, so firewalls and NAT are not a problem, unlike with FTP.

Do not confuse the names:
- **SFTP** = file transfer over SSH. It is **not** FTP with security.
- **FTPS** = FTP with TLS. A different protocol.
- **SCP** = a simple copy command over SSH. Since **OpenSSH 9.0** (2022), the `scp` command uses the **SFTP protocol** inside, by default. The old SCP/RCP protocol is deprecated, and `-O` selects it.

SFTP is a **binary request and response protocol**. Each packet has a 4-byte length, a 1-byte **type**, and the content. Strings are a 4-byte length plus the bytes. Requests carry a **request id** so that replies can be matched. Common types: `INIT` (1), `VERSION` (2), `OPEN` (3), `CLOSE` (4), `READ` (5), `WRITE` (6), `STATUS` (101), `HANDLE` (102), `DATA` (103). SFTP can also resume, list, rename, and set permissions, which scp cannot do as well.

SFTP and scp both run inside one encrypted SSH connection on port 22.

```mermaid
flowchart LR
  A["sftp or scp client"] --> B["SSH connection, port 22, encrypted"] --> C["sshd"] --> D["SFTP subsystem"] --> E["Files"]
```

{{< part "code" "Build and read SFTP packets" >}}

```python {output=auto}
import struct

INIT, VERSION, OPEN, CLOSE, READ, WRITE = 1, 2, 3, 4, 5, 6
STATUS, HANDLE, DATA = 101, 102, 103
NAMES = {1: "INIT", 2: "VERSION", 3: "OPEN", 4: "CLOSE", 5: "READ", 6: "WRITE", 101: "STATUS", 102: "HANDLE", 103: "DATA"}

def string(value: bytes | str) -> bytes:
    raw = value.encode() if isinstance(value, str) else value
    return struct.pack("!I", len(raw)) + raw

def packet(packet_type: int, payload: bytes) -> bytes:
    return struct.pack("!IB", len(payload) + 1, packet_type) + payload

def read_packet(data: bytes) -> tuple[str, bytes]:
    length, packet_type = struct.unpack("!IB", data[:5])
    return NAMES[packet_type], data[5:4 + length]

init = packet(INIT, struct.pack("!I", 3))                              # the client asks for protocol version 3
print("INIT   :", init.hex())
print("VERSION:", packet(VERSION, struct.pack("!I", 3)).hex())

PFLAG_READ = 0x00000001
open_request = packet(OPEN, struct.pack("!I", 7) + string("/data/a.txt") + struct.pack("!II", PFLAG_READ, 0))
name, payload = read_packet(open_request)
request_id = struct.unpack("!I", payload[:4])[0]
path_length = struct.unpack("!I", payload[4:8])[0]
print(name, "id", request_id, "path", payload[8:8 + path_length].decode())

status_ok = packet(STATUS, struct.pack("!II", 7, 0) + string("Success") + string(""))      # code 0 = OK
name, payload = read_packet(status_ok)
print(name, "id", struct.unpack("!I", payload[:4])[0], "code", struct.unpack("!I", payload[4:8])[0])
```

```text {filename="Output"}
INIT   : 000000050100000003
VERSION: 000000050200000003
OPEN id 7 path /data/a.txt
STATUS id 7 code 0
```

- The `INIT` packet is 9 bytes: a length of 5, the type 1, and the version number. The reply `VERSION` has the same shape.
- The reply to our `OPEN` (a `STATUS` or a `HANDLE`) carries the **same request id** (7), so a client can have several requests in flight.

SFTP only moves the bytes. **Safe uploads** are your job. The pattern below writes to a temporary name, checks a checksum, and renames at the end, so a reader never sees a half-written file:

```python {output=auto}
import hashlib
import os
import tempfile
from pathlib import Path

def safe_upload(data: bytes, target: Path, expected_sha256: str) -> None:
    temporary = target.with_name(target.name + ".part")
    temporary.write_bytes(data)
    if hashlib.sha256(temporary.read_bytes()).hexdigest() != expected_sha256:
        temporary.unlink()
        raise ValueError("checksum mismatch, upload discarded")
    os.replace(temporary, target)                                   # an atomic rename on the same file system

with tempfile.TemporaryDirectory() as folder:
    target = Path(folder, "report.csv")
    payload = b"id,total\n1,10\n"
    safe_upload(payload, target, hashlib.sha256(payload).hexdigest())
    print("stored:", target.read_bytes() == payload, "| leftover parts:", [p.name for p in Path(folder).glob("*.part")])
    try:
        safe_upload(b"damaged", target, hashlib.sha256(payload).hexdigest())
    except ValueError as error:
        print("rejected:", error)
    print("old file untouched:", target.read_bytes() == payload)
```

```text {filename="Output"}
stored: True | leftover parts: []
rejected: checksum mismatch, upload discarded
old file untouched: True
```

{{< part "ops" "SFTP and SCP in production" >}}

- **Use key authentication** and disable passwords for automated accounts. Give each partner or job **its own key** so you can revoke one.
- **Restrict accounts:** in `sshd_config`, `Match User partner` with `ChrootDirectory`, `ForceCommand internal-sftp` and `AllowTcpForwarding no` gives a file-only account.
- **Verify host keys.** In scripts, do not turn off host key checking. Put the server key in `known_hosts`.
- **Resume and size:** SFTP can resume a broken transfer. For very large files, `rsync` over SSH sends only the differences.
- **Scripts that use `scp -O` or old servers:** if you rely on the legacy protocol, plan to change, as it is deprecated.
- **Integrity and atomicity:** compare checksums, and use the temporary name and rename pattern shown above.

```bash {norun=true}
sftp -i ~/.ssh/partner_key partner@files.example.com        # interactive SFTP session
scp -i ~/.ssh/deploy_key build.tar.gz deploy@host:/srv/app/ # copy a file (uses SFTP by default since OpenSSH 9.0)
rsync -az --partial -e ssh ./data/ user@host:/srv/data/     # resume and send only changes
sha256sum build.tar.gz                                      # compare with the checksum on the other side
```

| Symptom | Likely cause | First action |
|---|---|---|
| `Permission denied (publickey)` | Key not installed, or wrong modes on `~/.ssh` | `sftp -v`, check `authorized_keys` and modes |
| `subsystem request failed` | The server has no SFTP subsystem for this user | Enable `Subsystem sftp` in `sshd_config` |
| A consumer reads half a file | Direct upload to the final name | Upload to `.part`, then rename |
| An old `scp` script breaks on a new server | Legacy SCP protocol is off | Update the script to use SFTP |

{{< part "impact" "What you can do now" >}}

- Explain SFTP, FTPS and SCP, and why SFTP needs only one port.
- Build and read SFTP packets, and match replies by request id.
- Upload safely with a temporary name, a checksum and an atomic rename.

{{< callout type="exercise" title="Exercise: Build and parse an SFTP READ request" >}}
A `READ` request (type 5) has: a request id (`uint32`), a file handle (a string), an offset (`uint64`) and a length (`uint32`). Write `build_read(request_id, handle, offset, length)` and `parse_read(data)` that returns `(request_id, handle, offset, length)`. Check the packet length and type.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import struct

READ = 5

def build_read(request_id: int, handle: bytes, offset: int, length: int) -> bytes:
    payload = struct.pack("!I", request_id) + struct.pack("!I", len(handle)) + handle + struct.pack("!QI", offset, length)
    return struct.pack("!IB", len(payload) + 1, READ) + payload

def parse_read(data: bytes) -> tuple[int, bytes, int, int]:
    total, packet_type = struct.unpack("!IB", data[:5])
    if packet_type != READ or total != len(data) - 4:
        raise ValueError("not a valid READ packet")
    request_id, handle_length = struct.unpack("!II", data[5:13])
    handle = data[13:13 + handle_length]
    offset, length = struct.unpack("!QI", data[13 + handle_length:13 + handle_length + 12])
    return request_id, handle, offset, length

packet = build_read(9, b"h1", 4096, 32768)
assert packet[4] == 5
assert struct.unpack("!I", packet[:4])[0] == len(packet) - 4
assert parse_read(packet) == (9, b"h1", 4096, 32768)
big_offset = 5 * 2**32
assert parse_read(build_read(1, b"handle-0001", big_offset, 1))[2] == big_offset
try:
    parse_read(packet[:-1])
except ValueError:
    pass
else:
    raise AssertionError("a short packet must be rejected")
```

</details>

{{< quiz id="sftp1" q="Which protocol does scp use since OpenSSH 9.0 by default?" options="SFTP|The old SCP and RCP protocol|FTP" answer="0" explain="Since OpenSSH 9.0 the scp command copies files with the SFTP protocol." >}}

**Further reading**

- [SSH File Transfer Protocol, draft-ietf-secsh-filexfer-02](https://datatracker.ietf.org/doc/html/draft-ietf-secsh-filexfer-02)
- [OpenSSH release notes, 9.0 (scp uses SFTP)](https://www.openssh.com/txt/release-9.0)
- [Linux man-pages: sftp](https://man7.org/linux/man-pages/man1/sftp.1.html)
