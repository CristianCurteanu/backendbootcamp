---
title: "Forms and Validation"
linkTitle: "Forms and Validation"
description: "Validate untrusted input with forms and ModelForms, write field and cross-field rules, handle constraint races, apply CSRF protection and reuse forms."
weight: 4
---

{{< part "concept" "Every input is untrusted until a form says otherwise" >}}

A Django **form** is a class that declares fields, validates raw strings into Python values, and reports errors that can be shown to a person or returned from an API. It is one of the most important safety tools in the framework, because it is the single place where untrusted data (a POST body, a query string, an uploaded file) becomes trusted data. Code should read `form.cleaned_data`, never `request.POST` directly.

A form has two states. An **unbound** form has no data and renders empty fields. A **bound** form was built with data, and `is_valid()` runs the validation pipeline, which fills either `cleaned_data` or `errors`. The pipeline runs in a fixed order for each field: the field's own `clean()` (type conversion and built-in validators), then `clean_<fieldname>()`, and after all fields the form-level `clean()` for rules that involve several fields.

A **ModelForm** builds fields from a model and adds model validation: `full_clean()` calls `clean_fields()`, `clean()`, `validate_unique()` and `validate_constraints()`, so a duplicate value or a violated `CheckConstraint` becomes a normal form error, not a database exception. That check is a friendly message, not a guarantee. Two concurrent requests can both pass validation and then one fails at the database, so the **database constraint stays the final authority** and code handles `IntegrityError`.

Forms protect against more than bad data:

- **CSRF** (cross-site request forgery): a malicious site makes a logged-in user's browser send a state-changing request. `CsrfViewMiddleware` rejects `POST`, `PUT`, `PATCH` and `DELETE` requests that lack a token matching the one stored in a cookie. The `{% csrf_token %}` tag puts the token in the form.
- **Mass assignment**: a `ModelForm` only saves the fields listed in `Meta.fields`. Always list fields explicitly. Never use `fields = "__all__"` for forms that face users, because a later new model field (`is_staff`, `owner`) becomes writable by anyone.

```mermaid
flowchart LR
  D["Raw data (strings)"] --> F["Field.clean: convert + validators"] --> C["clean_field()"] --> X["form.clean(): cross-field"]
  X -->|"valid"| OK["cleaned_data"]
  X -->|"invalid"| E["errors (with codes)"]
  OK --> M["ModelForm: validate_unique + constraints, then save"]
```

{{< part "code" "Validation from fields to constraints" >}}

### A model and a plain form

The form validates a registration for an event. A field rule checks one value (`clean_name`), and `clean()` checks a rule across two fields. Errors carry a `code`, which tests and API clients can rely on instead of the message text.

```python {output=auto}
import django
from django.conf import settings

settings.configure(
    SECRET_KEY="demo", ALLOWED_HOSTS=["testserver"], ROOT_URLCONF=__name__, USE_TZ=True,
    INSTALLED_APPS=["django.contrib.contenttypes"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    MIDDLEWARE=["django.middleware.csrf.CsrfViewMiddleware"],
    TEMPLATES=[{"BACKEND": "django.template.backends.django.DjangoTemplates", "OPTIONS": {"loaders": [(
        "django.template.loaders.locmem.Loader", {
            "event_form.html": '<form method="post">{% csrf_token %}{{ form.as_p }}<button>Save</button></form>'})]}}],
)
django.setup()

from django import forms
from django.core.exceptions import ValidationError

class RegistrationForm(forms.Form):
    name = forms.CharField(max_length=40, strip=True)
    email = forms.EmailField()
    seats = forms.IntegerField(min_value=1, max_value=10)
    vip = forms.BooleanField(required=False)

    def clean_name(self):
        name = self.cleaned_data["name"]
        if name.lower() in {"admin", "root"}:
            raise ValidationError("%(value)s is reserved.", code="reserved", params={"value": name})
        return name.title()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("vip") and cleaned.get("seats", 0) > 2:
            self.add_error("seats", ValidationError("VIP bookings are limited to 2 seats.", code="vip_limit"))
        return cleaned

good = RegistrationForm({"name": "  ada lovelace ", "email": "ada@example.com", "seats": "2", "vip": "on"})
print(good.is_valid(), good.cleaned_data)
bad = RegistrationForm({"name": "Admin", "email": "not-an-email", "seats": "99", "vip": "on"})
print(bad.is_valid())
print({field: [(e.code) for e in errors] for field, errors in bad.errors.as_data().items()})
print(bad.errors.get_json_data()["name"][0]["message"])
print(RegistrationForm({"name": "Bo", "email": "b@example.com", "seats": "5", "vip": "on"}).errors.as_data()["seats"][0].code)
```

### A ModelForm and the constraints behind it

The form saves only the listed fields. Both the unique constraint and the check constraint become form errors before any SQL write is attempted.

```python {cont=true}
from django.db import IntegrityError, connection, models

class Event(models.Model):
    name = models.CharField(max_length=60)
    capacity = models.PositiveIntegerField()
    owner = models.CharField(max_length=30, default="system")     # set by the server, not by the user

    class Meta:
        app_label = "events"
        constraints = [
            models.UniqueConstraint(fields=["name"], name="uniq_event_name"),
            models.CheckConstraint(condition=models.Q(capacity__gt=0), name="capacity_positive"),
        ]

with connection.schema_editor() as editor:
    editor.create_model(Event)

class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ["name", "capacity"]          # explicit: owner cannot be set from the request

Event.objects.create(name="PyCon", capacity=100)
for data in ({"name": "PyCon", "capacity": "10"}, {"name": "DjangoCon", "capacity": "0"}, {"name": "EuroPython", "capacity": "50"}):
    form = EventForm(data)
    print(data["name"], form.is_valid(), dict(form.errors))
```

### The race the form cannot see

Validation passes, then another request inserts the same name before `save()`. The database constraint catches it. The view turns the exception into a form error instead of a 500.

```python {cont=true}
def create_event(data):
    form = EventForm(data)
    if not form.is_valid():
        return form
    Event.objects.create(name=data["name"], capacity=1)       # another request wins the race, after validation
    try:
        form.save()
    except IntegrityError:
        form.add_error("name", "This name was just taken. Please choose another.")
    return form

result = create_event({"name": "Raced", "capacity": "5"})
print(dict(result.errors), Event.objects.filter(name="Raced").count())
print(Event.objects.get(name="EuroPython") if Event.objects.filter(name="EuroPython").exists() else "EuroPython not saved")
```

### A form view with CSRF and Post/Redirect/Get

The view shows the form on `GET`, validates on `POST`, saves and redirects. The test client can enforce CSRF checks like a browser, so a `POST` without the token is refused.

```python {cont=true}
import re
from django.shortcuts import redirect, render
from django.test import Client
from django.urls import path
from django.http import HttpResponse

def new_event(request):
    form = EventForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        event = form.save(commit=False)
        event.owner = "web"                    # server-controlled fields are set here
        event.save()
        return redirect("done", pk=event.pk)
    return render(request, "event_form.html", {"form": form})

def done(request, pk):
    return HttpResponse(f"saved {Event.objects.get(pk=pk).name}")

urlpatterns = [path("events/new/", new_event, name="new"), path("events/<int:pk>/done/", done, name="done")]

browser = Client(enforce_csrf_checks=True)
page = browser.get("/events/new/")
token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode()).group(1)
print(page.status_code, len(token) > 20)
print(browser.post("/events/new/", {"name": "Talk", "capacity": "5"}).status_code)               # no token
ok = browser.post("/events/new/", {"name": "Talk", "capacity": "5", "csrfmiddlewaretoken": token}, follow=True)
print(ok.redirect_chain[0][1], ok.content.decode(), Event.objects.get(name="Talk").owner)
invalid = browser.post("/events/new/", {"name": "", "capacity": "5", "csrfmiddlewaretoken": token})
print(invalid.status_code, "This field is required" in invalid.content.decode())
```

### Forms for query parameters

Filters and search boxes are input too. A form with `required=False` fields validates the query string, gives defaults and rejects garbage with one rule set, instead of scattered `int(request.GET[...])` calls.

```python {cont=true}
class EventFilter(forms.Form):
    q = forms.CharField(required=False, max_length=50)
    min_capacity = forms.IntegerField(required=False, min_value=0)
    order = forms.ChoiceField(required=False, choices=[("name", "Name"), ("-capacity", "Capacity")])

def filtered(params):
    form = EventFilter(params)
    if not form.is_valid():
        return None, dict(form.errors)
    data = form.cleaned_data
    events = Event.objects.filter(name__icontains=data["q"] or "", capacity__gte=data["min_capacity"] or 0)
    return list(events.order_by(data["order"] or "name").values_list("name", flat=True)), {}

print(filtered({"q": "con", "order": "-capacity"}))
print(filtered({"min_capacity": "abc", "order": "drop table"}))
```

```text {filename="Output"}
True {'name': 'Ada Lovelace', 'email': 'ada@example.com', 'seats': 2, 'vip': True}
False
{'name': ['reserved'], 'email': ['invalid'], 'seats': ['max_value']}
Admin is reserved.
vip_limit
PyCon False {'name': ['Event with this Name already exists.']}
DjangoCon False {'__all__': ['Constraint “capacity_positive” is violated.']}
EuroPython True {}
{'name': ['This name was just taken. Please choose another.']} 1
EuroPython not saved
200 True
403
302 saved Talk web
200 True
(['PyCon'], {})
(None, {'min_capacity': ['Enter a whole number.'], 'order': ['Select a valid choice. drop table is not one of the available choices.']})
```

### Read the results

- The valid registration was cleaned (`Ada Lovelace`, `seats` as an integer, `vip` as `True`). The invalid one reported the codes `reserved`, `invalid` and `max_value`. The cross-field `vip_limit` rule did not fire there, because `seats` had already failed its own validation and `clean()` skips rules for missing values. The last line shows it firing for a valid seat count. Errors keep a machine-readable code.
- The duplicate name and the zero capacity were reported as form errors, and the valid event was accepted, without any SQL error.
- When another request won the race, `form.save()` raised `IntegrityError`, and the view reported a normal field error. Only the earlier row exists.
- A `POST` without the CSRF token was refused with 403. With the token the event was saved, `owner` was set by the server (`web`) and the browser was redirected. An invalid form showed the field error with status 200.
- The filter form accepted valid parameters and returned the errors for the invalid ones, so the query never ran with bad values.

{{< part "ops" "Forms in production" >}}

- **Validate on the server, always.** Browser attributes such as `required` and `max` are a convenience. Anyone can send a request that skips them.
- **List `fields` explicitly.** Avoid `"__all__"` and `exclude` on forms that users submit. Review `Meta.fields` whenever a model gains a field, to avoid exposing privileged ones.
- **Keep the database as the last line.** Pair every form rule that matters with a constraint, and catch `IntegrityError` where a race is possible. Use `transaction.atomic()` around the save when other writes must go with it.
- **Do not turn off CSRF to fix a 403.** A 403 with "CSRF verification failed" has a cause: a missing `{% csrf_token %}`, a cookie that the browser did not send (check `CSRF_COOKIE_SECURE`, `SameSite`, the domain), or a missing `CSRF_TRUSTED_ORIGINS` entry for a request from another origin or behind a TLS-terminating proxy. API clients that use tokens are authenticated differently, as the REST module shows.
- **Limit uploads.** Set `DATA_UPLOAD_MAX_MEMORY_SIZE` and `FILE_UPLOAD_MAX_MEMORY_SIZE`, validate file type by content and not only by extension, store uploads outside the code and static directories, and serve them with correct headers.
- **Return useful errors without leaking.** Field errors help users. Do not echo internal exceptions, and do not reveal whether an email exists in sign-in and password-reset forms.
- **Keep messages translatable.** Use `gettext_lazy` for error messages and keep `code` stable for tests and clients.
- **Test the form on its own.** A form is a plain class, and a table of inputs and expected error codes is a fast and strong test.

| Symptom | Likely cause | First action |
|---|---|---|
| 403 "CSRF verification failed" | Missing token, cookie blocked, or origin not trusted | Check `{% csrf_token %}`, cookie settings and `CSRF_TRUSTED_ORIGINS` |
| `IntegrityError` shown as a 500 | Race between validation and save | Catch it and add a form error |
| A user changed a field they should not | `fields = "__all__"` or `exclude` | List allowed fields explicitly and set server fields in the view |
| Form is valid in tests but fails in browsers | Different encodings, whitespace or boolean handling | Test with real posted data, check `strip` and `required=False` for checkboxes |

{{< part "impact" "What you can do now" >}}

- Validate untrusted input with fields, `clean_<field>()` and `clean()`, with stable error codes.
- Use ModelForms with explicit fields, and explain how model validation, constraints and races fit together.
- Build form views with CSRF protection and Post/Redirect/Get.
- Validate query parameters with forms, not ad hoc parsing.

{{< callout type="exercise" title="Exercise: A form with a cross-field rule" >}}
Write a form `BookingForm` with `check_in` and `check_out` as `DateField`s and `guests` as an `IntegerField` between 1 and 6. In `clean()`, add an error to `check_out` with the code `order` when it is not after `check_in`, and an error on `guests` with the code `too_long` when the stay is longer than 14 nights and there are more than 4 guests. Check three cases: a valid booking, a reversed date range (code `order`), and a 15-night stay with 5 guests (code `too_long`).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import django
from django.conf import settings

settings.configure(SECRET_KEY="demo")
django.setup()

from datetime import date
from django import forms
from django.core.exceptions import ValidationError

class BookingForm(forms.Form):
    check_in = forms.DateField()
    check_out = forms.DateField()
    guests = forms.IntegerField(min_value=1, max_value=6)

    def clean(self):
        cleaned = super().clean()
        start, end, guests = cleaned.get("check_in"), cleaned.get("check_out"), cleaned.get("guests")
        if start and end:
            if end <= start:
                self.add_error("check_out", ValidationError("Check-out must be after check-in.", code="order"))
            elif (end - start).days > 14 and guests and guests > 4:
                self.add_error("guests", ValidationError("Long stays are limited to 4 guests.", code="too_long"))
        return cleaned

def codes(data):
    form = BookingForm(data)
    return form.is_valid(), {f: [e.code for e in errs] for f, errs in form.errors.as_data().items()}

assert codes({"check_in": "2026-01-01", "check_out": "2026-01-05", "guests": "2"}) == (True, {})
assert codes({"check_in": "2026-01-05", "check_out": "2026-01-01", "guests": "2"})[1] == {"check_out": ["order"]}
assert codes({"check_in": "2026-01-01", "check_out": "2026-01-16", "guests": "5"})[1] == {"guests": ["too_long"]}
```

</details>

{{< quiz id="dj14a" q="Why keep a database constraint when the ModelForm already validates uniqueness?" options="Two requests can pass validation at the same time, and only the database can stop both writes|Forms cannot validate uniqueness|Constraints make forms faster" answer="0" explain="Validation and save are separate steps. A concurrent request can insert the same value in between, so the database constraint is the final authority." >}}

{{< quiz id="dj14b" q="Why should a ModelForm list fields explicitly?" options="Fields not listed cannot be set from user input|It makes the form render faster|It is required by the ORM" answer="0" explain="An explicit list prevents mass assignment: a new privileged model field is not exposed to users by accident." >}}

**Further reading**

- [Django documentation: Working with forms](https://docs.djangoproject.com/en/stable/topics/forms/), [Form and field validation](https://docs.djangoproject.com/en/stable/ref/forms/validation/) and [Cross Site Request Forgery protection](https://docs.djangoproject.com/en/stable/howto/csrf/)
- [OWASP: Cross-Site Request Forgery Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021), the chapters on forms.
- Andrew Hunt and David Thomas, *The Pragmatic Programmer*, 20th anniversary edition (Addison-Wesley, 2019), the topic on defensive programming and design by contract.
