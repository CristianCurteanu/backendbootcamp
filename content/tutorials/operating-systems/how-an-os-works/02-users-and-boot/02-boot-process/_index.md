---
title: "The Boot Process"
linkTitle: "The Boot Process"
description: "Learn the steps from power-on to a running server: firmware, bootloader, kernel, init and services, and how to read what happened during boot."
weight: 2
---

{{< part "concept" "Why you should know how a machine starts" >}}

When a server does not come back after a restart, or a service starts too late, you need to know **which step failed**. The steps are the same on most Linux machines:

1. **Firmware** (BIOS or UEFI) tests the hardware and finds a boot device.
2. The **bootloader** (for example GRUB) loads the kernel and passes it a **command line**.
3. The **kernel** starts, sets up memory and devices, and mounts the **root file system**. An **initramfs** (a small temporary file system) often helps with this.
4. The kernel starts the first process, **PID 1** (the **init** system, usually **systemd**).
5. PID 1 starts **services** in the right order: logging, network, your application.
6. The system is ready: login prompt, or "service is up".

Everything after step 4 is ordinary user-space programs. The first and last processes are the most important to understand.

From power on to a login prompt.

```mermaid
flowchart LR
  A["Firmware: UEFI"] --> B["Bootloader"] --> C["Kernel"] --> D["init: systemd, PID 1"] --> E["Services"] --> F["Login"]
```

{{< part "code" "Look at a booted system" >}}

These values come from the kernel through `/proc`.

```python {output=auto}
import os
import time
from pathlib import Path

cmdline = Path("/proc/cmdline").read_text(encoding="utf-8")
print("kernel command line has root=:", "root=" in cmdline)

print("PID 1 is:", Path("/proc/1/comm").read_text(encoding="utf-8").strip())

uptime = float(Path("/proc/uptime").read_text(encoding="utf-8").split()[0])
boot_time = time.time() - uptime
print("uptime is positive:", uptime > 0, "| boot time is in the past:", boot_time < time.time())
print("many processes are visible in /proc:", len([name for name in os.listdir("/proc") if name.isdigit()]) > 1)
```

```text {filename="Output"}
kernel command line has root=: True
PID 1 is: systemd
uptime is positive: True | boot time is in the past: True
many processes are visible in /proc: True
```

- `/proc/cmdline` is what the bootloader gave the kernel (root device, options).
- `/proc/1/comm` names the init program. On most servers it is `systemd`.
- `/proc/uptime` is the seconds since the kernel started.

{{< part "ops" "When booting goes wrong" >}}

| Where it stops | What you see | First action |
|---|---|---|
| Firmware | No boot device, or a hardware message | Check disks and the boot order |
| Bootloader | `grub>` prompt, or "file not found" | Repair the bootloader from a rescue image |
| Kernel | `Kernel panic` | Read the last lines. Try an older kernel from the boot menu |
| Root file system | Dropped into `initramfs` or emergency mode | Run a file system check, and fix `/etc/fstab` |
| Services | System is up, but your service is not | Check the service logs |

The tools to see what happened (they need a system with systemd and sometimes root, so they are shown, not run):

```bash {norun=true}
journalctl -b -p err            # errors since this boot
systemd-analyze blame           # which services took the longest to start
dmesg | tail                    # kernel messages
```

For a cloud server, also check the provider's **console log**: it shows the boot messages even when the network never comes up.

{{< part "impact" "What you can do now" >}}

- Name the six boot steps and say which one a symptom belongs to.
- Read the kernel command line, the init system and the uptime from `/proc`.
- Choose the right log or tool for a boot problem.

{{< callout type="exercise" title="Exercise: Format the uptime" >}}
Write `format_uptime(seconds)` that returns text like `1 day, 2:03:04` (use `day`/`days` correctly, and `0:00:09` for under a day). Then write `read_uptime()` that reads the real value from `/proc/uptime` and use both together.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from pathlib import Path

def format_uptime(seconds: float) -> str:
    total = int(seconds)
    days, rest = divmod(total, 86_400)
    hours, rest = divmod(rest, 3_600)
    minutes, secs = divmod(rest, 60)
    clock = f"{hours}:{minutes:02d}:{secs:02d}"
    if days == 0:
        return clock
    return f"{days} day{'s' if days != 1 else ''}, {clock}"

def read_uptime() -> float:
    return float(Path("/proc/uptime").read_text(encoding="utf-8").split()[0])

assert format_uptime(9) == "0:00:09"
assert format_uptime(93_784) == "1 day, 2:03:04"
assert format_uptime(2 * 86_400 + 3_600) == "2 days, 1:00:00"
assert read_uptime() > 0 and ":" in format_uptime(read_uptime())
```

</details>

{{< quiz id="boot1" q="Which program is the first process that the kernel starts?" options="PID 1, the init system|The shell|The bootloader" answer="1" explain="The kernel starts PID 1, usually systemd, which then starts all services." >}}

**Further reading**

- [Linux man-pages: boot, general description of the boot process](https://man7.org/linux/man-pages/man7/boot.7.html)
- [systemd documentation: systemd-analyze](https://www.freedesktop.org/software/systemd/man/latest/systemd-analyze.html)
- [Linux man-pages: proc_uptime and proc_cmdline](https://man7.org/linux/man-pages/man5/proc_uptime.5.html)
