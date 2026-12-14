---
title: "WebDAV"
linkTitle: "WebDAV"
description: "Learn how WebDAV extends HTTP with methods like PROPFIND, MKCOL and COPY to manage remote files, and how to read its XML multi-status responses."
weight: 2
---

{{< part "concept" "Why WebDAV" >}}

**WebDAV** (Web Distributed Authoring and Versioning) turns an HTTP server into a **remote file system**. It reuses everything of HTTP: URLs, authentication, TLS, proxies and port 443. Because of this it works where FTP and SSH are blocked. Many products offer it: file sync services, content systems, calendars and contacts (CalDAV and CardDAV are built on it), and operating systems can mount it as a drive.

It adds new **methods** to HTTP:
- `PROPFIND` reads **properties** (name, size, dates) of a resource, and of its children with the header `Depth: 1`.
- `MKCOL` creates a collection (a folder). `COPY` and `MOVE` copy or move a resource, with the target in the `Destination` header.
- `PROPPATCH` changes properties. `LOCK` and `UNLOCK` prevent edits from colliding.
- The normal methods keep their meaning: `GET` downloads, `PUT` uploads, `DELETE` removes.

Answers that cover several resources use the status **207 Multi-Status**, with an **XML** body in the namespace `DAV:`. Each `response` element has an `href` and a `propstat` with the property values and a status.

WebDAV adds file-oriented methods to ordinary HTTP.

```mermaid
flowchart LR
  C["Client"] -->|"PROPFIND, MKCOL, COPY, MOVE, LOCK"| S["HTTP server"]
  C -->|"GET, PUT, DELETE"| S
  S -->|"207 Multi-Status with XML"| C
```

{{< part "code" "A tiny WebDAV server and a PROPFIND" >}}

### A tiny WebDAV server

A handler with PROPFIND, PUT, GET and DELETE over an in-memory store.

```python {output=auto}
import http.client
import http.server
import threading
import xml.etree.ElementTree as ET

STORE: dict[str, bytes] = {"/docs/a.txt": b"alpha", "/docs/b.txt": b"bravo!"}

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, status: int, body: bytes = b"", content_type: str = "text/plain") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PROPFIND(self) -> None:
        if self.headers.get("Depth", "infinity") == "0":
            self.reply(400, b"this demo supports Depth: 1 only")
            return
        prefix = self.path.rstrip("/") + "/"
        rows = "".join(
            f"<D:response><D:href>{path}</D:href><D:propstat><D:prop>"
            f"<D:getcontentlength>{len(data)}</D:getcontentlength></D:prop>"
            f"<D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>"
            for path, data in sorted(STORE.items()) if path.startswith(prefix)
        )
        xml = f'<?xml version="1.0" encoding="utf-8"?><D:multistatus xmlns:D="DAV:">{rows}</D:multistatus>'
        self.reply(207, xml.encode(), "application/xml; charset=utf-8")

    def do_PUT(self) -> None:
        STORE[self.path] = self.rfile.read(int(self.headers["Content-Length"]))
        self.reply(201)

    def do_GET(self) -> None:
        self.reply(200, STORE[self.path]) if self.path in STORE else self.reply(404)

    def do_DELETE(self) -> None:
        self.reply(204) if STORE.pop(self.path, None) is not None else self.reply(404)

    def log_message(self, *args: object) -> None:
        pass

```

### Start it and call it

A helper sends requests, and each WebDAV method is used once.

```python {cont=true}
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)

def call(method: str, path: str, body: bytes | None = None, headers: dict | None = None) -> tuple[int, bytes]:
    conn.request(method, path, body=body, headers=headers or {})
    response = conn.getresponse()
    return response.status, response.read()

print("PUT     ", call("PUT", "/docs/c.txt", b"charlie")[0])
status, body = call("PROPFIND", "/docs/", headers={"Depth": "1"})
print("PROPFIND", status)
namespace = {"D": "DAV:"}
for response in ET.fromstring(body).findall("D:response", namespace):
    print("  ", response.findtext("D:href", namespaces=namespace), response.findtext(".//D:getcontentlength", namespaces=namespace))
print("GET     ", call("GET", "/docs/c.txt"))
print("DELETE  ", call("DELETE", "/docs/c.txt")[0], "| then GET:", call("GET", "/docs/c.txt")[0])
conn.close()
server.shutdown()
```

```text {filename="Output"}
PUT      201
PROPFIND 207
   /docs/a.txt 5
   /docs/b.txt 6
   /docs/c.txt 7
GET      (200, b'charlie')
DELETE   204 | then GET: 404
```

- `PROPFIND` is not a standard HTTP method, but `http.client` lets you send any method name.
- The multi-status body is XML. The namespace `DAV:` must be given when you search elements.

{{< part "ops" "WebDAV in production" >}}

- **Always use HTTPS.** WebDAV logins and files travel in HTTP, so protect them with TLS and strong authentication.
- **Proxies and gateways often block unknown methods** like `PROPFIND`. If a client fails with a `405` or `501`, allow the WebDAV methods in the proxy.
- **Depth: infinity is expensive.** Listing a huge tree in one call can overload a server. Many servers refuse it. Use `Depth: 1` and walk the tree.
- **Locks and concurrency:** use `LOCK`, or conditional requests (`If-Match` with ETags), so that two people do not overwrite each other.
- **Limit uploads:** set maximum body sizes and quotas.
- **Parse XML safely.** XML from a server (or a client) can contain tricks (entity expansion). Use the `defusedxml` package for untrusted XML.
- **Compare with S3-style object storage:** for application storage, signed URLs for an object store are simpler. Use WebDAV when users need to mount a drive, or when a product already speaks it (CalDAV, CardDAV).

| Symptom | Likely cause | First action |
|---|---|---|
| `405 Method Not Allowed` for `PROPFIND` | A proxy or server blocks WebDAV methods | Enable the methods, check the `Allow` header |
| Listing is very slow | `Depth: infinity` on a large tree | Use `Depth: 1` |
| Changes get overwritten | No locks and no ETag checks | Use `LOCK`, or `If-Match` |

{{< part "impact" "What you can do now" >}}

- Explain WebDAV methods, collections, properties and the 207 Multi-Status response.
- Send a `PROPFIND` and read the XML result.
- Choose between WebDAV, SFTP and object storage, and secure a WebDAV service.

{{< callout type="exercise" title="Exercise: Parse a multi-status response" >}}
Write `parse_multistatus(xml_text)` that returns a list of `(href, size)` pairs, with `size` as an `int`, or `None` if the property is missing (collections have no size). Folder entries must still be listed. Then write `total_size(entries)` that adds the known sizes.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import xml.etree.ElementTree as ET

NS = {"D": "DAV:"}

def parse_multistatus(xml_text: str) -> list[tuple[str, int | None]]:
    root = ET.fromstring(xml_text)
    if root.tag != "{DAV:}multistatus":
        raise ValueError("not a multistatus document")
    entries = []
    for response in root.findall("D:response", NS):
        href = response.findtext("D:href", namespaces=NS)
        size_text = response.findtext(".//D:getcontentlength", namespaces=NS)
        entries.append((href, int(size_text) if size_text is not None else None))
    return entries

def total_size(entries: list[tuple[str, int | None]]) -> int:
    return sum(size for _, size in entries if size is not None)

xml_text = """<?xml version="1.0"?>
<D:multistatus xmlns:D="DAV:">
  <D:response><D:href>/docs/</D:href><D:propstat><D:prop><D:resourcetype><D:collection/></D:resourcetype></D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>
  <D:response><D:href>/docs/a.txt</D:href><D:propstat><D:prop><D:getcontentlength>5</D:getcontentlength></D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>
  <D:response><D:href>/docs/b.txt</D:href><D:propstat><D:prop><D:getcontentlength>6</D:getcontentlength></D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat></D:response>
</D:multistatus>"""
entries = parse_multistatus(xml_text)
assert entries == [("/docs/", None), ("/docs/a.txt", 5), ("/docs/b.txt", 6)]
assert total_size(entries) == 11
try:
    parse_multistatus("<other/>")
except ValueError:
    pass
else:
    raise AssertionError("a wrong root element must be rejected")
```

</details>

{{< quiz id="dav1" q="Which HTTP status carries a WebDAV answer about several resources?" options="207 Multi-Status|201 Created|304 Not Modified" answer="0" explain="207 means that the XML body holds a separate status for each resource." >}}

**Further reading**

- [RFC 4918: HTTP Extensions for Web Distributed Authoring and Versioning (WebDAV)](https://www.rfc-editor.org/rfc/rfc4918)
- [MDN: HTTP request methods](https://developer.mozilla.org/en-US/docs/Web/HTTP/Methods)
- [Python Library: http.client](https://docs.python.org/3/library/http.client.html)
