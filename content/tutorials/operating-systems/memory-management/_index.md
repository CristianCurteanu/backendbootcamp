---
title: "Memory Management"
linkTitle: "Memory Management"
description: "Learn virtual memory, paging, heap allocation, swap, the OOM killer and memory-mapped files, with examples you can measure on Linux."
lead: "Virtual memory, and what happens when a machine runs out of it."
weight: 3
level: Beginner
prerequisites: "Processes and Threads"
faq:
  - q: "What is virtual memory?"
    a: "It gives each process its own private address space, which the operating system maps to real memory."
  - q: "What does the OOM killer do?"
    a: "When memory is exhausted, the Linux kernel stops a process to free memory. You can see it in the kernel log."
---

