---
title: Tutorials
linkTitle: Tutorials
description: Free backend engineering tutorials in four levels, from computer-science basics to production mastery. Each lesson covers concept, code, operations and impact.
type: tutorial
url: /tutorials/
weight: 1
cascade:
  type: tutorial
learning_map:
  - title: "Foundations"
    description: "How computers, operating systems and networks actually work."
    level: 1
    level_title: "Fundamentals"
    label: "Beginner"
    level_description: "Understands how computers, operating systems and networks work"
    per_line: 3
    tutorials:
      - title: "Computer Science Fundamentals"
        folder: "computer-science-fundamentals"
        description: "Data structures, complexity, memory"
      - title: "Operating Systems"
        folder: "operating-systems"
        description: "Processes, threads, files, I/O"
      - title: "Network & Web Protocols"
        folder: "network-web-protocols"
        description: "How data moves between machines"
  - title: "Choose your language"
    description: "Pick one language. Every other tutorial uses it for examples."
    level: 2
    level_title: "Core stack"
    label: "Junior"
    level_description: "Writes maintainable code and builds a tested, secure service with a language, a database and an API"
    per_line: 3
    tutorials:
      - title: "Python"
        description: "Fundamentals and Standard Library"
      - title: "Node.js"
        folder: "nodejs"
        description: "Runtime, event loop, streams"
      - title: "Go"
        description: "Goroutines, channels, net/http"
      - title: "Java"
        description: "JVM, collections, virtual threads"
      - title: "C# .NET"
        description: "CLR, async/await, LINQ"
      - title: "Rust"
        description: "Ownership, traits, Tokio"
  - title: "Build a service"
    description: "Write clean code, store data, expose an API, secure it and test it."
    level: 2
    per_line: 4
    tutorials:
      - title: "Software Design Principles"
        description: "SOLID, DRY, KISS, patterns, refactoring"
      - title: "Databases"
        description: "SQL, NoSQL, transactions, indexing"
      - title: "API Design & Security Basics"
        description: "REST, auth, OWASP"
      - title: "Testing & Quality Engineering"
        description: "Unit, integration, contract"
  - title: "Build and ship"
    description: "Make services reproducible and deployable."
    level: 3
    level_title: "Systems"
    label: "Intermediate"
    level_description: "Ships, runs and scales services in production"
    per_line: 3
    tutorials:
      - title: "Advanced APIs & Integration"
        description: "gRPC, GraphQL, webhooks, rate limits"
      - title: "Containers & Cloud-Native"
        description: "Docker, Kubernetes, Helm"
      - title: "CI/CD & Infrastructure as Code"
        description: "Pipelines, Terraform, GitOps"
  - title: "Run and scale"
    description: "Decouple services, see what they do, and make them fast."
    level: 3
    per_line: 3
    tutorials:
      - title: "Messaging, Events & Caching"
        description: "Queues, delivery guarantees, cache strategies"
      - title: "Observability"
        description: "Logs, metrics, traces, alerts"
      - title: "Performance Engineering"
        description: "Load testing, profiling, tuning"
  - title: "Architecture & reliability"
    description: "Design systems that survive failure."
    level: 4
    level_title: "Mastery"
    label: "Advanced"
    level_description: "Designs for scale, security, cost and teams, and picks a specialization"
    per_line: 4
    tutorials:
      - title: "Distributed Systems"
        description: "CAP, consensus, sagas"
      - title: "Reliability Engineering & Incident Culture"
        description: "SLOs, resilience, postmortems"
      - title: "Data & Event Streaming"
        description: "Kafka, Flink, data contracts"
      - title: "Platform Engineering"
        description: "Portals, golden paths, policy as code"
  - title: "Specializations"
    description: "Go deep on the area your work needs."
    level: 4
    per_line: 4
    tutorials:
      - title: "AI-Native Backends"
        description: "RAG, agents, guardrails"
      - title: "Cloud, Edge & FinOps"
        description: "Cost, edge compute, multi-cloud"
      - title: "API Productization & Interoperability"
        description: "DX, MCP, B2B integration"
      - title: "Domain & Transactional Backends"
        description: "Ledgers, sagas, regulated systems"
  - title: "Security & engineering practice"
    description: "Protect the system and the team."
    level: 4
    per_line: 4
    tutorials:
      - title: "Advanced Security & Zero Trust"
        description: "OIDC, mTLS, supply chain"
      - title: "Privacy, Compliance & AI Governance"
        description: "GDPR, SOC2, EU AI Act"
      - title: "Engineering Economics & Strategy"
        description: "Build vs. buy, debt, capacity"
      - title: "Developer Experience & Team Topologies"
        description: "DORA, cognitive load, topologies"
faq:
  - q: What order should I follow the tutorials in?
    a: Follow the levels on the learning map from top to bottom. Foundations come first, then the core stack (a language, design principles, a database, an API, tests), then systems (containers, pipelines, messaging, observability, performance), then mastery. Skip any level whose topics you already know.
  - q: What is the 4-part framework?
    a: Every lesson is built from four parts. The Concept explains why a feature exists. The Code builds it step by step. The Operations part covers running and debugging it. The Impact part measures what changed.
  - q: Which tutorials are available now?
    a: Computer Science Fundamentals, Operating Systems, Network and Web Protocols, Python (Fundamentals, the Standard Library, FastAPI, Django and Flask), Node.js and Go are live. Every other path on the map is releasing soon.
---
