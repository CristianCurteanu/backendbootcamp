---
title: 'Flask'
linkTitle: 'Flask'
description: Build and run production Flask services, from WSGI and the app factory to blueprints, SQLAlchemy, security, APIs, testing, observability and deployment.
lead: The small framework, understood in depth. Learn what happens inside every request, then build the parts that real services need - structure, data access, security, validation, tests and a safe release process.
weight: 3
level: Intermediate
prerequisites: Python Fundamentals, and a basic knowledge of SQL and HTTP
teaches: [WSGI, Application factory, Blueprints, Jinja2, SQLAlchemy sessions, Migrations, Concurrency control, Sessions and CSRF, Authorization, Pydantic validation, Pagination, Webhooks, Testing, Observability, Gunicorn]
faq:
  - q: Who is the Flask tutorial for?
    a: Developers who know Python and basic SQL and want to build and operate real web services. It goes past the official quickstart and covers what production projects need, such as the application factory, query optimization, transactions and concurrency, session and CSRF security, authorization, request validation, background jobs, observability and deployment.
  - q: Which versions does it use?
    a: The examples were run with Flask 3.1, Werkzeug 3.1, Flask-SQLAlchemy 3.1, SQLAlchemy 2.1, Flask-Migrate 4.1, Pydantic 2.14, Gunicorn and Python 3.12. Install them with `pip install flask flask-sqlalchemy flask-migrate pydantic gunicorn`. Where a feature depends on a version, such as the `TRUSTED_HOSTS` setting in Flask 3.1, the lesson says so.
  - q: Do I need to create a project to follow along?
    a: No. Most examples are single scripts that build an app in memory and call it with the test client, so each one runs on its own and prints real results. Lessons about migrations, testing and deployment create a small temporary project on disk and run the real tools, including the flask command, pytest and Gunicorn.
  - q: How is it organized?
    a: Six modules cover foundations, structure and extensions, data access, security, building APIs and production practice. Each lesson has four parts - concept, code, operations and impact - and ends with an exercise and a quiz.
---
