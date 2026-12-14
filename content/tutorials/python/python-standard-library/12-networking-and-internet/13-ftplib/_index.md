---
title: 'FTP protocol client'
description: 'Transfer files with ftplib and know the risks. Use FTP_TLS for encrypted connections, and prefer SFTP or object storage for new work.'
linkTitle: 'FTP protocol client'
weight: 13
---

{{< part "concept" "Why you may meet FTP" >}}

**FTP** (File Transfer Protocol) is old. Many partners, banks and legacy systems still use it to exchange files. The **ftplib** module is the FTP client.

Plain FTP sends the user name, the password and the files **without encryption**. Use **FTPS** (`FTP_TLS`) when you must use FTP, and prefer SFTP (over SSH) or cloud storage for new systems.

{{< part "code" "Download a file over FTPS" >}}

This code needs a real server, so it is not run here.

```python {norun=true}
import os
from ftplib import FTP_TLS
from pathlib import Path

host = "ftp.example.com"
with FTP_TLS(host, timeout=10) as ftp:
    ftp.login(os.environ["FTP_USER"], os.environ["FTP_PASSWORD"])
    ftp.prot_p()                       # encrypt the data connection too
    ftp.cwd("/reports")
    print(ftp.nlst())                  # list names
    with Path("report.csv").open("wb") as out:
        ftp.retrbinary("RETR report.csv", out.write)
```

The error classes can be checked without a server:

```python {output=auto}
import ftplib

print(sorted(e.__name__ for e in ftplib.all_errors))
print(issubclass(ftplib.error_perm, ftplib.Error))
```

```text {filename="Output"}
['EOFError', 'Error', 'OSError', 'SSLError']
True
```

- `FTP_TLS` encrypts the login. `prot_p()` encrypts the file data.
- `retrbinary` downloads. `storbinary` uploads. Always use binary mode for files.
- `with` closes the connection for you.

{{< part "ops" "Pitfalls and checks" >}}

- Read the user name and password from **environment variables**, not from the code.
- Set a `timeout`. A stalled server blocks you forever.
- Catch `ftplib.all_errors` around network steps. `error_perm` means a 5xx answer, such as "file not found" or "no permission".
- **Passive mode** is the default and works behind firewalls. If a transfer hangs, check firewall rules for the data port range.

| Symptom | Likely cause | First action |
|---|---|---|
| Login works, listing hangs | Firewall blocks the data port | Ask for the passive port range |
| `error_perm: 550` | Path or permission is wrong | Check `ftp.pwd()` and the file name |

{{< part "impact" "What you can do now" >}}

- Download and upload files over FTPS.
- Handle FTP errors with `all_errors`.
- Explain why plain FTP is unsafe.

{{< quiz id="ftp1" q="Which class encrypts an FTP login?" options="ftplib.FTP|ftplib.FTP_TLS|ftplib.SFTP" answer="2" explain="`FTP_TLS` adds TLS encryption to FTP." >}}
