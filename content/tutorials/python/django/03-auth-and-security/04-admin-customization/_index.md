---
title: "Admin Customization"
linkTitle: "Admin Customization"
description: "Turn the Django admin into a safe internal tool: list and search options, avoiding N+1 queries, bulk actions, per-model permissions, audit trails and risks."
weight: 4
---

{{< part "concept" "The admin is a real application with real risks" >}}

The Django admin generates a full create, read, update and delete interface from your models. Teams use it for years as their internal back office: support staff fix records, editors publish content, and developers inspect data. Because it is generated, it is easy to ship and easy to forget, and a poorly configured admin is both slow and dangerous: it runs queries for every row of a list, it can delete production data in two clicks, and a stolen staff password gives access to everything the permissions allow.

Customization happens in a `ModelAdmin` class registered with `@admin.register(Model)`. The options you will use most:

- **Lists.** `list_display` chooses columns (fields, methods or model properties), `list_filter` adds sidebar filters, `search_fields` powers the search box (prefix with `^` for starts-with and `=` for exact, which can use an index), `date_hierarchy` adds date drill-down, `ordering` and `list_per_page` control the order and size. Columns that are computed with `@admin.display(ordering=...)` can still be sorted.
- **Forms.** `fields` and `fieldsets` organize the form, `readonly_fields` show values users must not edit, `autocomplete_fields` and `raw_id_fields` avoid huge dropdowns, and inlines (`TabularInline`, `StackedInline`) edit related rows on the same page.
- **Behavior.** `actions` run on selected rows (bulk update, export). `save_model()`, `get_queryset()` and the `has_*_permission()` methods let you set fields from the request, scope what each user sees, and disable operations.

Two ideas shape a safe admin. **The admin respects Django permissions**: staff users see and do only what their model permissions allow (`add`, `change`, `delete`, `view`), so give roles through groups and avoid making people superusers. And **everything in the admin is logged** in `LogEntry` (who changed which object, and what), which gives you a basic audit trail for free.

Performance deserves attention, because the admin calls your model code in a loop: any column that touches a relation causes one query per row unless you set `list_select_related` (or annotate in `get_queryset`), and `__str__` methods that read relations make every dropdown slow.

```mermaid
flowchart LR
  M["Model"] --> MA["ModelAdmin: list_display, filters, search, actions"]
  MA --> V["Changelist / change form"]
  U["Staff user + model permissions"] --> V
  V --> L["LogEntry: who changed what"]
```

{{< part "code" "An order back office" >}}

### A project with the admin enabled

The admin needs sessions, authentication, messages and a few template settings. The `shop` app has customers and orders, and its `admin.py` registers an order admin with a custom column that reads the related customer, which will cause N+1 queries first.

```python {output=auto}
import os
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "shop" / "migrations").mkdir(parents=True)
for name in ("shop/__init__.py", "shop/migrations/__init__.py"):
    (project / name).write_text("")

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("settings.py", """
    SECRET_KEY = "demo"
    USE_TZ = True
    ALLOWED_HOSTS = ["testserver"]
    ROOT_URLCONF = "urls"
    STATIC_URL = "/static/"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
                      "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles", "shop"]
    MIDDLEWARE = ["django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.common.CommonMiddleware",
                  "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
                  "django.contrib.messages.middleware.MessageMiddleware"]
    TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True, "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages"]}}]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
""")
write("shop/models.py", """
    from django.conf import settings
    from django.db import models

    class Customer(models.Model):
        name = models.CharField(max_length=60)
        email = models.EmailField()

        def __str__(self):
            return self.name

    class Order(models.Model):
        customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
        total_cents = models.PositiveIntegerField()
        status = models.CharField(max_length=10, default="new", choices=[("new", "New"), ("paid", "Paid")])
        created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
""")
write("shop/admin.py", """
    from django.contrib import admin, messages
    from shop.models import Customer, Order

    @admin.register(Customer)
    class CustomerAdmin(admin.ModelAdmin):
        list_display = ("name", "email")
        search_fields = ("name", "=email")

    @admin.register(Order)
    class OrderAdmin(admin.ModelAdmin):
        list_display = ("id", "status", "customer_email", "total")
        list_filter = ("status",)
        fields = ("customer", "total_cents", "status")
        autocomplete_fields = ("customer",)
        actions = ["mark_paid"]

        @admin.display(description="Customer email", ordering="customer__email")
        def customer_email(self, obj):
            return obj.customer.email              # one query per row, unless the list selects the relation

        @admin.display(description="Total", ordering="total_cents")
        def total(self, obj):
            return f"${obj.total_cents / 100:.2f}"

        @admin.action(description="Mark selected orders as paid", permissions=["change"])
        def mark_paid(self, request, queryset):
            updated = queryset.filter(status="new").update(status="paid")
            self.message_user(request, f"{updated} order(s) marked as paid.", messages.SUCCESS)

        def save_model(self, request, obj, form, change):
            if not change:
                obj.created_by = request.user         # set from the request, never from the form
            super().save_model(request, obj, form, change)
""")
write("urls.py", """
    from django.contrib import admin
    from django.urls import path

    urlpatterns = [path("admin/", admin.site.urls)]
""")

sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.core.management import call_command
call_command("makemigrations", "shop", verbosity=0)
call_command("migrate", verbosity=0)

from django.contrib.auth import get_user_model
from django.test import Client
from shop.models import Customer, Order

User = get_user_model()
boss = User.objects.create_superuser("boss", "boss@example.com", "x")
boss_client = Client()
boss_client.force_login(boss)
ada = Customer.objects.create(name="Ada", email="ada@example.com")
Order.objects.bulk_create([Order(customer=ada, total_cents=1000 * (i + 1)) for i in range(3)])
page = boss_client.get("/admin/shop/order/")
print(page.status_code, "ada@example.com" in page.content.decode(), "$10.00" in page.content.decode())
```

### Count the queries of the changelist

The helper loads the list page for a given number of orders. With a custom column that reads `obj.customer`, the number of queries grows with the rows, and with `list_select_related` it does not.

```python {cont=true}
from django.db import connection
from django.test.utils import CaptureQueriesContext
from shop.admin import OrderAdmin

def list_queries(rows):
    Order.objects.all().delete()
    Order.objects.bulk_create([Order(customer=ada, total_cents=500) for _ in range(rows)])
    with CaptureQueriesContext(connection) as ctx:
        assert boss_client.get("/admin/shop/order/").status_code == 200
    return len(ctx)

few, many = list_queries(3), list_queries(9)
print("without list_select_related:", few, "->", many, "queries for 3 and 9 rows, growth", many - few)

OrderAdmin.list_select_related = ("customer",)          # the fix: join the relation in the list query
few, many = list_queries(3), list_queries(9)
print("with list_select_related:   ", few, "->", many, "queries for 3 and 9 rows, growth", many - few)
```

### A bulk action

Actions are POSTs with the action name and the selected ids. The action is only offered to users who may change orders (`permissions=["change"]`), and it reports the result with the messages framework.

```python {cont=true}
ids = list(Order.objects.values_list("pk", flat=True)[:4])
response = boss_client.post("/admin/shop/order/", {"action": "mark_paid", "_selected_action": ids, "index": "0"}, follow=True)
text = response.content.decode()
print(response.status_code, "4 order(s) marked as paid." in text)
print(Order.objects.filter(status="paid").count(), Order.objects.filter(status="new").count())
```

### Per-model permissions for staff

A staff member with only the `view` permission can open the list and the details, and every attempt to change data is refused with 403. A superuser is not needed for support work.

```python {cont=true}
from django.contrib.auth.models import Permission

support = User.objects.create_user("support", "support@example.com", "x", is_staff=True)
support.user_permissions.add(*Permission.objects.filter(codename__in=["view_order", "view_customer"]))
support = User.objects.get(pk=support.pk)
agent = Client()
agent.force_login(support)
order = Order.objects.first()
print("list:", agent.get("/admin/shop/order/").status_code, "| detail:", agent.get(f"/admin/shop/order/{order.pk}/change/").status_code)
print("change:", agent.post(f"/admin/shop/order/{order.pk}/change/", {"customer": ada.pk, "total_cents": 1, "status": "paid"}).status_code)
print("add:", agent.get("/admin/shop/order/add/").status_code, "| delete:", agent.post(f"/admin/shop/order/{order.pk}/delete/", {"post": "yes"}).status_code)
action = agent.post("/admin/shop/order/", {"action": "mark_paid", "_selected_action": [order.pk], "index": "0"}, follow=True)
print("action as viewer:", "marked as paid" in action.content.decode())
```

### Audit trail: save_model and LogEntry

Creating an order through the admin runs `save_model`, which fills `created_by` from the request, and Django records a `LogEntry` for each change.

```python {cont=true}
from django.contrib.admin.models import LogEntry

created = boss_client.post("/admin/shop/order/add/", {"customer": ada.pk, "total_cents": 4200, "status": "new", "created_by": "999"})
new_order = Order.objects.latest("pk")
print(created.status_code, new_order.total_cents, new_order.created_by.username)
boss_client.post(f"/admin/shop/order/{new_order.pk}/change/", {"customer": ada.pk, "total_cents": 4300, "status": "paid"})
for entry in LogEntry.objects.order_by("pk"):
    print(entry.get_action_flag_display() if hasattr(entry, "get_action_flag_display") else entry.action_flag, entry.user.username, entry.object_repr[:12], entry.get_change_message())
```

```text {filename="Output"}
200 True True
without list_select_related: 8 -> 14 queries for 3 and 9 rows, growth 6
with list_select_related:    5 -> 5 queries for 3 and 9 rows, growth 0
200 True
4 5
list: 200 | detail: 200
change: 403
add: 403 | delete: 403
action as viewer: False
302 4200 boss
Addition boss Order object Added.
Change boss Order object Changed Total cents and Status.
```

### Read the results

- The changelist rendered the custom columns, including the formatted total and the related email.
- Without `list_select_related` the query count grew by one per extra row (6 more for 6 extra rows). With it the count stayed the same, so the fix was one line.
- The action marked four of the orders as paid and showed the message in the page after the redirect.
- The viewer could list and read orders, but changing, adding and deleting returned 403, and the action did nothing.
- The order created through the admin got `created_by` from the logged-in user, ignoring the value `999` in the posted form, and the log shows who added and who changed the order.

{{< part "ops" "Running the admin safely" >}}

- **Treat the admin as a privileged application.** Put it behind SSO or a VPN where possible, require MFA for staff (an identity provider, or packages such as `django-allauth` or `django-otp` for the admin login), change the default `/admin/` path only as a small extra, and rate limit the login.
- **Give the least permissions.** Create groups such as "support" and "editor" with only the model permissions they need, review them on a schedule, and keep the number of superusers small. Override `has_delete_permission` to `False` for models where deleting is never right, and prefer a soft-delete or status field.
- **Avoid N+1 in the list.** Use `list_select_related`, annotate in `get_queryset`, and keep `__str__` free of relation lookups. Use `autocomplete_fields` or `raw_id_fields` instead of a dropdown with 100,000 rows.
- **Search with indexes.** `search_fields` with a plain name runs `ICONTAINS` and scans the table. Use `^field` or `=field` on indexed columns, or a search backend, for large tables. Limit `list_per_page` and `list_max_show_all`.
- **Be careful with actions.** Actions that change many rows should be reversible or confirm first, run in a transaction, and log what they did. Move heavy work to a background task and show a message that it was queued.
- **Do not show secrets.** Hide tokens, password hashes and personal data with `exclude` or `readonly_fields`, and mask sensitive values in list columns.
- **Make the admin tell staff where they are.** Set `admin.site.site_header` and show the environment (a red banner in production), to avoid editing the wrong database.
- **Keep the audit log.** `LogEntry` covers changes made through the admin only. Writes from code, shells and migrations are not recorded, so add your own audit table or a database-level audit extension for compliance needs, and send admin events to your log pipeline.
- **Do not build your product on it.** The admin is for staff. If customers need a polished interface, build it, and keep the admin for operations.

| Symptom | Likely cause | First action |
|---|---|---|
| Admin list takes seconds | Per-row queries from callables or `__str__` | `list_select_related`, annotations, check with `CaptureQueriesContext` |
| Staff see "403" on a page they used before | Permission removed, or model permissions missing for a related model | Check the group, remember that inlines need their own permissions |
| Search is slow on a big table | `icontains` over an unindexed column | Use `^` or `=` lookups, or a search engine |
| Someone changed data and nobody knows who | Changes made outside the admin | Add application-level audit logging |

{{< part "impact" "What you can do now" >}}

- Build a `ModelAdmin` with filters, search, computed columns, inlines and actions.
- Find and fix N+1 queries in the admin, and avoid slow searches and dropdowns.
- Give staff limited per-model permissions, and use `save_model` and `LogEntry` for traceability.
- List the security measures that an admin needs before it faces production.

{{< callout type="exercise" title="Exercise: A read-only auditor view" >}}
Using a project like the one above (one app, a model `Invoice(number, amount_cents, paid)`), register an `InvoiceAdmin` where the whole admin is read-only: `has_add_permission`, `has_change_permission` and `has_delete_permission` return `False` for everybody, including superusers, while viewing stays allowed (`has_view_permission` is left unchanged). Check with a superuser client: the list page returns 200, the add page returns 403, the change page of an existing invoice returns 200 but a POST to it returns 403, and a delete POST returns 403.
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
(project / "billing" / "migrations").mkdir(parents=True)
for name in ("billing/__init__.py", "billing/migrations/__init__.py"):
    (project / name).write_text("")
(project / "settings.py").write_text(textwrap.dedent("""
    SECRET_KEY = "demo"
    ALLOWED_HOSTS = ["testserver"]
    ROOT_URLCONF = "urls"
    STATIC_URL = "/static/"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
                      "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles", "billing"]
    MIDDLEWARE = ["django.contrib.sessions.middleware.SessionMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
                  "django.contrib.messages.middleware.MessageMiddleware"]
    TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True, "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages"]}}]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
"""))
(project / "billing" / "models.py").write_text(textwrap.dedent("""
    from django.db import models

    class Invoice(models.Model):
        number = models.CharField(max_length=20)
        amount_cents = models.PositiveIntegerField()
        paid = models.BooleanField(default=False)
"""))
(project / "billing" / "admin.py").write_text(textwrap.dedent("""
    from django.contrib import admin
    from billing.models import Invoice

    @admin.register(Invoice)
    class InvoiceAdmin(admin.ModelAdmin):
        list_display = ("number", "amount_cents", "paid")

        def has_add_permission(self, request):
            return False

        def has_change_permission(self, request, obj=None):
            return False

        def has_delete_permission(self, request, obj=None):
            return False
"""))
(project / "urls.py").write_text("from django.contrib import admin\nfrom django.urls import path\nurlpatterns = [path('admin/', admin.site.urls)]\n")
sys.path.insert(0, str(project))
os.environ["DJANGO_SETTINGS_MODULE"] = "settings"
import django
django.setup()
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

call_command("makemigrations", "billing", verbosity=0)
call_command("migrate", verbosity=0)
from billing.models import Invoice

root = get_user_model().objects.create_superuser("root", "r@example.com", "x")
invoice = Invoice.objects.create(number="INV-1", amount_cents=500)
client = Client()
client.force_login(root)
assert client.get("/admin/billing/invoice/").status_code == 200
assert client.get("/admin/billing/invoice/add/").status_code == 403
assert client.get(f"/admin/billing/invoice/{invoice.pk}/change/").status_code == 200
assert client.post(f"/admin/billing/invoice/{invoice.pk}/change/", {"number": "X", "amount_cents": 1}).status_code == 403
assert client.post(f"/admin/billing/invoice/{invoice.pk}/delete/", {"post": "yes"}).status_code == 403
assert Invoice.objects.get(pk=invoice.pk).number == "INV-1"
```

</details>

{{< quiz id="dj34a" q="How do you stop an admin list from running one query per row for a column that reads obj.customer?" options="Set list_select_related to include the relation|Increase list_per_page|Use search_fields" answer="0" explain="list_select_related makes the list query join the relation, so reading obj.customer uses the loaded object instead of a new query." >}}

{{< quiz id="dj34b" q="Which statement about the admin LogEntry is correct?" options="It records changes made through the admin only|It records every database write|It records only deletions" answer="0" explain="LogEntry is written by the admin views. Changes made by your code, shells or migrations do not appear, so add your own audit logging if you need it." >}}

**Further reading**

- [Django documentation: The Django admin site](https://docs.djangoproject.com/en/stable/ref/contrib/admin/) and [Admin actions](https://docs.djangoproject.com/en/stable/ref/contrib/admin/actions/)
- [django-otp](https://django-otp-official.readthedocs.io/) and [django-allauth](https://docs.allauth.org/) for multi-factor sign-in.
- [OWASP: Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- Antonio Melé, *Django 5 By Example* (Packt, 2024).
- William S. Vincent, *Django for Professionals* (Still Learning, 2022 and later editions).
