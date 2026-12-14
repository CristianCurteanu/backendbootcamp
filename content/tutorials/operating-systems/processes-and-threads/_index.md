---
title: "Processes and Threads"
linkTitle: "Processes and Threads"
description: "Learn processes, threads, context switching, scheduling, synchronization and inter-process communication with runnable Python examples."
lead: "How an operating system runs many things at the same time."
weight: 2
level: Beginner
prerequisites: "How an Operating System Works"
faq:
  - q: "What is the difference between a process and a thread?"
    a: "A process has its own memory. Threads of one process share memory, so they are cheaper but need more care."
  - q: "Why do I need locks?"
    a: "Two threads that change the same data at the same time can corrupt it. A lock lets only one of them change it at once."
---

