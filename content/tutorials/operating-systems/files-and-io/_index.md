---
title: "Files and I/O"
linkTitle: "Files and I/O"
description: "Learn file systems, file descriptors, buffering, the page cache, blocking and non-blocking I/O, and I/O multiplexing with runnable examples."
lead: "How data moves between your program and the outside world."
weight: 4
level: Beginner
prerequisites: "Memory Management"
faq:
  - q: "What is a file descriptor?"
    a: "A small integer that a process uses to refer to an open file, socket or pipe."
  - q: "Why is non-blocking I/O important for servers?"
    a: "One thread can wait on thousands of connections instead of blocking on one."
---

