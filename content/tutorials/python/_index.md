---
title: Python
linkTitle: Python
description: Learn Python for backend work. Start with the fundamentals, then explore the standard library that production code leans on every day.
lead: The first language on the bootcamp track. Learn the language, then the standard library that backend work leans on every day.
weight: 4
sections:
  - title: "Core language"
    description: "The language and the standard library. Everything else on this track builds on these two."
    per_line: 2
    tutorials:
      - title: "Python Fundamentals"
        folder: "python-fundamentals"
        description: "Syntax, data structures, functions, classes and error handling"
      - title: "Python Standard Library"
        folder: "python-standard-library"
        description: "pathlib, json, logging, asyncio and the modules that ship with Python"
  - title: "Web frameworks and tools"
    description: "Build and serve HTTP APIs and web apps, and run work in the background."
    per_line: 3
    tutorials:
      - title: "FastAPI"
        folder: "fastapi"
        description: "Async APIs, dependency injection, JWT security, deployment"
      - title: "Django"
        folder: "django"
        description: "ORM, transactions, security, REST framework, safe migrations"
      - title: "Flask"
        folder: "flask"
        description: "App factory, blueprints, SQLAlchemy, testing, Gunicorn"
      - title: "Pydantic and Data Validation"
        folder: "pydantic"
        description: "Models, settings, serialization"
      - title: "HTTP Clients"
        folder: "http-clients"
        description: "requests, httpx, retries, timeouts"
      - title: "Background Jobs"
        folder: "background-jobs"
        description: "Celery, queues, scheduling"
  - title: "Database connectors and ORMs"
    description: "Talk to SQL and NoSQL stores from Python, and manage the schema."
    per_line: 3
    tutorials:
      - title: "SQLAlchemy"
        folder: "sqlalchemy"
        description: "Core, the ORM, sessions, relationships"
      - title: "Migrations with Alembic"
        folder: "alembic"
        description: "Versioned schema changes"
      - title: "PostgreSQL Drivers"
        folder: "postgresql-drivers"
        description: "psycopg, asyncpg, pooling"
      - title: "Redis and MongoDB Clients"
        folder: "redis-and-mongodb"
        description: "redis-py, PyMongo, Motor"
      - title: "Django ORM"
        folder: "django-orm"
        description: "Models, querysets, migrations"
  - title: "Data"
    description: "Numerical computing, tables and charts for data-heavy backends and pipelines."
    per_line: 3
    tutorials:
      - title: "NumPy"
        folder: "numpy"
        description: "Arrays, broadcasting, vectorized math"
      - title: "pandas"
        folder: "pandas"
        description: "DataFrames, cleaning, joins, groupby"
      - title: "Polars"
        folder: "polars"
        description: "Fast, lazy DataFrames"
      - title: "Visualization"
        folder: "visualization"
        description: "Matplotlib, Plotly, reports"
      - title: "Jupyter and Notebooks"
        folder: "jupyter"
        description: "Exploration, reproducible analysis"
faq:
  - q: Do I need programming experience to start Python Fundamentals?
    a: No. Python Fundamentals assumes no prior programming knowledge. It starts with installing Python and running your first script, then builds up to small projects.
  - q: Which Python version do the tutorials use?
    a: The examples target Python 3.11 or newer and use only the standard library unless a lesson says otherwise.
  - q: What is the difference between Python Fundamentals and the Standard Library tutorial?
    a: Fundamentals teaches the language itself, such as syntax, data structures, functions and classes. The Standard Library tutorial teaches the modules that ship with Python, such as pathlib, json, logging and asyncio, and how to choose between them.
---
