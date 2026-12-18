---
title: 'Django'
linkTitle: 'Django'
description: Build and run production Django applications, from the request lifecycle and the ORM to security, REST APIs, async, caching, testing and safe deployments.
lead: The batteries-included framework, understood from the inside. Learn how a request travels through Django, how the ORM turns queries into SQL, and how to secure, test, scale and deploy what you build.
weight: 2
level: Intermediate
prerequisites: Python Fundamentals, and a basic knowledge of SQL and HTTP
teaches: [Request lifecycle, Migrations, ORM and query optimization, Transactions, Custom user model, Permissions, Security hardening, Django REST framework, Async views, Caching, Tasks, Testing, Deployment]
faq:
  - q: Who is the Django tutorial for?
    a: Developers who know Python and basic SQL and want to build real web applications and APIs. It goes past the official first tutorial and covers what production projects need, such as query optimization, transactions and concurrency, custom user models, security settings, caching, background tasks, testing and zero-downtime deployments.
  - q: Which versions does it use?
    a: The examples were run with Django 6.1, Django REST framework 3.18 and Python 3.12. Install them with `pip install django djangorestframework`. Where a feature depends on a version (for example the built-in tasks framework in Django 6.0 and later), the lesson says so.
  - q: Do I need to create a Django project to follow along?
    a: No. Most examples configure Django in a single script with an in-memory SQLite database, so each example runs on its own and prints real results. Lessons about project layout, migrations and management commands create a small temporary project on disk and run it.
  - q: How is it organized?
    a: Six modules cover foundations, the ORM, authentication and security, REST APIs with Django REST framework, async and background work, and production practice. Each lesson has four parts - concept, code, operations and impact - and ends with an exercise and a quiz.
---
