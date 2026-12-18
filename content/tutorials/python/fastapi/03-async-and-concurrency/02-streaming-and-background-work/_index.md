---
title: "Streaming and Background Work"
linkTitle: "Streaming and Background Work"
description: "Stream large responses and server-sent events, accept uploads safely, run small background tasks after the response, and know when to use a real job queue."
weight: 2
---

{{< part "concept" "Do not make the client wait for what it does not need" >}}

Some work does not fit the simple "request in, response out" shape.

- **Large or slow responses.** A 2 GB export, or a report that is produced row by row, should not be built in memory first. A **streaming response** sends chunks as they are ready, so memory stays flat and the client starts receiving at once.
- **Live updates.** A progress feed or a stream of events can use **Server-Sent Events** (SSE): a plain HTTP response of type `text/event-stream` that stays open and sends `data:` lines. It needs no special protocol, and browsers reconnect automatically.
- **Large uploads.** `UploadFile` spools a file to disk past a size limit and lets you **read it in chunks**, instead of loading the whole body into memory.
- **Work after the response.** Sending a welcome email or writing an audit record should not delay the reply. `BackgroundTasks` runs functions **after** the response has been sent.

`BackgroundTasks` is deliberately small. The task runs in the **same process**, with no retry, no persistence and no result. If the process restarts, the task is lost. For work that must not be lost, such as payments or emails with delivery guarantees, write a job to a database or queue and let a separate worker process it, as the messaging tutorial explains.

```mermaid
flowchart LR
  R["Request"] --> E["Endpoint"] --> S["Response sent"] --> B["Background task runs"]
  E -. "too important to lose" .-> Q["Durable queue + worker"]
```

{{< part "code" "Streams, uploads and background tasks" >}}

### A background task after the response

The task is registered during the request, but runs once the response has gone out. The order of events shows it.

```python {output=auto}
from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient

events: list[str] = []

def send_welcome(email: str) -> None:
    events.append(f"email sent to {email}")

app = FastAPI()

@app.post("/signup", status_code=201)
def signup(email: str, tasks: BackgroundTasks):
    events.append("user saved")
    tasks.add_task(send_welcome, email)
    events.append("responding")
    return {"email": email}

client = TestClient(app)
print(client.post("/signup?email=ada@example.com").status_code, events)
```

### Stream a large response

A generator yields chunks, and `StreamingResponse` sends them one by one. This export never holds all rows in memory.

```python {cont=true}
from fastapi.responses import StreamingResponse

def rows(count: int):
    yield "id,square\n"
    for i in range(count):
        yield f"{i},{i * i}\n"

@app.get("/export.csv")
def export(count: int = 5):
    return StreamingResponse(rows(count), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="squares.csv"'})

with client.stream("GET", "/export.csv?count=3") as response:
    print(response.headers["content-type"], list(response.iter_lines()))
```

### Server-sent events

An SSE message is text: optional `id:` and `event:` lines, one or more `data:` lines, and a blank line. A line that starts with a colon is a comment, often used as a heartbeat.

```python {cont=true}
import asyncio
import json

async def progress_events(job_id: int):
    yield ": connected\n\n"
    for step in range(1, 4):
        await asyncio.sleep(0)
        payload = json.dumps({"job": job_id, "percent": step * 33})
        yield f"id: {step}\nevent: progress\ndata: {payload}\n\n"
    yield "event: done\ndata: {}\n\n"

@app.get("/jobs/{job_id}/events")
async def job_events(job_id: int):
    return StreamingResponse(progress_events(job_id), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

with client.stream("GET", "/jobs/7/events") as response:
    lines = [line for line in response.iter_lines() if line]
    print(response.headers["content-type"])
    print(lines[:5])
    print(lines[-2:])
```

### Accept an upload in chunks with a size limit

Read the file in pieces and stop when it passes the limit. This protects memory and disk from a huge body.

```python {cont=true}
from fastapi import HTTPException, UploadFile

MAX_BYTES = 1024

@app.post("/upload")
async def upload(file: UploadFile):
    total = 0
    while chunk := await file.read(256):
        total += len(chunk)
        if total > MAX_BYTES:
            raise HTTPException(413, f"file larger than {MAX_BYTES} bytes")
    return {"filename": file.filename, "bytes": total, "type": file.content_type}

print(client.post("/upload", files={"file": ("a.txt", b"x" * 600, "text/plain")}).json())
print(client.post("/upload", files={"file": ("b.bin", b"x" * 3000)}).status_code)
```

```text {filename="Output"}
201 ['user saved', 'responding', 'email sent to ada@example.com']
text/csv; charset=utf-8 ['id,square', '0,0', '1,1', '2,4']
text/event-stream; charset=utf-8
[': connected', 'id: 1', 'event: progress', 'data: {"job": 7, "percent": 33}', 'id: 2']
['event: done', 'data: {}']
{'filename': 'a.txt', 'bytes': 600, 'type': 'text/plain'}
413
```

### Read the results

- The signup response said `responding` before `email sent`: the task ran after the response was ready. The client does not wait for it.
- The export yielded a header row and then three data rows, and no list of all rows was built.
- The SSE stream used the `text/event-stream` type, with an `id`, an `event` name and a JSON `data` payload per message, and it ended with a `done` event.
- The 3000-byte upload was rejected with 413 after reading only the first chunks past the limit.

{{< part "ops" "Streaming and background work in production" >}}

- **Background tasks are best effort.** A deploy, a crash or an out-of-memory kill drops pending tasks. Use them for low-stakes work, and make them idempotent so a repeat is harmless.
- **A background task still uses your worker.** A `def` task runs in the thread pool, and an `async def` task runs on the loop. A long or blocking task slows other requests, so keep them short, or move them out of the process.
- **Set limits for uploads at every layer.** Configure the proxy (`client_max_body_size` in nginx) and check the size in code. A check after reading the whole file is too late.
- **Validate uploads, do not trust them.** The filename and content type come from the client. Generate your own storage name, check the real content (for example with a magic-bytes check), and never serve user uploads from the same origin as your app without care.
- **Disable proxy buffering for streams.** nginx buffers responses by default, which delays SSE. Send `X-Accel-Buffering: no`, or configure `proxy_buffering off` for those routes.
- **Send heartbeats.** Idle connections are closed by proxies after 30 to 60 seconds. Send a comment line (`: ping`) every 15 to 20 seconds.
- **Detect disconnects.** A client that leaves should stop the work. In a streaming generator, catch `asyncio.CancelledError` or check `await request.is_disconnected()` to release resources.
- **Resume with `Last-Event-ID`.** Browsers send this header on reconnect. If the stream has ids, you can replay missed events from there.

| Symptom | Likely cause | First action |
|---|---|---|
| SSE messages arrive in bursts | Proxy buffering | `X-Accel-Buffering: no` or `proxy_buffering off` |
| Emails missing after a deploy | Background tasks lost on restart | Use a durable queue |
| Memory grows during export | The whole result was built first | Yield rows from a generator |
| 413 from the proxy, never reaches the app | Proxy body limit lower than the app | Align the limits |

{{< part "impact" "What you can do now" >}}

- Stream CSV and other large outputs with constant memory.
- Serve a live event feed with SSE and handle proxies and reconnects.
- Accept uploads in chunks with a hard size limit.
- Use `BackgroundTasks` where it is safe, and recognize when a queue is required.

{{< callout type="exercise" title="Exercise: A countdown feed and an audit task" >}}
Write `GET /countdown/{start}` that streams server-sent events: one `data: <n>` message for each number from `start` down to `1`, then an `event: done` message. Reject `start` over 10 with a 422 using a path constraint. Write `POST /orders` that returns `201` with `{"order": 1}` and registers a background task that appends `"audit: order 1"` to a list. With the test client, check the countdown lines for `start=3`, and that the audit list contains the entry after the request completes.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from typing import Annotated
from fastapi import BackgroundTasks, FastAPI, Path
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

audit: list[str] = []

def record(order_id: int) -> None:
    audit.append(f"audit: order {order_id}")

app = FastAPI()

async def countdown_stream(start: int):
    for n in range(start, 0, -1):
        yield f"data: {n}\n\n"
    yield "event: done\ndata: end\n\n"

@app.get("/countdown/{start}")
async def countdown(start: Annotated[int, Path(ge=1, le=10)]):
    return StreamingResponse(countdown_stream(start), media_type="text/event-stream")

@app.post("/orders", status_code=201)
def create_order(tasks: BackgroundTasks):
    tasks.add_task(record, 1)
    return {"order": 1}

client = TestClient(app)
with client.stream("GET", "/countdown/3") as response:
    lines = [line for line in response.iter_lines() if line]
assert lines == ["data: 3", "data: 2", "data: 1", "event: done", "data: end"], lines
assert client.get("/countdown/11").status_code == 422
assert client.post("/orders").json() == {"order": 1}
assert audit == ["audit: order 1"]
```

</details>

{{< quiz id="fa10a" q="What happens to pending BackgroundTasks if the process is killed?" options="They are lost|They are retried by FastAPI|They are saved to the database" answer="0" explain="Background tasks live in process memory. For work you cannot lose, use a durable queue and a worker." >}}

{{< quiz id="fa10b" q="Which header tells nginx not to buffer a server-sent events response?" options="X-Accel-Buffering: no|Cache-Control: max-age=0|Content-Length: 0" answer="0" explain="nginx buffers upstream responses by default. The X-Accel-Buffering header disables that for the response." >}}

**Further reading**

- [FastAPI: Background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/)
- [FastAPI: Custom response, StreamingResponse](https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse)
- [WHATWG HTML Standard: Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)
- [OWASP: File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on stream processing and message brokers.
