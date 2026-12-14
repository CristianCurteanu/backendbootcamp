---
title: "Isolation: Namespaces and cgroups"
linkTitle: "Isolation: Namespaces and cgroups"
description: "Learn how Linux isolates what a process can see with namespaces and limits what it can use with cgroups, which is the base of every container."
weight: 2
---

{{< part "concept" "Why a container is not a virtual machine" >}}

A **container** is an ordinary Linux process with two kinds of boundaries from the kernel:

- **Namespaces** control **what the process can see.** Each kind gives the process its own private view: **pid** (its own process numbers, it sees itself as PID 1), **net** (own network interfaces), **mnt** (own file system view), **uts** (own host name), **ipc**, **user** and **cgroup**.
- **cgroups** (control groups) control **how much it can use**: CPU time, memory, disk I/O and the number of processes.

Add an image for the file system, and security filters (capabilities, seccomp), and you have what Docker and Kubernetes run. All containers on a host **share one kernel**. This is why they start in milliseconds, and also why a kernel bug can affect all of them.

Namespaces limit what a process can see; cgroups limit what it can use.

```mermaid
flowchart LR
  P["Container process"] --> N["Namespaces: pid, net, mount, user"]
  P --> C["cgroups: CPU, memory, I/O limits"]
  N --> K["Shared kernel"]
  C --> K
```

{{< part "code" "Create namespaces yourself" >}}

The `unshare` command starts a program in new namespaces. The option `-r` maps your user to root **inside** the new user namespace, so no real root is needed.

```bash {output=auto}
outside="$(hostname)"
unshare -ru sh -c 'hostname demo-container; echo "host name inside: $(hostname)"'
test "$(hostname)" = "$outside" && echo "host name outside is unchanged: yes"

echo "--- a new PID namespace"
unshare -rpf --mount-proc sh -c 'echo "my pid inside: $$"; ps -e -o pid=,comm= | head -n 2'

echo "--- a new network namespace"
mine="$(readlink /proc/self/ns/net)"
inside="$(unshare -rn readlink /proc/self/ns/net)"
test "$mine" != "$inside" && echo "network namespace differs: yes"
echo "interfaces inside:"; unshare -rn sh -c 'tail -n +3 /proc/net/dev | cut -d: -f1 | tr -d " "'
```

```text {filename="Output"}
host name inside: demo-container
host name outside is unchanged: yes
--- a new PID namespace
my pid inside: 1
      1 sh
      2 ps
--- a new network namespace
network namespace differs: yes
interfaces inside:
lo
```

- Inside the new PID namespace the shell is **PID 1**, and it cannot see the host's processes.
- The new network namespace has only the loopback interface `lo`, and no connection to the outside. Read it from `/proc/net/dev`, which follows the namespace. `/sys/class/net` still shows the host's interfaces, because `sysfs` was mounted before. A real container runtime mounts a fresh `/sys`.

The namespaces of any process are links in `/proc/self/ns`:

```python {output=auto}
import os

kinds = sorted(os.listdir("/proc/self/ns"))
print(kinds)
print("net namespace id looks like net:[number]:", os.readlink("/proc/self/ns/net").startswith("net:["))
print("cgroup of this process:", open("/proc/self/cgroup", encoding="utf-8").read().startswith("0::/"))
```

```text {filename="Output"}
['cgroup', 'ipc', 'mnt', 'net', 'pid', 'pid_for_children', 'time', 'time_for_children', 'user', 'uts']
net namespace id looks like net:[number]: True
cgroup of this process: True
```

{{< part "ops" "Limits, and what isolation does not give you" >}}

**cgroups** apply limits. For example, with systemd, or in Docker (commands shown, not run, because they need a service manager):

```bash {norun=true}
systemd-run --user --scope -p MemoryMax=200M -p CPUQuota=50% python3 job.py
docker run --memory=200m --cpus=0.5 myimage
cat /sys/fs/cgroup/memory.max          # the memory limit (cgroup v2); "max" means no limit
cat /sys/fs/cgroup/cpu.stat            # nr_throttled shows how often the CPU limit slowed the group
```

- A process in a cgroup that exceeds `memory.max` is **OOM-killed inside the group**. The host stays healthy.
- **CPU limits throttle**: the service becomes slow even though the host has free CPUs. Watch `nr_throttled`.
- **Isolation is not a security wall.** Containers share the kernel. A root process in a container with extra capabilities, or a mounted Docker socket, can break out. Run as a non-root user, drop capabilities, and keep the kernel updated.
- **Inside a container,** `ps` shows only the container's processes, and tools may report the **host's** CPU and memory unless they read the cgroup files.

| Symptom | Likely cause | First action |
|---|---|---|
| Container is killed with exit code 137 | It reached its memory limit | Raise the limit or fix the leak; read the container's OOM event |
| Service is slow, host CPU is free | CPU throttling by a cgroup limit | Check `cpu.stat`, raise the CPU limit |
| An app sees 64 CPUs but is limited to 2 | The app reads host information | Make the runtime respect cgroup limits |

{{< part "impact" "What you can do now" >}}

- Explain that a container is a process with namespaces (what it sees) and cgroups (what it uses).
- Create your own PID, network and host-name namespaces with `unshare`.
- Recognize memory kills and CPU throttling, and know that isolation is not a full security boundary.

{{< callout type="exercise" title="Exercise: Prove that namespaces are separate" >}}
Write `namespace_differs(kind)` for the kinds `"uts"`, `"net"`, `"ipc"` and `"mnt"`. It starts `unshare` with the right option (`-u`, `-n`, `-i`, `-m`, always with `-r`), reads `/proc/self/ns/<kind>` **inside**, and returns `True` if the namespace ID differs from the one of the current process.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
import subprocess

FLAGS = {"uts": "-u", "net": "-n", "ipc": "-i", "mnt": "-m"}

def namespace_differs(kind: str) -> bool:
    mine = os.readlink(f"/proc/self/ns/{kind}")
    inside = subprocess.run(
        ["unshare", "-r", FLAGS[kind], "readlink", f"/proc/self/ns/{kind}"],
        capture_output=True, text=True, timeout=20,
    ).stdout.strip()
    return inside.startswith(f"{kind}:[") and inside != mine

for kind in FLAGS:
    assert namespace_differs(kind) is True, kind
```

</details>

{{< quiz id="ns1" q="What do cgroups control?" options="How much CPU, memory and I/O a group may use|What a process can see|Which user runs it" answer="1" explain="Namespaces control the view. cgroups control resource use." >}}

**Further reading**

- [Linux man-pages: namespaces](https://man7.org/linux/man-pages/man7/namespaces.7.html)
- [Linux man-pages: unshare](https://man7.org/linux/man-pages/man1/unshare.1.html)
- [Linux kernel documentation: Control Group v2](https://docs.kernel.org/admin-guide/cgroup-v2.html)
