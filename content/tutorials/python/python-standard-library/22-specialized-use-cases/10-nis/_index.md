---
title: Interface to Sun's NIS (Yellow Pages)
description: 'nis was removed in Python 3.13. Look up users and groups with pwd and grp, which use the system lookup service, instead of the old NIS interface.'
linkTitle: Interface to Sun's NIS (Yellow Pages)
weight: 10
---

{{< part "concept" "Removed in Python 3.13" >}}

{{< callout type="warning" title="Removed module" >}}
`nis` was **removed in Python 3.13** (deprecated in 3.11). It was an interface to **NIS** (Network Information Service, also called Yellow Pages), a Sun directory service from the 1980s for sharing user accounts and host names between Unix machines. Modern systems use LDAP, Active Directory or SSSD. On Python 3.13 and newer, `import nis` raises `ModuleNotFoundError`.
{{< /callout >}}

You rarely need to query the directory service directly. Python has **`pwd`** and **`grp`** for users and groups. They ask the operating system, which can use local files, LDAP, NIS or any configured source.

{{< part "code" "Look up users and groups" >}}

```python {output=auto}
import grp
import pwd

root = pwd.getpwnam("root")
print(root.pw_name, root.pw_uid)
print(pwd.getpwuid(0).pw_name)

group = grp.getgrgid(root.pw_gid)
print(group.gr_name, group.gr_gid)

try:
    pwd.getpwnam("no-such-user-12345")
except KeyError as error:
    print("KeyError:", error)
```

```text {filename="Output"}
root 0
root
root 0
KeyError: "getpwnam(): name not found: 'no-such-user-12345'"
```

- `pwd.getpwnam(name)` and `getpwuid(uid)` return an account record: name, user ID, group ID, home folder, shell.
- `grp.getgrnam(name)` and `getgrgid(gid)` return group records.
- A missing user raises `KeyError`.
- These modules exist on **Linux and macOS only**. On Windows, `import pwd` fails.

{{< part "ops" "Pitfalls and checks" >}}

- Use `pwd` to check **which user your service runs as**: `pwd.getpwuid(os.getuid()).pw_name`. Running as `root` is a security risk.
- Do not read `/etc/passwd` yourself. It misses users from LDAP or SSSD, and `pwd` finds them.
- Names are not secret, but home folders and shells are system data. Do not show them to users.
- To authenticate users, do **not** use these modules. Use PAM or your application's own login system.
- For enterprise directories, use an LDAP client library (for example `ldap3`) or your identity provider's API.
- `spwd` (shadow passwords) was also removed in Python 3.13.

{{< part "impact" "What you can do now" >}}

- Explain what NIS was and why `nis` is gone.
- Look up users and groups with `pwd` and `grp`.
- Check which user a process runs as.

{{< quiz id="nis1" q="Which module finds a user by name on Linux?" options="pwd|nis|user" answer="1" explain="`pwd.getpwnam(name)` returns the account record." >}}
