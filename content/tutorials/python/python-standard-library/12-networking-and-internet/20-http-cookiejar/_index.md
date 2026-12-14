---
title: 'Cookie handling for HTTP clients'
description: 'Keep cookies between HTTP requests with http.cookiejar and urllib. Log in once, then send the session cookie automatically.'
linkTitle: 'Cookie handling for HTTP clients'
weight: 20
---

{{< part "concept" "Why cookiejar" >}}

A browser stores cookies and sends them back. A script that calls a website must do the same, or the site forgets who you are after the first request. **http.cookiejar** stores cookies. With `urllib`, an `HTTPCookieProcessor` fills and uses the jar automatically.

{{< part "code" "Log in once, stay logged in" >}}

A local server sets a cookie at `/login` and reads it at `/me`.

```python {output=auto}
import http.cookiejar
import http.server
import threading
import urllib.request

class App(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/login":
            self.send_response(200)
            self.send_header("Set-Cookie", "session=abc123; Path=/; HttpOnly")
            body = b"logged in"
        else:
            cookie = self.headers.get("Cookie", "")
            self.send_response(200)
            body = f"cookie header: {cookie}".encode()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass

server = http.server.HTTPServer(("127.0.0.1", 0), App)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

print(opener.open(f"{base}/login", timeout=2).read())
print(opener.open(f"{base}/me", timeout=2).read())
print([(c.name, c.value) for c in jar])

server.shutdown()
server.server_close()
```

```text {filename="Output"}
b'logged in'
b'cookie header: session=abc123'
[('session', 'abc123')]
```

- `CookieJar()` keeps cookies in memory. `MozillaCookieJar(path)` and `LWPCookieJar(path)` save to a file.
- The opener adds a `Cookie` header on later requests to the same host.
- Iterate over the jar to see the stored `Cookie` objects.

{{< part "ops" "Pitfalls and checks" >}}

- Cookies for `localhost` and IP addresses follow strict rules. In the example it works because the host and path match.
- A cookie with `Secure` is not sent over plain `http://`. Test with HTTPS.
- A cookie file contains **session secrets**. Give it permission `600` and never commit it.
- Call `jar.clear()` after logout.
- For many API calls, `requests.Session()` or `httpx.Client()` does the same with less code.

{{< part "impact" "What you can do now" >}}

- Keep a session between requests in a script.
- Save and load cookies from a file.
- Protect cookie files like passwords.

{{< quiz id="cj1" q="What does HTTPCookieProcessor do?" options="Fills and uses the cookie jar|Encrypts cookies|Deletes cookies" answer="1" explain="It stores `Set-Cookie` values and sends them back automatically." >}}
