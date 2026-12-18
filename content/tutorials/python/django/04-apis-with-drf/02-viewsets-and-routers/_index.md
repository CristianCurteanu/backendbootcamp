---
title: "Viewsets and Routers"
linkTitle: "Viewsets and Routers"
description: "Expose resources with viewsets and routers, scope querysets to the caller, add custom actions, allow only needed methods, and return one error format."
weight: 2
---

{{< part "concept" "A viewset is a controller for one resource" >}}

DRF offers several levels of abstraction for views, and choosing the right one keeps code small without hiding what happens:

- **`APIView`** is the base class: you write `get()`, `post()` and so on, and DRF provides parsing, authentication, permissions, throttling and rendering around them. Use it for endpoints that are not a plain resource (a login, a webhook, a report).
- **Generic views** (`ListCreateAPIView`, `RetrieveUpdateDestroyAPIView`) combine `APIView` with mixins for the standard list, create, retrieve, update and destroy operations, driven by a `queryset` and a `serializer_class`.
- **Viewsets** group the operations of a resource in one class. `ModelViewSet` provides all of them, `ReadOnlyModelViewSet` provides list and retrieve, and `GenericViewSet` with chosen mixins gives you exactly the set you want. A **router** then generates the URL patterns (`/tasks/` and `/tasks/{pk}/`) and their names.

The hooks that matter live in a few methods. **`get_queryset()`** decides which rows the caller can see, and it is the right place for ownership scoping, for the same reasons as in the permissions lesson: rows that are not in the queryset do not exist for that user, and `get_object()` returns 404 for them. **`get_serializer_class()`** lets you use different serializers per action. **`perform_create()`** and `perform_update()` add server-controlled values such as the owner. **`@action`** adds custom endpoints (`POST /tasks/{pk}/complete/`) for operations that are not plain CRUD, such as state transitions. Model these as explicit actions instead of letting clients patch a `status` field freely.

Be deliberate about the surface. Each HTTP method you expose is something to secure, test and document. Restrict `http_method_names` (for example no `PUT`), and compose a `GenericViewSet` from the mixins you need instead of inheriting `ModelViewSet` and disabling what you do not want.

Finally, errors are part of the API. DRF produces `{"detail": "..."}` for most errors and `{"field": [...]}` for validation, which clients must special-case. A custom **exception handler** gives all errors one envelope with a stable machine-readable `code`.

```mermaid
flowchart LR
  R["Router: /tasks/ and /tasks/{pk}/"] --> VS["TaskViewSet"]
  VS --> Q["get_queryset: only the caller's rows"]
  VS --> S["get_serializer_class per action"]
  VS --> A["@action: complete, summary"]
  VS --> E["exception handler: one error envelope"]
```

{{< part "code" "A task API" >}}

### Project: models, serializers, viewset and router

The project has a `Task` model owned by a user. The viewset scopes the queryset to the caller, uses a different serializer for creating, forbids `PUT`, and has two custom actions. DRF is configured to speak JSON only, to require authentication by default and to use a custom exception handler.

```python {output=auto}
import os
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "tasks" / "migrations").mkdir(parents=True)
for name in ("tasks/__init__.py", "tasks/migrations/__init__.py"):
    (project / name).write_text("")

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("settings.py", """
    SECRET_KEY = "demo"
    USE_TZ = True
    ALLOWED_HOSTS = ["testserver"]
    ROOT_URLCONF = "urls"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "rest_framework", "tasks"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    REST_FRAMEWORK = {
        "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
        "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
        "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
        "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
        "EXCEPTION_HANDLER": "tasks.errors.handler",
    }
""")
write("tasks/models.py", """
    from django.conf import settings
    from django.db import models

    class Task(models.Model):
        owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
        title = models.CharField(max_length=100)
        done = models.BooleanField(default=False)
""")
write("tasks/serializers.py", """
    from rest_framework import serializers
    from tasks.models import Task

    class TaskSerializer(serializers.ModelSerializer):
        class Meta:
            model = Task
            fields = ["id", "title", "done"]
            read_only_fields = ["done"]                    # state changes go through the complete action

    class TaskCreateSerializer(serializers.ModelSerializer):
        class Meta:
            model = Task
            fields = ["title"]
""")
write("tasks/errors.py", """
    from rest_framework.views import exception_handler

    CODES = {400: "validation_error", 401: "not_authenticated", 403: "forbidden", 404: "not_found",
             405: "method_not_allowed", 406: "not_acceptable", 409: "conflict", 415: "unsupported_media_type"}

    def handler(exc, context):
        response = exception_handler(exc, context)
        if response is None:
            return None                                    # unhandled errors stay 500 and are logged
        data = response.data
        message = data["detail"] if isinstance(data, dict) and "detail" in data else "The request could not be processed."
        response.data = {"error": {"code": CODES.get(response.status_code, "error"), "message": str(message),
                                   "details": data if response.status_code == 400 else None}}
        return response
""")
write("tasks/views.py", """
    from rest_framework import status, viewsets
    from rest_framework.decorators import action
    from rest_framework.exceptions import APIException
    from rest_framework.response import Response
    from tasks.models import Task
    from tasks.serializers import TaskCreateSerializer, TaskSerializer

    class Conflict(APIException):                              # raised errors go through the exception handler
        status_code = 409
        default_detail = "The request conflicts with the current state."
        default_code = "conflict"

    class TaskViewSet(viewsets.ModelViewSet):
        http_method_names = ["get", "post", "patch", "delete", "head", "options"]     # no PUT

        def get_queryset(self):
            return Task.objects.filter(owner=self.request.user).order_by("id")

        def get_serializer_class(self):
            return TaskCreateSerializer if self.action == "create" else TaskSerializer

        def create(self, request, *args, **kwargs):
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            serializer.save(owner=request.user)                 # the owner comes from the request, never the body
            return Response(TaskSerializer(serializer.instance).data, status=status.HTTP_201_CREATED)

        @action(detail=True, methods=["post"])
        def complete(self, request, pk=None):
            task = self.get_object()
            if task.done:
                raise Conflict("The task is already done.")
            task.done = True
            task.save(update_fields=["done"])
            return Response(TaskSerializer(task).data)

        @action(detail=False)
        def summary(self, request):
            queryset = self.get_queryset()
            return Response({"open": queryset.filter(done=False).count(), "done": queryset.filter(done=True).count()})
""")
write("urls.py", """
    from django.urls import include, path
    from rest_framework.routers import DefaultRouter
    from tasks.views import TaskViewSet

    router = DefaultRouter()
    router.register("tasks", TaskViewSet, basename="task")
    urlpatterns = [path("api/", include(router.urls))]
""")

sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.core.management import call_command
call_command("makemigrations", "tasks", verbosity=0)
call_command("migrate", verbosity=0)

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from urls import router

for route in router.urls:
    print(route.name, str(route.pattern))
```

### Use it like a client

`APIClient` calls the full stack: routing, authentication, permissions, the viewset and the renderer. An anonymous call is refused, and a created task returns 201 with the full representation.

```python {cont=true}
User = get_user_model()
alice, bob = User.objects.create_user("alice", password="x"), User.objects.create_user("bob", password="x")
api = APIClient()
denied = api.get("/api/tasks/")
print(denied.status_code, denied.json())

api.force_authenticate(alice)
created = api.post("/api/tasks/", {"title": "Write docs", "done": True, "owner": 99}, format="json")
print(created.status_code, created.json())
api.post("/api/tasks/", {"title": "Ship it"}, format="json")
print(api.get("/api/tasks/").json())
print(api.patch("/api/tasks/1/", {"title": "Write better docs"}, format="json").json())
```

### Scoping: other people's tasks do not exist

Bob cannot read, change or complete Alice's task, and the answer is 404, not 403. A missing method is refused by the viewset.

```python {cont=true}
bob_api = APIClient()
bob_api.force_authenticate(bob)
print(bob_api.get("/api/tasks/").json(), bob_api.get("/api/tasks/1/").status_code, bob_api.post("/api/tasks/1/complete/").status_code)
print(api.put("/api/tasks/1/", {"title": "x"}, format="json").status_code, api.delete("/api/tasks/2/").status_code, api.get("/api/tasks/2/").status_code)
```

### Custom actions for state changes

`complete` is an explicit transition. A second call answers 409 with the same error envelope. The `summary` action is a collection-level endpoint.

```python {cont=true}
print(api.post("/api/tasks/1/complete/").json())
print(api.post("/api/tasks/1/complete/").json())
print(api.get("/api/tasks/summary/").json())
```

### One error format for every failure

Validation errors, a wrong content type and an unacceptable `Accept` header all use the same envelope, with a stable `code` that clients can switch on.

```python {cont=true}
print(api.post("/api/tasks/", {"title": ""}, format="json").json())
print(api.post("/api/tasks/", "title=x", content_type="application/x-www-form-urlencoded").json()["error"]["code"])
print(api.get("/api/tasks/", HTTP_ACCEPT="application/xml").json()["error"]["code"])
```

```text {filename="Output"}
task-list ^tasks/$
task-list ^tasks\.(?P<format>[a-z0-9]+)/?$
task-summary ^tasks/summary/$
task-summary ^tasks/summary\.(?P<format>[a-z0-9]+)/?$
task-detail ^tasks/(?P<pk>[^/.]+)/$
task-detail ^tasks/(?P<pk>[^/.]+)\.(?P<format>[a-z0-9]+)/?$
task-complete ^tasks/(?P<pk>[^/.]+)/complete/$
task-complete ^tasks/(?P<pk>[^/.]+)/complete\.(?P<format>[a-z0-9]+)/?$
api-root 
api-root <drf_format_suffix:format>
403 {'error': {'code': 'forbidden', 'message': 'Authentication credentials were not provided.', 'details': None}}
201 {'id': 1, 'title': 'Write docs', 'done': False}
[{'id': 1, 'title': 'Write docs', 'done': False}, {'id': 2, 'title': 'Ship it', 'done': False}]
{'id': 1, 'title': 'Write better docs', 'done': False}
[] 404 404
405 204 404
{'id': 1, 'title': 'Write better docs', 'done': True}
{'error': {'code': 'conflict', 'message': 'The task is already done.', 'details': None}}
{'open': 0, 'done': 1}
{'error': {'code': 'validation_error', 'message': 'The request could not be processed.', 'details': {'title': ['This field may not be blank.']}}}
unsupported_media_type
not_acceptable
```

### Read the results

- The router generated the list and detail routes, the two custom actions and the API root, each with a name for `reverse()`.
- The anonymous call was refused with 403 and the standard envelope. The created task ignored the `done` and `owner` values from the body, and the owner was set by the server.
- Bob saw an empty list and got 404 for Alice's task, `PUT` returned 405, and deleting and then reading a task gave 204 and 404.
- `complete` changed the state once, and the second call raised `Conflict`, which the exception handler turned into the 409 envelope (an error returned with `Response(...)` directly would skip the handler, so raise exceptions for errors). The summary counted open and finished tasks in the caller's scope.
- A blank title, a form-encoded body and an XML `Accept` header gave `validation_error`, `unsupported_media_type` and `not_acceptable` in one structure.

{{< part "ops" "Operating an API surface" >}}

- **Scope in `get_queryset()`, not in each method.** Every action then inherits it, including `retrieve`, `update`, `destroy` and custom actions that call `get_object()`.
- **Compose viewsets from mixins.** `GenericViewSet` plus `ListModelMixin` and `CreateModelMixin` exposes only list and create. The surface you do not expose cannot be attacked or misused.
- **Model transitions as actions.** A `POST /orders/{id}/cancel/` has clear rules, can check the current state, and is easy to audit. A free `status` field on `PATCH` allows every transition.
- **Choose status codes with care.** 201 for creation, 204 for deletion, 400 for validation, 404 for hidden objects, 409 for state conflicts, 422 is not used by DRF by default. Document the set you use.
- **Configure the renderer and parser lists.** Remove `BrowsableAPIRenderer` in production, unless you want it, and accept only the content types you need. Fewer parsers means a smaller attack surface.
- **Do not leave `DEFAULT_PERMISSION_CLASSES` open.** The default is `AllowAny`. Set `IsAuthenticated` (or stricter) globally, and open specific views on purpose.
- **Document the API.** `drf-spectacular` generates an OpenAPI schema from serializers and viewsets. Add the schema snapshot check from the FastAPI tutorial's API evolution lesson to your CI.
- **Log unhandled exceptions.** The handler above returns `None` for unexpected errors, so Django logs them and returns 500. Send these logs to an error tracker, and include a request id in logs and error responses.
- **Keep views thin.** A viewset method that grows beyond serialization and a service call is a sign that business logic should move to a service function or model method.

| Symptom | Likely cause | First action |
|---|---|---|
| A user can see another user's objects | `queryset = Model.objects.all()` on the viewset | Override `get_queryset()` with the scope, and add a negative test |
| 403 when 401 is expected | `SessionAuthentication` has no `WWW-Authenticate` header | Use a token or JWT scheme for non-browser clients, which answers 401 |
| PUT and DELETE exist but nobody planned them | `ModelViewSet` exposes everything | Compose mixins or restrict `http_method_names` |
| Clients parse errors with special cases | Several error shapes | Add a custom exception handler with one envelope |

{{< part "impact" "What you can do now" >}}

- Choose between `APIView`, generic views and viewsets, and generate URLs with routers.
- Scope data in `get_queryset()`, vary serializers per action, and set server-controlled values in `perform_create()`.
- Add custom actions for state transitions, and expose only the methods you need.
- Return one consistent error envelope for every failure.

{{< callout type="exercise" title="Exercise: A read-only viewset with a search action" >}}
Create a project with a `Note(owner, text)` model and a `NoteViewSet` built from `GenericViewSet` with `ListModelMixin` and `RetrieveModelMixin` only. Scope it to the caller. Add a collection action `search` (`GET /notes/search/?q=word`) that returns the caller's notes whose text contains the word (case-insensitive), and returns 400 when `q` is missing. Check that `POST /notes/` gives 405, that Bob cannot find Alice's notes with `search`, and that a missing `q` gives 400.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "notes" / "migrations").mkdir(parents=True)
for name in ("notes/__init__.py", "notes/migrations/__init__.py"):
    (project / name).write_text("")
(project / "settings.py").write_text(textwrap.dedent("""
    SECRET_KEY = "demo"
    ALLOWED_HOSTS = ["testserver"]
    ROOT_URLCONF = "urls"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "rest_framework", "notes"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    REST_FRAMEWORK = {"DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"]}
"""))
(project / "notes" / "models.py").write_text(textwrap.dedent("""
    from django.conf import settings
    from django.db import models

    class Note(models.Model):
        owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
        text = models.CharField(max_length=200)
"""))
(project / "notes" / "views.py").write_text(textwrap.dedent("""
    from rest_framework import mixins, serializers, viewsets
    from rest_framework.decorators import action
    from rest_framework.response import Response
    from notes.models import Note

    class NoteSerializer(serializers.ModelSerializer):
        class Meta:
            model = Note
            fields = ["id", "text"]

    class NoteViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
        serializer_class = NoteSerializer

        def get_queryset(self):
            return Note.objects.filter(owner=self.request.user).order_by("id")

        @action(detail=False)
        def search(self, request):
            word = request.query_params.get("q")
            if not word:
                return Response({"q": "This query parameter is required."}, status=400)
            return Response(self.get_serializer(self.get_queryset().filter(text__icontains=word), many=True).data)
"""))
(project / "urls.py").write_text(textwrap.dedent("""
    from django.urls import include, path
    from rest_framework.routers import SimpleRouter
    from notes.views import NoteViewSet

    router = SimpleRouter()
    router.register("notes", NoteViewSet, basename="note")
    urlpatterns = [path("", include(router.urls))]
"""))
sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient

call_command("makemigrations", "notes", verbosity=0)
call_command("migrate", verbosity=0)
from notes.models import Note

User = get_user_model()
alice, bob = User.objects.create_user("alice", password="x"), User.objects.create_user("bob", password="x")
Note.objects.create(owner=alice, text="Buy Milk")
Note.objects.create(owner=alice, text="Call mom")
a, b = APIClient(), APIClient()
a.force_authenticate(alice)
b.force_authenticate(bob)
assert [n["text"] for n in a.get("/notes/search/", {"q": "milk"}).json()] == ["Buy Milk"]
assert b.get("/notes/search/", {"q": "milk"}).json() == []
assert a.post("/notes/", {"text": "x"}, format="json").status_code == 405
assert a.get("/notes/search/").status_code == 400
```

</details>

{{< quiz id="dj42a" q="Where should ownership scoping live in a viewset?" options="In get_queryset(), so every action inherits it|Only in the list method|In the template" answer="0" explain="get_object() and the standard actions all start from get_queryset(). Scoping there covers retrieve, update, delete and custom actions at once." >}}

{{< quiz id="dj42b" q="Why model a state change as an @action instead of a PATCH on a status field?" options="Each transition has its own rules, checks and audit point|Actions are faster|PATCH is not allowed in DRF" answer="0" explain="An explicit action can verify the current state and the caller's rights for that transition, instead of accepting any value for status." >}}

**Further reading**

- [Django REST framework: Viewsets](https://www.django-rest-framework.org/api-guide/viewsets/), [Routers](https://www.django-rest-framework.org/api-guide/routers/) and [Exceptions](https://www.django-rest-framework.org/api-guide/exceptions/)
- [Django REST framework: Generic views](https://www.django-rest-framework.org/api-guide/generic-views/)
- [drf-spectacular: OpenAPI 3 schema generation](https://drf-spectacular.readthedocs.io/)
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110) for status codes and methods.
- Leonard Richardson, Mike Amundsen and Sam Ruby, *RESTful Web APIs* (O'Reilly, 2013).
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021).
