---
title: "Webhooks, Uploads and Streaming"
linkTitle: "Webhooks, Uploads and Streaming"
description: "Handle the risky edges of an API: verified, replay-safe webhooks, hardened file uploads with size and type checks, safe downloads and streamed exports."
weight: 3
---

{{< part "concept" "The edges are where untrusted bytes arrive" >}}

Three features move **raw bytes** across your boundary, and each one has a standard failure mode.

**Webhooks** are HTTP calls that another service makes to you (a payment provider reporting a charge). Anyone can POST to your public URL, so the request must prove where it came from. The usual scheme is an **HMAC signature**: the sender signs `timestamp + "." + raw_body` with a shared secret and sends the signature in a header. You recompute it over the **raw bytes** (not over re-serialized JSON, which can differ in whitespace and key order) and compare in constant time. The **timestamp** limits **replay**: reject messages older than a few minutes. The sender may also deliver the same event more than once (at-least-once delivery), so you store the **event id** and make processing **idempotent**. Respond quickly with `2xx` and do the real work asynchronously, because slow handlers cause retries.

**File uploads** (multipart forms) are dangerous in four ways: size (memory and disk exhaustion), names (`../../etc/passwd`, or `shell.php`), type (a script uploaded as an image) and serving (the browser executing an uploaded HTML file from your origin). The defences are layered: a request size limit (`MAX_CONTENT_LENGTH`, plus a proxy limit), `secure_filename` or, better, **ignoring the client's name** and generating your own, an **allow-list of types verified by content** (magic bytes), not by the extension or the client-supplied `Content-Type`, storage **outside the web root** and outside any directory that executes code, and downloads with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`. For large files and untrusted content, upload directly to object storage with a pre-signed URL and scan files asynchronously.

**Streaming** sends a response in pieces instead of building it in memory. A generator passed to `Response` lets you export a million rows with constant memory, and the first bytes reach the client early. Two cautions: with a generator, the status code and headers are already sent when an error happens midway, so design for it (a trailing marker, or a checksum), and the request context is gone unless you wrap the generator with `stream_with_context`. Server-sent events (`text/event-stream`) use the same mechanism for one-way live updates, but they hold a worker per connection, so they need an async or evented server.

```mermaid
flowchart TD
  W["POST /webhook"] --> R["raw body + headers"]
  R --> S{"HMAC valid and timestamp fresh?"}
  S -->|"no"| X["400/401"]
  S -->|"yes"| D{"event id seen?"}
  D -->|"yes"| A["200, no work"]
  D -->|"no"| Q["store id, enqueue work, 200"]
```

{{< part "code" "Three edges, hardened" >}}

### Signed webhooks

The helper `sign` builds the signature the way a provider would. The receiver reads the raw bytes, checks the timestamp window, verifies the HMAC in constant time and deduplicates by event id. The clock is injectable, so the replay window is testable.

```python {output=auto}
import csv
import hashlib
import hmac
import io
import json
import secrets
import tempfile
import time
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory, stream_with_context
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
SECRET = b"whsec_demo"
TOLERANCE = 300
now = [1_700_000_000.0]
SEEN_EVENTS = set()
PROCESSED = []

def sign(body, timestamp, secret=SECRET):
    return hmac.new(secret, f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()

@app.post("/webhook")
def webhook():
    body = request.get_data()                                   # raw bytes, before any parsing
    try:
        timestamp = int(request.headers["X-Timestamp"])
        signature = request.headers["X-Signature"]
    except (KeyError, ValueError):
        abort(400, description="missing signature headers")
    if abs(now[0] - timestamp) > TOLERANCE:
        abort(400, description="timestamp outside tolerance")
    if not hmac.compare_digest(sign(body, timestamp), signature):
        abort(401, description="bad signature")
    event = json.loads(body)
    if event["id"] in SEEN_EVENTS:
        return {"status": "duplicate"}, 200
    SEEN_EVENTS.add(event["id"])
    PROCESSED.append(event["type"])                             # in real life: enqueue a task
    return {"status": "accepted"}, 200
```

### Hardened uploads and safe downloads

The upload route ignores the client's file name, checks the magic bytes against an allow-list, enforces a size limit and stores the file under a random name outside the web root. The download route uses `send_from_directory`, which refuses path traversal, and forces a download.

```python {cont=true}
UPLOADS = Path(tempfile.mkdtemp())
SIGNATURES = {b"\x89PNG\r\n\x1a\n": ("png", "image/png"), b"\xff\xd8\xff": ("jpg", "image/jpeg"), b"%PDF-": ("pdf", "application/pdf")}

def sniff(head):
    for magic, kind in SIGNATURES.items():
        if head.startswith(magic):
            return kind
    return None

@app.post("/upload")
def upload():
    file = request.files.get("file")
    if file is None or not file.filename:
        abort(400, description="no file")
    head = file.stream.read(16)
    kind = sniff(head)
    if kind is None:
        abort(415, description="only png, jpg and pdf are accepted")
    file.stream.seek(0)
    stored = f"{secrets.token_hex(8)}.{kind[0]}"
    file.save(UPLOADS / stored)
    return {"id": stored, "client_name": secure_filename(file.filename), "bytes": (UPLOADS / stored).stat().st_size}, 201

@app.get("/files/<path:name>")
def download(name):
    return send_from_directory(UPLOADS, name, as_attachment=True, max_age=0)

@app.after_request
def nosniff(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
```

### Streaming an export

The generator yields CSV lines one at a time, so memory does not grow with the number of rows. `stream_with_context` keeps the request available inside the generator, and the headers announce a download.

```python {cont=true}
def rows(limit):
    for n in range(limit):
        yield [n, f"user{n}@example.com", n % 7]

@app.get("/export.csv")
def export():
    limit = min(request.args.get("rows", 5, type=int), 100_000)

    def generate():
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["id", "email", "score"])
        yield buffer.getvalue()
        for row in rows(limit):
            buffer.seek(0); buffer.truncate()
            writer.writerow(row)
            yield buffer.getvalue()

    return Response(stream_with_context(generate()), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=export.csv"})
```

### Attack the edges

Each call below is something a real client or attacker does: a valid event, a replay of the same event, a forged signature, an old timestamp, a script renamed to `.png`, a path traversal, and an oversized body.

```python {cont=true}
c = app.test_client()
body = json.dumps({"id": "evt_1", "type": "charge.succeeded"}).encode()
ts = int(now[0])
good = {"X-Timestamp": str(ts), "X-Signature": sign(body, ts), "Content-Type": "application/json"}
print("valid     :", c.post("/webhook", data=body, headers=good).get_json())
print("duplicate :", c.post("/webhook", data=body, headers=good).get_json(), "| processed:", PROCESSED)
print("forged    :", c.post("/webhook", data=body, headers={**good, "X-Signature": sign(body, ts, b"other")}).status_code)
tampered = body.replace(b"charge.succeeded", b"charge.refunded")
print("tampered  :", c.post("/webhook", data=tampered, headers=good).status_code)
old = int(now[0]) - 3600
print("replayed  :", c.post("/webhook", data=body, headers={"X-Timestamp": str(old), "X-Signature": sign(body, old)}).status_code)

png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
sent = c.post("/upload", data={"file": (io.BytesIO(png), "../../evil name.png")}, content_type="multipart/form-data")
print("upload    :", sent.status_code, sent.get_json()["client_name"], sent.get_json()["bytes"], "| stored as random name:", sent.get_json()["id"].endswith(".png"))
print("disguised :", c.post("/upload", data={"file": (io.BytesIO(b"<script>alert(1)</script>"), "pic.png")}, content_type="multipart/form-data").status_code)
print("too large :", c.post("/upload", data={"file": (io.BytesIO(png + b"\x00" * 2_000_000), "big.png")}, content_type="multipart/form-data").status_code)
download = c.get("/files/" + sent.get_json()["id"])
print("download  :", download.status_code, download.headers["Content-Disposition"].split(";")[0], download.headers["X-Content-Type-Options"])
print("traversal :", c.get("/files/../../etc/passwd").status_code, c.get("/files/%2e%2e/%2e%2e/etc/passwd").status_code, c.get("/files/missing.png").status_code)

stream = c.get("/export.csv?rows=3", buffered=False)
chunks = list(stream.response)
print("streamed  :", len(chunks), "chunks |", b"".join(chunks).decode().splitlines())
```

```text {filename="Output"}
valid     : {'status': 'accepted'}
duplicate : {'status': 'duplicate'} | processed: ['charge.succeeded']
forged    : 401
tampered  : 401
replayed  : 400
upload    : 201 evil_name.png 72 | stored as random name: True
disguised : 415
too large : 413
download  : 200 attachment nosniff
traversal : 404 404 404
streamed  : 4 chunks | ['id,email,score', '0,user0@example.com,0', '1,user1@example.com,1', '2,user2@example.com,2']
```

### Read the results

- The valid event was accepted once. The duplicate got a `200` and did **no** work (`processed` has one entry), which is the right answer to a retry. A signature made with another secret, and a body that was changed after signing, both failed. An event with a one-hour-old timestamp was rejected even though its signature was correct, so a captured request cannot be replayed later.
- The upload accepted a real PNG, ignored the dangerous client name (`../../evil name.png` became a safe name for display only) and stored the file under a random name. A text file with a `.png` extension was rejected by content, and an oversized body got `413` before the code looked at it.
- The download came back as an attachment with `nosniff`, and the traversal attempts did not reach the file system (`404`).
- The export arrived as several chunks (a header line and one chunk per row) and decoded to a valid CSV, without ever holding the whole file in memory.

{{< part "ops" "Operating the edges" >}}

- **Store webhook secrets securely**, rotate them with an overlap period (accept two secrets for a while), and use the provider's official verification library when one exists, since schemes differ in detail (header formats, signed content, multiple signatures).
- **Acknowledge fast.** Verify, persist the event (with its id as a unique key), enqueue the work and return `2xx` in well under the provider's timeout. A slow handler produces retries, and retries produce duplicates.
- **Monitor deliveries.** Track the rate of rejected signatures (a spike means an attack or a rotated secret), processing lag, and dead-lettered events. Provide a replay tool for failed events.
- **Limit upload size at every layer**: the proxy (`client_max_body_size` in nginx), Flask (`MAX_CONTENT_LENGTH`) and per-user quotas. Scan uploads with antivirus when users share them, re-encode images (Pillow) to strip metadata and payloads, and set strict limits on image dimensions to avoid decompression bombs.
- **Serve user content from another origin** (a separate domain or an object store bucket with a CDN), so that an HTML or SVG upload cannot run script with your cookies. Use pre-signed URLs with short expiry and avoid proxying large files through Python workers.
- **Stream with an eye on workers.** A sync worker handling a 10-minute stream is unavailable for other requests. Use enough workers or threads, an async server, or offload exports to a background job that writes to object storage and e-mails a link.
- **Set timeouts** on proxies for slow clients (slowloris) and on streaming responses, and make sure the proxy does not buffer streamed responses if you need live delivery (`X-Accel-Buffering: no` for nginx).

| Symptom | Likely cause | First action |
|---|---|---|
| Signature verification fails for valid events | Verifying re-serialized JSON, or the body was modified by middleware | Use `request.get_data()` before any parsing, and compare the exact bytes |
| Duplicate side effects after provider retries | No event id deduplication | Store ids with a unique constraint and make handlers idempotent |
| Disk fills up with uploads | No size or quota limits, no cleanup | Add limits and quotas, lifecycle rules and monitoring |
| Exports time out or exhaust memory | The whole result is built in memory | Stream with a generator and a server-side cursor, or move to a background job |

{{< part "impact" "What you can do now" >}}

- Verify signed webhooks over raw bytes with constant-time comparison, replay windows and idempotency.
- Accept uploads safely by checking size and content, naming files yourself and serving them as downloads.
- Stream large responses with constant memory and know the limits of streaming.

{{< callout type="exercise" title="Exercise: Verify a signed payload" >}}
Write `verify(body, header, secret, now, tolerance=300)` where `header` has the form `t=<timestamp>,v1=<hex signature>` and the signature is the HMAC-SHA256 of `"<timestamp>.<body>"`. It must return `True` for a valid, fresh signature and `False` for a changed body, a wrong secret, a malformed header and a timestamp older than the tolerance. Use `hmac.compare_digest`. Check all of these cases, and that a header with several `v1` values is accepted when any of them matches (secret rotation).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import hashlib
import hmac

def make_header(body, secret, timestamp, extra_v1=()):
    sig = hmac.new(secret, f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return ",".join([f"t={timestamp}", f"v1={sig}", *[f"v1={e}" for e in extra_v1]])

def verify(body, header, secret, now, tolerance=300):
    try:
        parts = [p.split("=", 1) for p in header.split(",")]
        timestamp = int(next(v for k, v in parts if k == "t"))
        signatures = [v for k, v in parts if k == "v1"]
    except (ValueError, StopIteration):
        return False
    if abs(now - timestamp) > tolerance or not signatures:
        return False
    expected = hmac.new(secret, f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, candidate) for candidate in signatures)

body, secret, now = b'{"id": "evt_9"}', b"whsec", 1_700_000_000
header = make_header(body, secret, now)
assert verify(body, header, secret, now)
assert not verify(body + b" ", header, secret, now)
assert not verify(body, header, b"other", now)
assert not verify(body, "garbage", secret, now)
assert not verify(body, make_header(body, secret, now - 3600), secret, now)
rotated = make_header(body, secret, now, extra_v1=["0" * 64])
assert verify(body, rotated, secret, now)
```

</details>

{{< quiz id="fl53a" q="Why verify a webhook signature over request.get_data() and not over request.get_json()?" options="Re-serialized JSON can differ from the bytes that were signed|get_json is slower|JSON cannot be hashed" answer="0" explain="The signature covers the exact bytes. Whitespace or key order changes after parsing would break verification, or worse, let different content pass." >}}

{{< quiz id="fl53b" q="How should you decide whether an uploaded file is a PNG?" options="Check its leading magic bytes against an allow-list|Trust the file extension|Trust the Content-Type the client sent" answer="0" explain="Names and content types are controlled by the client. Content checks, plus re-encoding for images, are what you can rely on." >}}

**Further reading**

- [OWASP Cheat Sheet Series: File Upload](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)
- [Flask documentation: Uploading Files](https://flask.palletsprojects.com/en/stable/patterns/fileuploads/) and [Streaming Contents](https://flask.palletsprojects.com/en/stable/patterns/streaming/)
- [Stripe documentation: Webhook signatures](https://docs.stripe.com/webhooks#verify-events) and [RFC 2104: HMAC](https://www.rfc-editor.org/rfc/rfc2104)
- [Python documentation: hmac.compare_digest](https://docs.python.org/3/library/hmac.html#hmac.compare_digest)
- Neil Madden, *API Security in Action* (Manning, 2020), the chapters on securing service-to-service APIs.
- Gregor Hohpe and Bobby Woolf, *Enterprise Integration Patterns* (Addison-Wesley, 2003), on idempotent receivers.
- Martin Kleppmann, *Designing Data-Intensive Applications* (O'Reilly, 2017), the chapter on stream processing and exactly-once semantics.
