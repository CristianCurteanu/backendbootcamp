---
title: "Services with systemd"
linkTitle: "Services with systemd"
description: "Learn how systemd starts and supervises your application, how a unit file is built, how restarts and ordering work, and how to check a unit before using it."
weight: 2
---

{{< part "concept" "Why services need a supervisor" >}}

A backend application must start when the machine boots, **restart** after a crash, run as the right user, write logs to a known place, and start **after** the things it needs (such as the network). You could write scripts for this, but on most Linux systems the init system **systemd** (PID 1) does it for you.

You describe a service in a **unit file** (for example `myapp.service`). Main parts:

- `[Unit]`: description and **ordering** (`After=network.target`, `Wants=` or `Requires=` for dependencies).
- `[Service]`: how to run it (`ExecStart=`, `User=`, `Restart=`, `Environment=`).
- `[Install]`: when to start it at boot (`WantedBy=multi-user.target`).

systemd also collects the output of the service into the **journal**, and tracks all processes of the service in a **cgroup**, so it can stop them all.

systemd moves a service between states and restarts it by policy.

```mermaid
stateDiagram-v2
  [*] --> inactive
  inactive --> activating: start
  activating --> active
  active --> failed: crash
  failed --> activating: Restart policy
  active --> inactive: stop
```

{{< part "code" "A unit file and the commands that use it" >}}

```ini
[Unit]
Description=Orders API
After=network.target

[Service]
Type=simple
User=orders
WorkingDirectory=/srv/orders
ExecStart=/srv/orders/.venv/bin/python -m orders.server
Restart=on-failure
RestartSec=2
Environment=PORT=8080
NoNewPrivileges=yes
ProtectSystem=strict
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
```

Typical commands. They change the system, so they are shown, not run:

```bash {norun=true}
sudo cp orders.service /etc/systemd/system/
sudo systemctl daemon-reload              # read the new unit file
sudo systemctl enable --now orders        # start now, and at every boot
systemctl status orders                   # state, recent log lines, main PID
journalctl -u orders -f                   # follow the log of this service
sudo systemctl restart orders
systemd-analyze verify /etc/systemd/system/orders.service    # check the file for mistakes
```

A unit file has a simple structure. Python can read it:

```python {output=auto}
from configparser import ConfigParser

unit_text = """
[Unit]
Description=Orders API
After=network.target

[Service]
User=orders
ExecStart=/usr/bin/python3 -m orders.server
Restart=on-failure
"""
unit = ConfigParser(strict=False, interpolation=None)
unit.optionxform = str                        # unit keys are case-sensitive
unit.read_string(unit_text)
print(unit.sections())
print(unit["Service"]["ExecStart"].split()[0], "|", unit["Service"]["Restart"])
```

```text {filename="Output"}
['Unit', 'Service']
/usr/bin/python3 | on-failure
```

{{< part "ops" "Restarts, logs and safety" >}}

- **`Restart=on-failure`** restarts after a crash or a non-zero exit. Use `always` for services that must never stay down. Add `RestartSec=` so a failing service does not restart in a tight loop.
- **Start limits:** if a service fails too often in a short time, systemd stops trying (`start-limit-hit`). Read the log, fix the cause, then `systemctl reset-failed`.
- **`ExecStart` must be an absolute path.** A relative command name is rejected.
- **Do not run as `root` or `nobody`.** Create a dedicated user. `systemd-analyze verify` warns about `User=nobody`.
- **Hardening options** such as `NoNewPrivileges=`, `ProtectSystem=`, `PrivateTmp=` and `ReadWritePaths=` limit what a compromised service can do.
- **Ordering is not waiting:** `After=` only orders start-up. Use `Wants=` or `Requires=` too, and make your app retry its connections.

| Symptom | Likely cause | First action |
|---|---|---|
| `status` shows `failed` right after start | Wrong path or user, missing file | `journalctl -u name -n 50` |
| Service restarts again and again | Crash loop | Read the exit code and log, then fix the cause |
| Works in a shell, fails as a service | Different environment, user or working directory | Set `Environment=`, `User=` and `WorkingDirectory=` |

{{< part "impact" "What you can do now" >}}

- Explain what systemd does and read the three sections of a unit file.
- Write a unit with a safe user, restart policy and hardening options.
- Use `systemctl` and `journalctl` to start, check and debug a service.

{{< callout type="exercise" title="Exercise: Check a unit file for common mistakes" >}}
Write `validate_unit(text)` that returns a list of problems (strings) for a service unit. Report: a missing `[Service]` section, an `ExecStart` that does not start with `/`, a missing `Restart`, and a `User` of `root` or `nobody`. A good unit returns an empty list.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from configparser import ConfigParser

def validate_unit(text: str) -> list[str]:
    unit = ConfigParser(strict=False, interpolation=None)
    unit.optionxform = str
    unit.read_string(text)
    if "Service" not in unit:
        return ["missing [Service] section"]
    service, problems = unit["Service"], []
    command = service.get("ExecStart", "")
    if not command.startswith("/"):
        problems.append("ExecStart must be an absolute path")
    if "Restart" not in service:
        problems.append("Restart is not set")
    if service.get("User", "root") in ("root", "nobody"):
        problems.append("run as a dedicated user, not root or nobody")
    return problems

good = "[Service]\nUser=orders\nExecStart=/usr/bin/python3 app.py\nRestart=on-failure\n"
bad = "[Service]\nExecStart=python3 app.py\nUser=nobody\n"
assert validate_unit(good) == []
assert validate_unit("[Unit]\nDescription=x\n") == ["missing [Service] section"]
assert validate_unit(bad) == [
    "ExecStart must be an absolute path",
    "Restart is not set",
    "run as a dedicated user, not root or nobody",
]
```

</details>

{{< quiz id="sd1" q="Which setting restarts a service after it crashes?" options="Restart=on-failure|After=network.target|WantedBy=multi-user.target" answer="1" explain="Restart= tells systemd when to start the service again." >}}

**Further reading**

- [systemd.service(5), service unit configuration](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)
- [systemd.unit(5), unit file syntax and dependencies](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html)
- [systemd.exec(5), sandboxing and execution options](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html)
