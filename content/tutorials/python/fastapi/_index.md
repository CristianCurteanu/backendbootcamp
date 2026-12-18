---
title: 'FastAPI'
linkTitle: 'FastAPI'
description: Build production-grade APIs with FastAPI, from ASGI and Pydantic to dependency injection, async data access, security, testing and deployment.
lead: From the first route to a service you can run in production. Learn how FastAPI works underneath, then build the parts that real services need - dependencies, data access, security, tests and observability.
weight: 1
level: Intermediate
prerequisites: Python Fundamentals, and the asyncio basics from the Python Standard Library
teaches: [ASGI, Pydantic v2, dependency injection, async SQLAlchemy, JWT authentication, middleware, testing, observability, deployment]
faq:
  - q: Who is the FastAPI tutorial for?
    a: Developers who know Python, classes and basic asyncio, and who want to build and run real HTTP APIs. It goes past the first tutorial and covers the topics that production services need, such as the request lifecycle, dependency injection, transactions, authentication, rate limiting, testing and deployment.
  - q: Which versions does it use?
    a: The examples were run with FastAPI 0.168, Starlette 1.10, Pydantic 2.14, SQLAlchemy 2.1, httpx2 2.18 and Python 3.12. Install them with `pip install fastapi httpx2 uvicorn`. (Starlette 1.10 warns that its test client prefers `httpx2` over `httpx`.) Pydantic v2 is assumed throughout. Where a feature needs a newer or older version, the lesson says so.
  - q: Do the examples need a server or a database?
    a: No. Every example calls the application in the same process with the test client, so you see real requests and responses without starting a server. Database examples use SQLite so that they run anywhere.
  - q: How is it organized?
    a: Six modules cover foundations, dependency injection and structure, async and concurrency, data access, security, and production practice. Each lesson has four parts - concept, code, operations and impact - and ends with an exercise and a quiz.
---
