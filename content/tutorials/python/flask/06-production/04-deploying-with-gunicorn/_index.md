---
title: "Deploying with Gunicorn"
linkTitle: "Deploying with Gunicorn"
description: "Run Flask in production: a WSGI server with sized workers and timeouts, trusted proxy headers, container images, graceful shutdown and a release checklist."
weight: 4
---

{{< part "concept" "Production is a process model, not a command" >}}

`flask run` starts Werkzeug's development server, which handles one request at a time by default, has no process supervision and is not hardened. In production you run a **WSGI server** that manages a **pool of worker processes**, and put a **reverse proxy** or load balancer in front of it. **Gunicorn** is the common choice on Linux (uWSGI, Waitress and mod_wsgi are alternatives).

Gunicorn uses a **pre-fork** model: one **master** process listens on the socket and supervises, and forks N **workers** that each accept connections. The master restarts a worker that crashes or hangs, and reacts to signals. The decisions that matter:

- **Worker class and count.** The default `sync` worker handles one request at a time per process, so concurrency equals the number of workers. A common starting point is `2 × cores + 1` workers, then measure. For I/O-bound apps, `gthread` workers (`--threads 4`) serve several requests per process with lower memory use, and `gevent` or an ASGI worker handle thousands of slow connections. Memory is per worker, so a bigger number is not always better, and each worker also holds its own database pool: `workers × threads × pool size` must stay below the database's `max_connections`.
- **Timeouts.** `--timeout` (default 30 s) kills a worker that has not answered a heartbeat, which protects you from hangs but also kills legitimate long requests. `--graceful-timeout` is how long workers get to finish after a restart or shutdown signal. `--keep-alive` and the proxy's timeouts must be consistent, or you see random `502` errors.
- **Recycling.** `--max-requests` with `--max-requests-jitter` restarts workers periodically, which limits the damage of slow memory leaks.
- **Preloading** (`--preload`) imports the app once in the master and forks, which saves memory through copy-on-write and speeds up start, but anything created at import time (database connections, threads, random seeds) is shared by the children and can break. Create such resources lazily in each worker.
- **Proxy headers.** Behind a proxy, the TCP peer is the proxy, and the real client IP, scheme and host are in `X-Forwarded-*` headers. Those headers are **client-controlled** unless your proxy overwrites them. Werkzeug's **`ProxyFix`** middleware tells Flask how many proxies to trust (`x_for=1`), and takes values from the right side of the header, which attackers cannot extend. Trusting too many proxies lets clients spoof their IP, and trusting none breaks HTTPS redirects and absolute URLs.
- **Graceful shutdown.** On `SIGTERM` the master stops accepting new connections, lets workers finish their current requests (up to the graceful timeout) and exits. Your orchestrator's termination grace period must be longer than that, and the readiness probe should turn false first so that the load balancer drains the instance.

Around the server, a release has a few more parts: one **container image** built once and promoted through environments (no secrets inside, non-root user, a health check), **static files** served by the proxy or a CDN and not by Flask, **migrations** run as a separate step before the rollout (see the migrations lesson), and a **rollback** plan.

```mermaid
flowchart LR
  C["client"] --> P["reverse proxy / load balancer (TLS, buffering, limits)"]
  P -->|"X-Forwarded-For / Proto"| M["gunicorn master"]
  M --> W1["worker 1"]
  M --> W2["worker 2"]
  M -.->|"restart hung or crashed worker"| W2
  W1 --> D[("database pool")]
  W2 --> D
```

{{< part "code" "Run it, break it, shut it down" >}}

### The application and the server configuration

The app has a `/pid` route, a slow route, a route that hangs, an IP report behind `ProxyFix`, and probes. The Gunicorn config is a Python file, which is the clearest way to keep it in version control.

```python {output=auto}
import json
import os
import socket
import subprocess
import sys
import tempfile
import textwrap
import time
import urllib.request
from pathlib import Path

project = Path(tempfile.mkdtemp())

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("wsgi_app.py", '''
    import os
    import time

    from flask import Flask, jsonify, request
    from werkzeug.middleware.proxy_fix import ProxyFix

    def create_app():
        app = Flask(__name__)
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

        @app.get("/pid")
        def pid():
            return {"pid": os.getpid()}

        @app.get("/slow/<int:seconds>")
        def slow(seconds):
            time.sleep(seconds)
            return {"slept": seconds}

        @app.get("/hang")
        def hang():
            time.sleep(60)
            return {"unreachable": True}

        @app.get("/whoami")
        def whoami():
            return {"remote_addr": request.remote_addr, "scheme": request.scheme, "host": request.host}

        @app.get("/livez")
        def livez():
            return {"status": "alive"}

        return app

    app = create_app()
''')
write("gunicorn.conf.py", '''
    import os

    bind = "127.0.0.1:" + os.environ["PORT"]
    workers = 2
    timeout = 3                      # kill a worker that does not respond for 3 seconds (30 in production)
    graceful_timeout = 10
    max_requests = 1000
    max_requests_jitter = 100
    accesslog = None
    errorlog = os.environ["ERRLOG"]
    loglevel = "info"
''')
print(sorted(path.name for path in project.iterdir()))
```

### Start the server and call it

A free port is chosen, Gunicorn is started as a child process, and the helper waits until `/livez` answers. The master and its two workers show up as separate processes.

```python {cont=true}
with socket.socket() as probe:
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]

errlog = project / "error.log"
env = {**os.environ, "PORT": str(port), "ERRLOG": str(errlog), "PYTHONPATH": str(project)}
server = subprocess.Popen([sys.executable, "-m", "gunicorn", "-c", "gunicorn.conf.py", "wsgi_app:app"], cwd=project, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def get(path, headers=None, timeout=10):
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers or {})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status, json.loads(response.read())

def wait_until_ready():
    for _ in range(100):
        try:
            return get("/livez", timeout=1)[0]
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("server did not start")

def children(pid):
    return [int(x) for x in Path(f"/proc/{pid}/task/{pid}/children").read_text().split()]

try:
    print("ready:", wait_until_ready())
    workers = children(server.pid)
    print("master + workers:", 1 + len(workers), "processes | request served by a worker:", get("/pid")[1]["pid"] in workers)
```

### Proxy headers: trust one hop, from the right

The test client plays the proxy. With `x_for=1`, Flask uses the **last** address in `X-Forwarded-For`, which is the one that your own proxy appended. A client that sends its own fake value in front of it is ignored.

```python {cont=true}
    print(get("/whoami", headers={"X-Forwarded-For": "203.0.113.9", "X-Forwarded-Proto": "https", "X-Forwarded-Host": "shop.example.com"})[1])
    print(get("/whoami", headers={"X-Forwarded-For": "6.6.6.6, 203.0.113.9"})[1]["remote_addr"], "| without headers:", get("/whoami")[1]["remote_addr"])
```

### A hung worker is killed and replaced

The `/hang` route sleeps for a minute. After the 3-second timeout, the master kills that worker and starts another, so the client gets an error response (a `500` from the server) and the service keeps working. The error log says what happened.

```python {cont=true}
    before = set(children(server.pid))
    started = time.perf_counter()
    try:
        get("/hang", timeout=20)
    except Exception as error:
        print("client saw:", type(error).__name__, "| after about the timeout:", 2.5 < time.perf_counter() - started < 8)
    time.sleep(1)
    after = set(children(server.pid))
    print("service still answers:", get("/livez")[0], "| worker replaced:", len(after) == 2 and after != before)
    import re
    print([re.sub(r"\d+", "N", line) for line in errlog.read_text().splitlines() if "TIMEOUT" in line][:1])
```

### Graceful shutdown

A 2-second request is in flight when the master receives `SIGTERM`. The request completes with `200`, new connections are refused, and the master exits with status `0`, after the workers finish.

```python {cont=true}
    import threading
    result = {}
    thread = threading.Thread(target=lambda: result.update(zip(("status", "body"), get("/slow/2"))))
    thread.start()
    time.sleep(0.5)
    server.terminate()                                    # SIGTERM to the master, which we started
    thread.join()
    exit_code = server.wait(timeout=20)
    print("in-flight request:", result["status"], result["body"], "| master exit code:", exit_code)
    try:
        get("/livez", timeout=1)
    except OSError:
        print("new connections refused after shutdown")
finally:
    if server.poll() is None:
        server.kill()
        server.wait()
```

```text {filename="Output"}
['gunicorn.conf.py', 'wsgi_app.py']
ready: 200
master + workers: 3 processes | request served by a worker: True
{'host': 'shop.example.com', 'remote_addr': '203.0.113.9', 'scheme': 'https'}
203.0.113.9 | without headers: 127.0.0.1
client saw: HTTPError | after about the timeout: True
service still answers: 200 | worker replaced: True
['[N-N-N N:N:N +N] [N] [CRITICAL] WORKER TIMEOUT (pid:N)']
in-flight request: 200 {'slept': 2} | master exit code: 0
new connections refused after shutdown
```

### Read the results

- The directory holds the app and the server config. After start-up the master had two children, and a request was served by one of them.
- With one trusted proxy, the first request reported `203.0.113.9`, `https` and the forwarded host. The spoofed `6.6.6.6` placed in front by a client was ignored because Flask took the rightmost value. Without proxy headers the address was the loopback peer.
- The hung request was cut off at roughly the 3-second timeout and the client received an HTTP error, the master replaced the worker, and the service kept answering. The error log has the `WORKER TIMEOUT` line, which you should alert on.
- The in-flight request finished with `200` after `SIGTERM`, new connections were refused, and the master exited cleanly with code `0`. That is what a rolling deploy needs.

```text {filename="Dockerfile"}
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home app && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/livez')"
CMD ["gunicorn", "-c", "gunicorn.conf.py", "wsgi_app:app"]
```

{{< part "ops" "A safe release process" >}}

- **Build once, promote the image.** The same image runs in staging and production, and configuration comes from the environment. Pin dependencies (a lock file with hashes), scan images, run as a non-root user and keep secrets out of the image and the logs.
- **Gate the release.** In CI run the tests, `flask db check`, the configuration validator from the configuration lesson, a lint for unsafe settings, and a smoke test against the built image (start it, call `/livez` and `/readyz`).
- **Run migrations as their own step** before the new code receives traffic, with `lock_timeout`, and follow expand and contract so that old and new code both work with the schema during the rollout.
- **Roll out gradually.** Rolling or canary deployments, with readiness gating traffic, compare error rate and latency to the previous version, and roll back automatically on regression. Keep the previous image available, and make the rollback a single command that you practiced.
- **Align the timeouts.** Proxy idle timeout greater than Gunicorn `keep-alive`, Gunicorn `timeout` greater than your slowest legitimate request and less than the proxy's read timeout, and Kubernetes `terminationGracePeriodSeconds` greater than `graceful-timeout`. Add a short `preStop` delay so the load balancer stops sending traffic before shutdown.
- **Serve static files elsewhere.** The proxy or a CDN serves `/static` with long-lived, hashed file names. Flask should not spend workers on files.
- **Watch the processes.** Track worker restarts, `WORKER TIMEOUT` and out-of-memory kills, request queue time (at the proxy), memory per worker and the number of busy workers. Autoscale on saturation signals, not only on CPU.
- **Document the runbook**: how to deploy, roll back, scale, rotate secrets, and what to check first during an incident.

| Symptom | Likely cause | First action |
|---|---|---|
| `502` or `504` from the proxy during deploys | Workers killed mid-request, or traffic sent before readiness | Graceful timeouts, readiness probes, a `preStop` delay |
| `[CRITICAL] WORKER TIMEOUT` in the log | A request exceeded `--timeout`, or the worker is blocked | Find the slow code, move work to a queue, size the timeout on purpose |
| All users appear to have one IP | `ProxyFix` missing, so Flask sees the proxy | Add `ProxyFix` with the right hop counts |
| Memory grows until the OOM killer acts | Leak or large objects per request | Add `--max-requests`, profile memory, set container limits |
| "too many connections" after scaling out | Workers × pool size above the database limit | Reduce pools, use PgBouncer, size by the formula |

{{< part "impact" "What you can do now" >}}

- Choose and size a WSGI server configuration, and explain its timeouts and recycling.
- Trust proxy headers safely, and shut down gracefully without dropping requests.
- Package one image, gate releases, and operate with a runbook and the right alerts.

{{< callout type="exercise" title="Exercise: Verify ProxyFix hop counts" >}}
Create a Flask app with a route `/ip` that returns `request.remote_addr` and `request.scheme`, wrapped with `ProxyFix(x_for=1, x_proto=1)`. Using the test client with the environ override `REMOTE_ADDR="10.0.0.1"`, send `X-Forwarded-For: 198.51.100.7` and `X-Forwarded-Proto: https`, and assert that the address and scheme are taken from the headers. Then send `X-Forwarded-For: 1.1.1.1, 198.51.100.7` and assert that the rightmost address is used. Finally build a second app without `ProxyFix`, send the same headers, and assert that it reports `10.0.0.1` and `http`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from flask import Flask, request
from werkzeug.middleware.proxy_fix import ProxyFix

def make(trust_proxy):
    app = Flask(__name__)
    if trust_proxy:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    @app.get("/ip")
    def ip():
        return {"addr": request.remote_addr, "scheme": request.scheme}

    return app.test_client()

headers = {"X-Forwarded-For": "198.51.100.7", "X-Forwarded-Proto": "https"}
environ = {"REMOTE_ADDR": "10.0.0.1"}
trusted = make(True)
assert trusted.get("/ip", headers=headers, environ_overrides=environ).get_json() == {"addr": "198.51.100.7", "scheme": "https"}
spoofed = trusted.get("/ip", headers={**headers, "X-Forwarded-For": "1.1.1.1, 198.51.100.7"}, environ_overrides=environ)
assert spoofed.get_json()["addr"] == "198.51.100.7"
assert make(False).get("/ip", headers=headers, environ_overrides=environ).get_json() == {"addr": "10.0.0.1", "scheme": "http"}
```

</details>

{{< quiz id="fl64a" q="Why does ProxyFix take the rightmost X-Forwarded-For value when x_for=1?" options="Your own proxy appended it, and clients cannot extend the header on the right|It is the oldest address|It is shorter" answer="0" explain="Clients can put anything on the left of the header. Trusting exactly the number of proxies you run limits you to values that your infrastructure wrote." >}}

{{< quiz id="fl64b" q="What should happen to an in-flight request when the master receives SIGTERM?" options="It finishes, within the graceful timeout|It is cancelled immediately|It restarts from the beginning" answer="0" explain="Graceful shutdown stops accepting new connections and lets workers complete current requests. Rolling deploys depend on it." >}}

**Further reading**

- [Gunicorn documentation: Design, Settings and Deploying](https://gunicorn.org/) and [signal handling](https://gunicorn.org/signals/)
- [Flask documentation: Deploying to Production](https://flask.palletsprojects.com/en/stable/deploying/) and [Tell Flask it is behind a proxy](https://flask.palletsprojects.com/en/stable/deploying/proxy_fix/)
- [Werkzeug documentation: X-Forwarded-For Proxy Fix](https://werkzeug.palletsprojects.com/en/stable/middleware/proxy_fix/)
- [Kubernetes documentation: Pod lifecycle and termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination)
- Michael T. Nygard, *Release It!*, 2nd edition (Pragmatic Bookshelf, 2018).
- Jez Humble and David Farley, *Continuous Delivery* (Addison-Wesley, 2010).
- Betsy Beyer et al., eds., *Site Reliability Engineering* (O'Reilly, 2016), the chapters on release engineering and handling overload.
