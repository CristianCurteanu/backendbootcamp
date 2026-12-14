---
title: "Web Protocols"
linkTitle: "Web Protocols"
description: "Learn HTTP/1.1, HTTP/2, HTTP/3 with QUIC, WebSockets and Server-Sent Events, with runnable examples and the reasons each one exists."
lead: "From HTTP/1.1 to HTTP/3, plus connections that stay open."
weight: 2
level: Beginner
prerequisites: "Networking Basics"
faq:
  - q: "Which HTTP version should my server use?"
    a: "Serve HTTP/2 or HTTP/3 to browsers when your server or CDN supports it, and keep HTTP/1.1 as the fallback."
  - q: "When should I use WebSockets instead of Server-Sent Events?"
    a: "Use Server-Sent Events when only the server sends data. Use WebSockets when both sides send messages."
---

