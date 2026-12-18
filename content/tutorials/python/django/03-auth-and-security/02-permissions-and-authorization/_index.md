---
title: "Permissions and Authorization"
linkTitle: "Permissions and Authorization"
description: "Control what users can do with model permissions, groups, decorators, mixins and object-level rules that stop users reading or changing other people's data."
weight: 2
---

{{< part "concept" "Authorization bugs are logic bugs, and scanners do not find them" >}}

Authentication tells you who the user is. **Authorization** decides what that user may do, and mistakes here are among the most damaging web vulnerabilities. The OWASP Top 10 puts **broken access control** first: a user who can read `/orders/1042/` and simply tries `/orders/1043/` and sees someone else's order. This is an **insecure direct object reference (IDOR)**, and no framework can prevent it automatically, because only your code knows who owns what.

Django gives you two layers, and you need both:

- **Model-level permissions.** For every model Django creates four permissions (`add`, `change`, `delete`, `view`), named `app_label.action_model`, such as `blog.change_post`. You can add your own in `Meta.permissions`, for example `publish_post`. Permissions are given to users directly or, better, through **groups** (editor, support, auditor). `user.has_perm("blog.publish_post")` answers the question, and superusers always get `True`. Permissions answer "may this kind of user perform this kind of action on this model?"
- **Object-level rules.** "May Ada edit *this* post?" depends on the row: the author, a member of the same team, or a moderator. Django's permission system does not store per-object permissions. You implement them in code: **scope the queryset** (`Post.objects.visible_to(user)`) so that rows the user cannot see do not exist for that user, or write a small policy function, or use a package (`django-guardian` for per-object permissions, `django-rules` for predicates).

A strong default is **deny by default and scope by default**: every view starts from a queryset that is already filtered to what the current user may access, and returns **404 rather than 403** for objects they should not know about, so that the response does not confirm that the object exists. Decorators and mixins (`login_required`, `permission_required`, `LoginRequiredMixin`, `PermissionRequiredMixin`, `UserPassesTestMixin`) guard the *entrance* of a view. Scoped querysets guard the *data*.

Remember two details. `has_perm` results are **cached on the user object** for its lifetime (one request), so after changing a user's permissions in the same request you must reload the user. And `is_staff` only means "may enter the admin site", not "has all permissions".

```mermaid
flowchart TD
  R["Request"] --> A{"Authenticated?"}
  A -->|"no"| L["302 to login"]
  A -->|"yes"| P{"Has model permission?"}
  P -->|"no"| F["403"]
  P -->|"yes"| O["Scoped queryset: only rows this user may access"]
  O -->|"row missing"| N["404"]
  O -->|"row found"| OK["200"]
```

{{< part "code" "From permissions to object-level rules" >}}

### A blog project with a custom permission

The `Post` model adds a `publish_post` permission and a queryset method that returns the posts a user may see: published ones, their own, or all of them for superusers. After `migrate`, Django has created the permissions.

```python {output=auto}
import os
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "blog" / "migrations").mkdir(parents=True)
for name in ("blog/__init__.py", "blog/migrations/__init__.py"):
    (project / name).write_text("")

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("settings.py", """
    SECRET_KEY = "demo"
    USE_TZ = True
    ALLOWED_HOSTS = ["testserver"]
    ROOT_URLCONF = "urls"
    LOGIN_URL = "/login/"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "django.contrib.sessions", "blog"]
    MIDDLEWARE = ["django.contrib.sessions.middleware.SessionMiddleware",
                  "django.contrib.auth.middleware.AuthenticationMiddleware"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]      # fast hashing for this demo only
""")
write("blog/models.py", """
    from django.conf import settings
    from django.db import models
    from django.db.models import Q

    class PostQuerySet(models.QuerySet):
        def visible_to(self, user):
            if user.is_superuser:
                return self
            return self.filter(Q(published=True) | Q(author_id=user.pk))

    class Post(models.Model):
        author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
        title = models.CharField(max_length=100)
        published = models.BooleanField(default=False)
        objects = PostQuerySet.as_manager()

        class Meta:
            permissions = [("publish_post", "Can publish a post")]
""")
write("blog/views.py", """
    from django.contrib.auth.decorators import login_required, permission_required
    from django.contrib.auth.mixins import PermissionRequiredMixin
    from django.http import JsonResponse
    from django.shortcuts import get_object_or_404
    from django.views import View
    from blog.models import Post

    def detail_vulnerable(request, pk):                 # BUG: any visitor can read any post
        post = get_object_or_404(Post, pk=pk)
        return JsonResponse({"title": post.title, "published": post.published})

    @login_required
    def detail(request, pk):                            # scoped queryset: other people's drafts do not exist
        post = get_object_or_404(Post.objects.visible_to(request.user), pk=pk)
        return JsonResponse({"title": post.title, "published": post.published})

    @permission_required("blog.publish_post", raise_exception=True)
    def publish(request, pk):
        post = get_object_or_404(Post.objects.visible_to(request.user), pk=pk)
        post.published = True
        post.save(update_fields=["published"])
        return JsonResponse({"published": post.pk})

    @permission_required("blog.view_post")              # without raise_exception: redirect to the login page
    def audit(request):
        return JsonResponse({"posts": Post.objects.count()})

    class Remove(PermissionRequiredMixin, View):
        permission_required = "blog.delete_post"
        raise_exception = True

        def post(self, request, pk):
            deleted, _ = Post.objects.visible_to(request.user).filter(pk=pk).delete()
            return JsonResponse({"deleted": deleted})
""")
write("urls.py", """
    from django.urls import path
    from blog import views

    urlpatterns = [
        path("unsafe/<int:pk>/", views.detail_vulnerable), path("posts/<int:pk>/", views.detail),
        path("posts/<int:pk>/publish/", views.publish), path("audit/", views.audit),
        path("posts/<int:pk>/remove/", views.Remove.as_view()),
    ]
""")

sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.core.management import call_command
call_command("makemigrations", "blog", verbosity=0)
call_command("migrate", verbosity=0)

from django.contrib.auth.models import Permission
print(sorted(Permission.objects.filter(content_type__app_label="blog").values_list("codename", flat=True)))
```

### Users, groups and the permission cache

Permissions go to groups, and users join groups. `has_perm` reads and caches the permission set on the user object, so a changed permission needs a fresh instance. Superusers pass every check.

```python {cont=true}
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

User = get_user_model()
alice = User.objects.create_user("alice", password="x")
bob = User.objects.create_user("bob", password="x")
root = User.objects.create_superuser("root", password="x")

editors = Group.objects.create(name="editors")
editors.permissions.add(*Permission.objects.filter(codename__in=["publish_post", "view_post"]))

print(alice.has_perm("blog.publish_post"))
alice.groups.add(editors)
print("same object:", alice.has_perm("blog.publish_post"))          # cached before the change
alice = User.objects.get(pk=alice.pk)
print("fresh object:", alice.has_perm("blog.publish_post"), bob.has_perm("blog.publish_post"), root.has_perm("blog.publish_post"))
print(sorted(alice.get_all_permissions()))
```

### Data: two authors, one draft

```python {cont=true}
from blog.models import Post

public = Post.objects.create(author=bob, title="Public post", published=True)
secret = Post.objects.create(author=bob, title="Bob's secret draft")
print(public.pk, secret.pk, Post.objects.visible_to(alice).count(), Post.objects.visible_to(bob).count())
```

### The IDOR bug, and the scoped fix

Alice is logged in and not the author. The vulnerable view returns Bob's draft to her. The safe view starts from the scoped queryset, so the draft does not exist for her: it answers 404, as it would for an id that was never created.

```python {cont=true}
from django.test import Client

alice_client = Client()
alice_client.force_login(alice)
print("vulnerable:", alice_client.get(f"/unsafe/{secret.pk}/").json())
print("scoped:", alice_client.get(f"/posts/{secret.pk}/").status_code, alice_client.get(f"/posts/{public.pk}/").status_code)
bob_client = Client()
bob_client.force_login(bob)
print("owner:", bob_client.get(f"/posts/{secret.pk}/").json())
print("anonymous:", Client().get(f"/posts/{public.pk}/").status_code)
```

### Decorators and mixins at the door

`permission_required` with `raise_exception=True` answers 403, and without it redirects to the login page, which is right for browsers and confusing for APIs. The mixin version works the same way.

```python {cont=true}
print("publish as bob (no perm):", bob_client.post(f"/posts/{secret.pk}/publish/").status_code)
print("publish as alice (editor, not author):", alice_client.post(f"/posts/{secret.pk}/publish/").status_code)
print("publish as alice, public post:", alice_client.post(f"/posts/{public.pk}/publish/").status_code)
print("audit anonymous:", Client().get("/audit/").status_code, "| as bob:", bob_client.get("/audit/").status_code)
print("audit as alice:", alice_client.get("/audit/").json())
print("remove as alice (no delete perm):", alice_client.post(f"/posts/{public.pk}/remove/").status_code)
```

### Test the authorization matrix

Authorization rules deserve a table. Each row is a user and a request, and the expected status. Adding a role later means adding rows.

```python {cont=true}
root_client = Client()
root_client.force_login(root)
matrix = [
    ("anonymous", Client(), "get", f"/posts/{public.pk}/", 302),
    ("alice", alice_client, "get", f"/posts/{secret.pk}/", 404),
    ("bob", bob_client, "get", f"/posts/{secret.pk}/", 200),
    ("root", root_client, "get", f"/posts/{secret.pk}/", 200),
    ("bob", bob_client, "post", f"/posts/{secret.pk}/publish/", 403),
    ("root", root_client, "post", f"/posts/{secret.pk}/publish/", 200),
]
for who, client, method, url, expected in matrix:
    status = getattr(client, method)(url).status_code
    print(f"{who:<10}{method.upper():<5}{url:<22}{status} {'ok' if status == expected else 'UNEXPECTED'}")
```

```text {filename="Output"}
['add_post', 'change_post', 'delete_post', 'publish_post', 'view_post']
False
same object: False
fresh object: True False True
['blog.publish_post', 'blog.view_post']
1 2 1 2
vulnerable: {'title': "Bob's secret draft", 'published': False}
scoped: 404 200
owner: {'title': "Bob's secret draft", 'published': False}
anonymous: 302
publish as bob (no perm): 403
publish as alice (editor, not author): 404
publish as alice, public post: 200
audit anonymous: 302 | as bob: 302
audit as alice: {'posts': 2}
remove as alice (no delete perm): 403
anonymous GET  /posts/1/             302 ok
alice     GET  /posts/2/             404 ok
bob       GET  /posts/2/             200 ok
root      GET  /posts/2/             200 ok
bob       POST /posts/2/publish/     403 ok
root      POST /posts/2/publish/     200 ok
```

### Read the results

- Django created `add_post`, `change_post`, `delete_post`, `view_post` and the custom `publish_post`.
- Alice's permission check was `False` until she joined the group, still `False` on the same cached object, and `True` on a fresh object. Bob had none, and the superuser had all.
- The vulnerable view returned Bob's draft to Alice. The scoped view returned 404 for the draft and 200 for the published post, and Bob could read his own draft.
- Bob got 403 for publishing, and Alice (an editor) got 404 for Bob's draft, because the object was scoped out before the permission mattered, and 200 for the public one. The audit view, which has no `raise_exception`, redirected both anonymous visitors and Bob (who lacks the permission) to the login page, and showed the data to Alice.
- Every row of the matrix matched the expectation, so a changed rule would show up in this table.

{{< part "ops" "Keeping access control correct" >}}

- **Scope every queryset.** Make the safe path the easy one: a manager method such as `visible_to(user)` or a base view class that applies it. For multi-tenant systems filter by tenant on every query, and consider database-level protection (PostgreSQL row-level security) for the most sensitive data.
- **Prefer 404 for hidden objects.** A 403 reveals that the object exists. Use 403 where the user already knows the resource, such as an action on a page they can see.
- **Use groups, not user permissions.** Assign permissions to roles, and users to roles. It is easy to audit ("who can publish?") and avoids hundreds of one-off grants.
- **Keep permission checks next to the action.** Check in the service or model method as well as the view, if the action can be called from a management command, a task or an API. A check that exists only in one view will be bypassed by the next entry point.
- **Beware of `is_staff` and `is_superuser`.** Restrict superusers to a few people, protect the admin with MFA and network rules, and do not use `is_staff` as a general role flag.
- **Test authorization like a feature.** Write the matrix test for each resource: anonymous, other user, owner, role with permission, superuser. Include negative cases, since those are the bugs.
- **Never trust ids from the client for ownership.** Do not accept `author_id` or `tenant_id` in the request body. Set them from `request.user` on the server, as the forms lesson showed.
- **Audit changes.** Log who granted which permission and when (the admin log, or your own audit table), and review the list of privileged users on a schedule.
- **Remember related objects.** Checking `Post` is not enough if the view also exposes `post.comments` or `post.attachments`. Apply the same scoping to every related queryset, including the ones used inside serializers and templates.

| Symptom | Likely cause | First action |
|---|---|---|
| A user can open another user's page by changing the id | Unscoped `get_object_or_404(Model, pk=pk)` | Use a scoped queryset and add a negative test |
| Permission granted but `has_perm` is still `False` | Cached on the user object | Reload the user, or log out and in |
| A forbidden request redirects to login in an API | `permission_required` without `raise_exception` | Use `raise_exception=True`, or handle errors as JSON |
| A staff member sees everything in the admin | `is_superuser` is set, or permissions are broad | Review groups, remove superuser, use per-model permissions |

{{< part "impact" "What you can do now" >}}

- Use model permissions, custom permissions and groups, and explain the permission cache.
- Guard views with decorators and mixins, and choose between 302, 403 and 404 on purpose.
- Prevent IDOR with scoped querysets and server-set ownership.
- Test authorization with a table of roles, actions and expected status codes.

{{< callout type="exercise" title="Exercise: Team-scoped documents" >}}
Create a project with an app `docs` and a model `Document(team CharField, title)`. Give the user model nothing extra: store each user's team in a `Group` named `team-<name>`. Write a queryset method `for_user(user)` that returns the documents whose `team` matches one of the user's groups (names without the `team-` prefix), and all documents for superusers. Check with three users: a member of `team-red` sees only red documents, a member of both red and blue sees both, and a user without a team sees none.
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
(project / "docs" / "migrations").mkdir(parents=True)
for name in ("docs/__init__.py", "docs/migrations/__init__.py"):
    (project / name).write_text("")
(project / "settings.py").write_text(textwrap.dedent("""
    SECRET_KEY = "demo"
    INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "docs"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
"""))
(project / "docs" / "models.py").write_text(textwrap.dedent("""
    from django.db import models

    class DocumentQuerySet(models.QuerySet):
        def for_user(self, user):
            if user.is_superuser:
                return self
            teams = [name.removeprefix("team-") for name in user.groups.filter(name__startswith="team-").values_list("name", flat=True)]
            return self.filter(team__in=teams)

    class Document(models.Model):
        team = models.CharField(max_length=20)
        title = models.CharField(max_length=50)
        objects = DocumentQuerySet.as_manager()
"""))
sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command

call_command("makemigrations", "docs", verbosity=0)
call_command("migrate", verbosity=0)
from docs.models import Document

User = get_user_model()
red, blue = Group.objects.create(name="team-red"), Group.objects.create(name="team-blue")
Document.objects.create(team="red", title="r1")
Document.objects.create(team="blue", title="b1")
member, both, loner = (User.objects.create_user(n, password="x") for n in ("m", "b", "l"))
member.groups.add(red)
both.groups.add(red, blue)
titles = lambda user: sorted(Document.objects.for_user(user).values_list("title", flat=True))
assert titles(member) == ["r1"] and titles(both) == ["b1", "r1"] and titles(loner) == []
```

</details>

{{< quiz id="dj32a" q="Why return 404 instead of 403 for another user's private object?" options="A 403 confirms that the object exists|404 is faster to compute|403 is not a valid status for Django views" answer="0" explain="Scoping the queryset makes hidden objects behave exactly like missing ones, so the response leaks nothing about their existence." >}}

{{< quiz id="dj32b" q="What does has_perm('blog.change_post') check?" options="Whether the user may change posts in general, not a specific post|Whether the user owns a specific post|Whether the user is staff" answer="0" explain="Django permissions are per model and action. Per-object rules need your own code, such as scoped querysets or a package like django-guardian or rules." >}}

**Further reading**

- [Django documentation: Using the Django authentication system, permissions and authorization](https://docs.djangoproject.com/en/stable/topics/auth/default/#permissions-and-authorization)
- [OWASP Top 10: Broken Access Control](https://owasp.org/Top10/A01_2021-Broken_Access_Control/) and the [Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)
- [django-guardian](https://django-guardian.readthedocs.io/) and [rules](https://github.com/dfunckt/django-rules) for object-level permissions.
- [PostgreSQL documentation: Row security policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
- Dafydd Stuttard and Marcus Pinto, *The Web Application Hacker's Handbook*, 2nd edition (Wiley, 2011), the chapter on attacking access controls.
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021).
