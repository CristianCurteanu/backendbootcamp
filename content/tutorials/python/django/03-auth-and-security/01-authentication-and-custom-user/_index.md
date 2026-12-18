---
title: "Authentication and a Custom User"
linkTitle: "Authentication and a Custom User"
description: "Start with a custom user model, store passwords safely and upgrade old hashes, validate passwords, understand sessions, and write an authentication backend."
weight: 1
---

{{< part "concept" "Identity is the part you cannot change later" >}}

**Authentication** answers "who is making this request?", and **authorization** (next lesson) answers "what may they do?". Django ships with a complete authentication system: a `User` model, password hashing, sessions, login and logout helpers, and decorators. Most of the work in a real project is choosing a few settings well, because several choices are expensive to change after launch.

**Use a custom user model from the first migration.** `AUTH_USER_MODEL` must be set before the first `migrate`, because other tables hold foreign keys to the user table, and swapping the model later means rewriting migrations and data. Even if the default `User` is enough today, subclass `AbstractUser` (keeps all fields, lets you add some) or `AbstractBaseUser` (a minimal base for full control) in your own app. Reference the model with `settings.AUTH_USER_MODEL` in foreign keys and with `get_user_model()` in code, and never import `django.contrib.auth.models.User` directly.

**Passwords** are stored as salted hashes produced by a deliberately slow algorithm (PBKDF2 by default, Argon2 if installed), written as `algorithm$iterations$salt$hash`. Django upgrades a hash to the preferred hasher when the user logs in, because only then does it hold the plain password. Validators (`AUTH_PASSWORD_VALIDATORS`) reject weak new passwords: too short, common, numeric only, or similar to the user's attributes.

**Sessions** make a stateless protocol feel stateful. After `login()`, Django stores the user's id (and a hash of their password) in the session, and the browser keeps only a random session id in a cookie. The session data lives in the database, cache, files or a signed cookie, depending on `SESSION_ENGINE`. Three properties matter:

- `login()` **rotates the session key** and keeps the data, which prevents session fixation (an attacker planting a known id).
- Changing a user's password **invalidates their other sessions**, because the session stores a hash derived from the password and every request compares it.
- The cookie needs `Secure`, `HttpOnly` and `SameSite` flags in production.

An **authentication backend** is a class with `authenticate()` and `get_user()`. You can add one to sign in by email in any case, with a one-time code or with an external identity provider, and Django tries the configured backends in order.

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Django
  participant DB as Database
  B->>S: POST /login (email, password)
  S->>DB: backend.authenticate() + check hash
  S->>DB: login(): rotate session key, store user id + auth hash
  S-->>B: Set-Cookie: sessionid (HttpOnly, Secure)
  B->>S: GET /profile (cookie)
  S->>DB: load session, verify hash, set request.user
```

{{< part "code" "A project with email login" >}}

### Write the project and migrate

A user model must exist in an app that is importable when Django starts, so the example writes a small project to a temporary directory and imports it. The user logs in with an email, there is a custom backend, a legacy hasher is listed second (for the upgrade demonstration), and password validators are on.

```python {output=auto}
import os
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "accounts" / "migrations").mkdir(parents=True)
for name in ("accounts/__init__.py", "accounts/migrations/__init__.py"):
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
    INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "django.contrib.sessions", "accounts"]
    AUTH_USER_MODEL = "accounts.User"
    AUTHENTICATION_BACKENDS = ["accounts.backends.CaseInsensitiveEmailBackend"]
    MIDDLEWARE = ["django.contrib.sessions.middleware.SessionMiddleware",
                  "django.contrib.auth.middleware.AuthenticationMiddleware"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher",
                        "django.contrib.auth.hashers.MD5PasswordHasher"]      # MD5 only to read imported legacy hashes
    AUTH_PASSWORD_VALIDATORS = [
        {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
        {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
        {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
        {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    ]
""")
write("accounts/models.py", """
    from django.contrib.auth.models import AbstractUser, BaseUserManager
    from django.db import models

    class UserManager(BaseUserManager):
        use_in_migrations = True

        def create_user(self, email, password=None, **extra):
            if not email:
                raise ValueError("An email address is required")
            user = self.model(email=self.normalize_email(email), **extra)
            user.set_password(password)
            user.save(using=self._db)
            return user

    class User(AbstractUser):
        username = None                                # the email is the identifier
        email = models.EmailField(unique=True)
        USERNAME_FIELD = "email"
        REQUIRED_FIELDS = []
        objects = UserManager()
""")
write("accounts/backends.py", """
    from django.contrib.auth import get_user_model
    from django.contrib.auth.backends import ModelBackend

    class CaseInsensitiveEmailBackend(ModelBackend):
        def authenticate(self, request, username=None, password=None, **kwargs):
            email = kwargs.get("email", username)
            if email is None or password is None:
                return None
            User = get_user_model()
            try:
                user = User.objects.get(email__iexact=email)
            except User.DoesNotExist:
                User().set_password(password)          # spend the same time, so timing does not reveal valid emails
                return None
            if user.check_password(password) and self.user_can_authenticate(user):
                return user
            return None
""")
write("accounts/views.py", """
    from django.contrib.auth import authenticate, login, logout
    from django.contrib.auth.decorators import login_required
    from django.http import JsonResponse

    def login_view(request):
        user = authenticate(request, email=request.POST.get("email"), password=request.POST.get("password"))
        if user is None:
            return JsonResponse({"error": "invalid credentials"}, status=400)
        login(request, user)
        return JsonResponse({"user": user.email})

    def logout_view(request):
        logout(request)
        return JsonResponse({"ok": True})

    @login_required
    def profile(request):
        return JsonResponse({"email": request.user.email, "cart": request.session.get("cart", [])})

    def visit(request):
        request.session["cart"] = ["pen"]               # anonymous session data
        return JsonResponse({"key_set": True})
""")
write("urls.py", """
    from django.urls import path
    from accounts import views

    urlpatterns = [path("login/", views.login_view), path("logout/", views.logout_view),
                   path("profile/", views.profile), path("visit/", views.visit)]
""")

sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.core.management import call_command
call_command("makemigrations", "accounts", verbosity=0)
call_command("migrate", verbosity=0)

from django.contrib.auth import get_user_model
User = get_user_model()
ada = User.objects.create_user("Ada@Example.COM", "correct horse battery")
print(User.__module__, ada.email, User.USERNAME_FIELD)
```

### How passwords are stored

The stored value names the algorithm, the work factor and the salt. Two users with the same password get different hashes. A hash imported from an older system with a weaker hasher is upgraded the first time its owner signs in.

```python {cont=true}
from django.contrib.auth.hashers import check_password, identify_hasher, make_password

first, second = make_password("same password"), make_password("same password")
print(first.split("$")[0], first != second, check_password("same password", first), check_password("wrong", first))
print(identify_hasher(first).algorithm, first.split("$")[1].isdigit())

legacy = User.objects.create(email="legacy@example.com", password=make_password("old-secret-pw", hasher="md5"))
print("before:", identify_hasher(legacy.password).algorithm)
print(legacy.check_password("old-secret-pw"))
legacy.refresh_from_db()
print("after login:", identify_hasher(legacy.password).algorithm)
```

### Reject weak passwords

`validate_password()` runs every configured validator and collects the messages. Call it in your registration and password-change forms.

```python {cont=true}
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

for candidate in ("short", "password1234", "1234567890123", "ada@example.com"):
    try:
        validate_password(candidate, user=ada)
        print(candidate, "ok")
    except ValidationError as error:
        print(candidate, "->", error.messages[0][:60])
validate_password("correct horse battery", user=ada)
print("passphrase accepted")
```

### Log in, and keep the session safe

The test client sends cookies like a browser. An anonymous visitor gets a session with a cart. After `login()`, the session key changes (fixation protection) and the cart stays. Without a session, `@login_required` redirects to the login page with a `next` parameter.

```python {cont=true}
from django.test import Client

client = Client()
print(client.get("/profile/").status_code, client.get("/profile/")["Location"])
print(client.post("/login/", {"email": "ada@example.com", "password": "nope"}).status_code)
client.get("/visit/")
before = client.cookies["sessionid"].value
login_response = client.post("/login/", {"email": "ADA@example.com", "password": "correct horse battery"})
print(login_response.status_code, login_response.json())
after = client.cookies["sessionid"].value
print("session rotated:", before != after, "| httponly:", bool(client.cookies["sessionid"]["httponly"]))
print(client.get("/profile/").json())
client.post("/logout/")
print(client.get("/profile/").status_code)
```

### Changing the password ends the other sessions

The session stores a hash derived from the password. After the password changes, every other browser's session no longer matches and is treated as anonymous. The browser that changed the password stays signed in by calling `update_session_auth_hash`.

```python {cont=true}
laptop, phone = Client(), Client()
for device in (laptop, phone):
    device.post("/login/", {"email": "ada@example.com", "password": "correct horse battery"})
print(laptop.get("/profile/").status_code, phone.get("/profile/").status_code)

ada.refresh_from_db()
ada.set_password("a brand new passphrase")
ada.save()
print("after password change:", laptop.get("/profile/").status_code, phone.get("/profile/").status_code)
```

```text {filename="Output"}
accounts.models Ada@example.com email
pbkdf2_sha256 True True False
pbkdf2_sha256 True
before: md5
True
after login: pbkdf2_sha256
short -> This password is too short. It must contain at least 10 char
password1234 -> This password is too common.
1234567890123 -> This password is too common.
ada@example.com -> The password is too similar to the email.
passphrase accepted
302 /login/?next=/profile/
400
200 {'user': 'Ada@example.com'}
session rotated: True | httponly: True
{'email': 'Ada@example.com', 'cart': ['pen']}
302
200 200
after password change: 302 302
```

### Read the results

- The model lives in `accounts.models`, the email is the identifier, and the hash string starts with `pbkdf2_sha256`. Two equal passwords produced different hashes, because the salt differs.
- The imported MD5 hash was accepted once and was rewritten as PBKDF2 right after the check, without any user action.
- The validators rejected a short password, two common ones (the numeric string was also on the common list) and one similar to the email, and accepted the long passphrase.
- An anonymous request was redirected to the login page, a wrong password gave 400, and a valid email in a different case worked through the custom backend. The session id changed at login, the cookie was `HttpOnly`, and the anonymous cart survived.
- After the password changed, both old sessions were signed out.

{{< part "ops" "Running authentication in production" >}}

- **Decide on the user model on day one.** Add `AUTH_USER_MODEL` before the first migration, even as an empty subclass of `AbstractUser`. Keep profile data in the user model or a one-to-one profile model, and use the email as the identifier only with a case-insensitive unique constraint (a `UniqueConstraint(Lower("email"))`) to avoid duplicates that differ in case.
- **Use a strong hasher and raise the cost with hardware.** Install `argon2-cffi` and put `Argon2PasswordHasher` first, or rely on the default PBKDF2, and keep the older hashers after it so that existing users upgrade at login. Remove weak hashers such as MD5 from the list as soon as the migration of users is finished.
- **Throttle sign-in.** Django does not limit login attempts. Add rate limiting by account and IP at the proxy or with a package such as `django-axes` or `django-ratelimit`, and consider lock-outs with care, since they can be used to block real users.
- **Do not reveal which part failed.** Return the same message for an unknown email and a wrong password, spend the same time in both cases (as the backend does), and apply the same rule to password reset ("if the address exists, we sent a link").
- **Configure the cookies.** In production set `SESSION_COOKIE_SECURE = True`, `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"` and a sensible `SESSION_COOKIE_AGE`. Keep `CSRF_COOKIE_SECURE = True` as well.
- **Choose the session store for scale.** The database store is simple but adds a query to every request. A cache-backed store (`cached_db` or a cache with Redis) is faster. Purge expired sessions regularly with `clearsessions`. Signed-cookie sessions cannot be revoked server-side.
- **Offer multi-factor authentication** for staff and sensitive accounts, through a package such as `django-allauth` (MFA support) or an identity provider with OpenID Connect, and never build your own cryptography.
- **Log security events.** Failed and successful logins, password changes and permission changes should go to a log your team reads, with the user id and the IP, and never with the password.
- **Avoid logging in `setUp` shortcuts that hide problems.** In tests, `client.force_login(user)` skips hashing and is fast, while one test should exercise the real login view.

| Symptom | Likely cause | First action |
|---|---|---|
| `ImproperlyConfigured` about `AUTH_USER_MODEL` at start | The model is not in an installed app, or the app is missing from `INSTALLED_APPS` | Fix the dotted path `app_label.ModelName` and the app list |
| Migration errors after changing the user model | Swapped after the first migration | Start from a fresh database in development, plan a careful data migration in production |
| Users are signed out after every deploy | `SECRET_KEY` changed, or sessions are stored in a cache that was flushed | Keep the key stable, store sessions durably |
| Login is slow | The hasher cost is high and it runs on every attempt | Accept it (it protects you), and scale workers instead, or add rate limits |

{{< part "impact" "What you can do now" >}}

- Start projects with a custom user model and explain why it must come first.
- Store, check and upgrade passwords safely, and enforce password rules.
- Explain what `login()`, the session cookie and the session auth hash do, and which settings secure them.
- Write an authentication backend that is safe against user enumeration.

{{< callout type="exercise" title="Exercise: Deactivated users cannot sign in" >}}
Using a project like the one above (you may reuse the same temporary project code), make the backend reject users whose `is_active` is `False`, even with the correct password, and show that `ModelBackend.user_can_authenticate` already provides this. Check three cases with `authenticate`: an active user with the right password returns the user, an inactive user with the right password returns `None`, and an unknown email returns `None`.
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
(project / "people" / "migrations").mkdir(parents=True)
for name in ("people/__init__.py", "people/migrations/__init__.py"):
    (project / name).write_text("")
(project / "settings.py").write_text(textwrap.dedent("""
    SECRET_KEY = "demo"
    INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "people"]
    AUTH_USER_MODEL = "people.Member"
    AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
"""))
(project / "people" / "models.py").write_text(textwrap.dedent("""
    from django.contrib.auth.models import AbstractUser
    from django.db import models

    class Member(AbstractUser):
        pass
"""))
sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.contrib.auth import authenticate, get_user_model
from django.core.management import call_command

call_command("makemigrations", "people", verbosity=0)
call_command("migrate", verbosity=0)
Member = get_user_model()
Member.objects.create_user("active", password="pw-for-active")
Member.objects.create_user("inactive", password="pw-for-inactive", is_active=False)
assert authenticate(username="active", password="pw-for-active").username == "active"
assert authenticate(username="inactive", password="pw-for-inactive") is None
assert authenticate(username="ghost", password="whatever") is None
```

</details>

{{< quiz id="dj31a" q="Why must AUTH_USER_MODEL be chosen before the first migration?" options="Other tables point to the user table, so swapping later requires rewriting migrations and data|Django refuses to start without it|It changes the password hash algorithm" answer="0" explain="Foreign keys, permissions and admin log entries reference the user table. Changing the model afterwards is a manual and risky migration." >}}

{{< quiz id="dj31b" q="What happens to a user's other sessions when their password changes?" options="They stop being valid, because the stored auth hash no longer matches|They stay valid until they expire|They are moved to the new password" answer="0" explain="Sessions store a hash derived from the password. Django compares it on each request and logs out sessions whose hash differs." >}}

**Further reading**

- [Django documentation: Authentication](https://docs.djangoproject.com/en/stable/topics/auth/), [Customizing authentication](https://docs.djangoproject.com/en/stable/topics/auth/customizing/) and [Password management](https://docs.djangoproject.com/en/stable/topics/auth/passwords/)
- [Django documentation: How to use sessions](https://docs.djangoproject.com/en/stable/topics/http/sessions/)
- [OWASP: Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html), [Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) and [Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)
- Andrew Hunt and David Thomas, *The Pragmatic Programmer*, 20th anniversary edition (Addison-Wesley, 2019).
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021), the chapters on the user model and security.
