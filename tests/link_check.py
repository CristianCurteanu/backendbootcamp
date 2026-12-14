#!/usr/bin/env python3
"""Check that every external link in lesson Markdown still resolves (HTTP 2xx/3xx).

Usage: python3 tests/link_check.py PATH...
Slow on purpose: one request at a time, with a browser-like User-Agent and retries.
"""
from __future__ import annotations

import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

LINK = re.compile(r"\]\((https?://(?:[^()\s]|\([^()\s]*\))+)\)")
UA = {"User-Agent": "Mozilla/5.0 (compatible; BackendBootcampLinkCheck/1.0)"}


def check(url: str) -> str | None:
    last = ""
    for attempt in range(3):
        for method in ("HEAD", "GET"):
            req = urllib.request.Request(url, headers=UA, method=method)
            try:
                with urllib.request.urlopen(req, timeout=25) as r:
                    if r.status < 400:
                        return None
                    last = f"HTTP {r.status}"
            except urllib.error.HTTPError as e:
                last = f"HTTP {e.code}"
                if e.code in (403, 405, 429) and method == "HEAD":
                    continue
            except Exception as e:  # noqa: BLE001
                last = type(e).__name__
        time.sleep(1.5)
    return last


def main(argv: list[str]) -> int:
    files = [f for a in argv for f in ([Path(a)] if Path(a).is_file() else sorted(Path(a).rglob("*.md")))]
    urls: dict[str, list[str]] = {}
    for f in files:
        for u in LINK.findall(f.read_text(encoding="utf-8")):
            urls.setdefault(u.rstrip(".,"), []).append(str(f))
    bad = 0
    for u, where in sorted(urls.items()):
        err = check(u)
        if err:
            bad += 1
            print(f"BROKEN {err}: {u}\n    in {where[0]}")
    print(f"{len(urls)} unique links, {bad} broken")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
