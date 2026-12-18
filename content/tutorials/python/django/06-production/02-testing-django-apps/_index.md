---
title: "Testing Django Apps"
linkTitle: "Testing Django Apps"
description: "Build a trustworthy Django test suite: TestCase and rollback, factories, mocking the network and clock, mail and commit hooks, query counts and pytest-django."
weight: 2
---

{{< part "concept" "Fast, isolated tests are a design constraint" >}}

A test suite earns its place when you can change the code and know within a minute whether you broke something. That needs tests that are **fast** (so people run them), **isolated** (so order and parallelism do not matter) and **deterministic** (so a failure means a bug, not bad luck). Django's test tools are built for exactly this, and most of the craft is using them in the right way.

The base classes, from lightest to heaviest:

- **`SimpleTestCase`** forbids database access. Use it for pure logic, forms without models and template rendering. It is the fastest.
- **`TestCase`** wraps each test in a transaction that is rolled back at the end, so the database is clean for the next test without recreating it. This is the default for anything that touches the ORM. Use `setUpTestData` to create shared fixtures once per class (Django copies them per test), and `captureOnCommitCallbacks` to run `on_commit` hooks, which a rolled-back transaction never fires.
- **`TransactionTestCase`** really commits and truncates tables afterwards. It is slower, and it is needed when the behavior under test depends on a real commit, such as `on_commit` side effects, `select_for_update` across connections, or database constraints that are checked at commit time.
- **`LiveServerTestCase`** starts a real server for browser tests. Keep these few.

Four habits matter more than the class you choose:

1. **Build data with factories, not big fixtures.** A small function `make_invoice(**overrides)` creates one valid object with defaults. A test states only the fields it cares about, so it reads as a specification and survives schema changes. (`factory_boy` formalizes this.) JSON fixtures drift and hide intent.
2. **Cut every outside dependency.** The network, the clock, randomness, email and file storage must not be real. Patch the gateway function with `unittest.mock`, inject the current time as a parameter (or patch `timezone.now`), read `mail.outbox` (Django swaps the email backend in tests), and use `override_settings` for configuration. A test that can call the real network is a bug waiting to hit production.
3. **Test behavior at the right level.** Services and model methods get fast unit tests with `TestCase`, views get a few `Client` tests that check status codes, redirects and permissions, and one or two end-to-end checks cover the wiring. Assert **outcomes** (state in the database, responses, messages sent) and not internal calls, except where the call itself is the contract, such as "the gateway is charged exactly once".
4. **Make failures informative and costs visible.** `assertNumQueries` pins query counts, `assertRaisesMessage` pins error text, and the test names describe the rule they protect.

You can run the same tests with Django's runner (`manage.py test`) or with **pytest** and the `pytest-django` plugin, which adds fixtures (`db`, `client`, `settings`), parametrization and better output. Both use the same test database machinery.

```mermaid
flowchart TD
  U["Many fast unit tests: services, models, forms (SimpleTestCase / TestCase)"] --> V["Some request tests: Client, permissions, queries"] --> E["Few end-to-end tests: real commit, browser"]
```

{{< part "code" "A billing app and its test suite" >}}

### The code under test

The app has an invoice model, a service that charges through a gateway and sends a receipt after the commit, a view, and a management command. The gateway refuses to run, as it would call a real payment network, so any test that forgets to patch it fails loudly.

```python {output=auto}
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "billing" / "migrations").mkdir(parents=True)
(project / "billing" / "management" / "commands").mkdir(parents=True)
for name in ("billing/__init__.py", "billing/migrations/__init__.py", "billing/management/__init__.py", "billing/management/commands/__init__.py"):
    (project / name).write_text("")

def write(name, source):
    (project / name).write_text(textwrap.dedent(source))

write("settings.py", """
    SECRET_KEY = "demo"
    USE_TZ = True
    ALLOWED_HOSTS = ["testserver"]
    ROOT_URLCONF = "urls"
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
    INSTALLED_APPS = ["billing"]
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": "db.sqlite3"}}
""")
write("pytest.ini", """
    [pytest]
    DJANGO_SETTINGS_MODULE = settings
    pythonpath = .
    python_files = tests.py
""")
write("billing/models.py", """
    from django.db import models

    class Invoice(models.Model):
        number = models.CharField(max_length=20, unique=True)
        customer_email = models.EmailField()
        amount_cents = models.PositiveIntegerField()
        status = models.CharField(max_length=10, default="open")
        due_at = models.DateTimeField()
        paid_at = models.DateTimeField(null=True, blank=True)
""")
write("billing/gateway.py", """
    def charge(number, amount_cents):
        raise RuntimeError("the real payment network must not be called from tests")
""")
write("billing/services.py", """
    from django.core.mail import send_mail
    from django.db import transaction
    from django.utils import timezone
    from billing import gateway
    from billing.models import Invoice

    def mark_paid(invoice):
        with transaction.atomic():
            invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
            if invoice.status == "paid":
                return False                                    # idempotent: never charge twice
            gateway.charge(invoice.number, invoice.amount_cents)
            invoice.status, invoice.paid_at = "paid", timezone.now()
            invoice.save(update_fields=["status", "paid_at"])
            transaction.on_commit(lambda: send_mail(f"Receipt {invoice.number}", "Thank you.", "billing@example.com", [invoice.customer_email]))
        return True

    def overdue(now):
        return Invoice.objects.filter(status="open", due_at__lt=now)
""")
write("billing/views.py", """
    from django.http import JsonResponse
    from django.shortcuts import get_object_or_404
    from django.views.decorators.http import require_POST
    from billing import services
    from billing.models import Invoice

    def invoice_list(request):
        return JsonResponse({"invoices": list(Invoice.objects.order_by("pk").values("number", "status"))})

    @require_POST
    def pay(request, pk):
        invoice = get_object_or_404(Invoice, pk=pk)
        return JsonResponse({"paid_now": services.mark_paid(invoice)})
""")
write("billing/management/commands/close_overdue.py", """
    from django.core.management.base import BaseCommand
    from django.utils import timezone
    from billing.services import overdue

    class Command(BaseCommand):
        help = "Mark open invoices past their due date as overdue."

        def handle(self, *args, **options):
            count = overdue(timezone.now()).update(status="overdue")
            self.stdout.write(f"closed {count} overdue invoice(s)")
""")
write("urls.py", """
    from django.urls import path
    from billing import views

    urlpatterns = [path("invoices/", views.invoice_list), path("invoices/<int:pk>/pay/", views.pay)]
""")
print(sorted(path.name for path in (project / "billing").iterdir() if path.suffix == ".py"))
```

### The test suite

The tests use a factory, patch the gateway and the clock, check the mail outbox, and run the commit hook on purpose. A `TransactionTestCase` checks a real commit.

```python {cont=true}
write("billing/tests.py", """
    from datetime import datetime, timedelta, timezone as tz
    from io import StringIO
    from unittest import mock

    from django.core import mail
    from django.core.management import call_command
    from django.test import TestCase, TransactionTestCase

    from billing import services
    from billing.models import Invoice

    NOW = datetime(2026, 3, 1, 12, 0, tzinfo=tz.utc)

    def make_invoice(**overrides):
        defaults = dict(number="INV-1", customer_email="ada@example.com", amount_cents=1000, status="open", due_at=NOW + timedelta(days=7))
        return Invoice.objects.create(**{**defaults, **overrides})

    class MarkPaidTests(TestCase):
        @classmethod
        def setUpTestData(cls):
            cls.invoice = make_invoice()

        def test_charges_once_and_sends_one_receipt(self):
            with mock.patch("billing.services.gateway.charge") as charge, self.captureOnCommitCallbacks(execute=True):
                first, second = services.mark_paid(self.invoice), services.mark_paid(self.invoice)
            self.assertEqual((first, second), (True, False))
            charge.assert_called_once_with("INV-1", 1000)
            self.assertEqual([m.to for m in mail.outbox], [["ada@example.com"]])
            self.assertEqual(Invoice.objects.get(pk=self.invoice.pk).status, "paid")

        def test_gateway_failure_leaves_the_invoice_open(self):
            with mock.patch("billing.services.gateway.charge", side_effect=TimeoutError), self.captureOnCommitCallbacks(execute=True):
                with self.assertRaises(TimeoutError):
                    services.mark_paid(self.invoice)
            self.assertEqual(Invoice.objects.get(pk=self.invoice.pk).status, "open")
            self.assertEqual(mail.outbox, [])

        def test_unpatched_gateway_is_blocked(self):
            with self.assertRaisesMessage(RuntimeError, "must not be called from tests"):
                services.mark_paid(self.invoice)

        def test_overdue_uses_the_clock_it_is_given(self):
            late = make_invoice(number="INV-2", due_at=NOW - timedelta(days=1))
            self.assertEqual(list(services.overdue(NOW)), [late])
            self.assertEqual(list(services.overdue(NOW - timedelta(days=2))), [])

    class ViewTests(TestCase):
        def test_list_runs_one_query_for_any_number_of_invoices(self):
            for number in range(5):
                make_invoice(number=f"N-{number}")
            with self.assertNumQueries(1):
                response = self.client.get("/invoices/")
            self.assertEqual(len(response.json()["invoices"]), 5)

        def test_pay_requires_post_and_a_real_invoice(self):
            self.assertEqual(self.client.get("/invoices/1/pay/").status_code, 405)
            self.assertEqual(self.client.post("/invoices/999/pay/").status_code, 404)

        def test_pay_reports_whether_it_charged(self):
            invoice = make_invoice()
            with mock.patch("billing.services.gateway.charge"):
                self.assertEqual(self.client.post(f"/invoices/{invoice.pk}/pay/").json(), {"paid_now": True})
                self.assertEqual(self.client.post(f"/invoices/{invoice.pk}/pay/").json(), {"paid_now": False})

    class CommandTests(TestCase):
        def test_close_overdue_reports_the_count(self):
            make_invoice(number="OLD", due_at=NOW - timedelta(days=3))
            make_invoice(number="NEW", due_at=NOW + timedelta(days=3))
            out = StringIO()
            with mock.patch("django.utils.timezone.now", return_value=NOW):
                call_command("close_overdue", stdout=out)
            self.assertEqual(out.getvalue().strip(), "closed 1 overdue invoice(s)")
            self.assertEqual(Invoice.objects.get(number="NEW").status, "open")

    class RealCommitTests(TransactionTestCase):
        def test_receipt_is_sent_by_a_real_commit(self):
            invoice = make_invoice()
            with mock.patch("billing.services.gateway.charge"):
                services.mark_paid(invoice)
            self.assertEqual(len(mail.outbox), 1)
""")
print("tests.py written:", (project / "billing" / "tests.py").read_text().count("def test_"), "tests")
```

### Run with Django's test runner

Verbosity 2 lists every test with its result. The runner creates a test database, runs each `TestCase` in a rolled-back transaction, and drops the database at the end.

```python {cont=true}
import re

def manage(*args):
    env = {**os.environ, "PYTHONPATH": str(project), "DJANGO_SETTINGS_MODULE": "settings"}
    result = subprocess.run([sys.executable, "-m", "django", *args], cwd=project, env=env, capture_output=True, text=True)
    return result.stdout + result.stderr

call_command_output = manage("makemigrations", "billing")
output = manage("test", "billing", "-v", "2")
for line in output.splitlines():
    if re.search(r"\.\.\. (ok|FAIL|ERROR)$", line):
        print(re.sub(r"\(billing\.tests\.", "(", line))
print(re.sub(r" in [\d.]+s", "", [l for l in output.splitlines() if l.startswith("Ran ")][0]), "| OK" if "\nOK" in output else "| FAILED")
```

### Run the same tests with pytest-django

The plugin finds the settings from `pytest.ini` and runs the same classes. Its output is shorter, and you can select tests with `-k`.

```python {cont=true}
def pytest(*args):
    env = {**os.environ, "PYTHONPATH": str(project)}
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", *args], cwd=project, env=env, capture_output=True, text=True)
    return result.stdout

summary = pytest()
print(re.sub(r" in [\d.]+s", "", summary.strip().splitlines()[-1]))
print(re.sub(r" in [\d.]+s", "", pytest("-k", "gateway").strip().splitlines()[-1]))
```

### A failing test explains itself

When a rule changes, the failing test says which rule and what was expected. This sabotaged copy makes `mark_paid` charge twice, so the idempotency test fails with a clear message.

```python {cont=true}
services_path = project / "billing" / "services.py"
original = services_path.read_text()
services_path.write_text(original.replace('if invoice.status == "paid":\n            return False', 'if False:\n            return False'))
broken = pytest("-k", "charges_once")
services_path.write_text(original)
print([line.strip() for line in broken.splitlines() if line.startswith("E ")][:2])
print(re.sub(r" in [\d.]+s", "", broken.strip().splitlines()[-1]))
```

```text {filename="Output"}
['__init__.py', 'gateway.py', 'models.py', 'services.py', 'views.py']
tests.py written: 9 tests
test_close_overdue_reports_the_count (CommandTests.test_close_overdue_reports_the_count) ... ok
test_charges_once_and_sends_one_receipt (MarkPaidTests.test_charges_once_and_sends_one_receipt) ... ok
test_gateway_failure_leaves_the_invoice_open (MarkPaidTests.test_gateway_failure_leaves_the_invoice_open) ... ok
test_overdue_uses_the_clock_it_is_given (MarkPaidTests.test_overdue_uses_the_clock_it_is_given) ... ok
test_unpatched_gateway_is_blocked (MarkPaidTests.test_unpatched_gateway_is_blocked) ... ok
test_list_runs_one_query_for_any_number_of_invoices (ViewTests.test_list_runs_one_query_for_any_number_of_invoices) ... ok
test_pay_reports_whether_it_charged (ViewTests.test_pay_reports_whether_it_charged) ... ok
test_pay_requires_post_and_a_real_invoice (ViewTests.test_pay_requires_post_and_a_real_invoice) ... ok
test_receipt_is_sent_by_a_real_commit (RealCommitTests.test_receipt_is_sent_by_a_real_commit) ... ok
Ran 9 tests | OK
9 passed, 2 warnings
2 passed, 7 deselected
['E       AssertionError: Tuples differ: (True, True) != (True, False)', 'E']
1 failed, 8 deselected, 2 warnings
```

### Read the results

- The suite had nine tests across four classes: service rules, views, a management command and a real commit. All of them passed with Django's runner and with pytest.
- The idempotency test pinned the contract that matters: one charge, one receipt, and the state in the database. The failure test showed that a gateway error leaves the invoice open and sends no mail.
- pytest showed `2 warnings`. They are Django 6.1 deprecation warnings, which say that sending email without configuring `settings.MAILERS` will stop working in a future version. Read warnings in test output and fix them early, because they are the cheapest upgrade notices you will get.
- The unpatched gateway raised, so a test that forgets to patch the network fails instead of calling it.
- The list view was held to one query for five invoices, and the command test controlled the clock.
- With the idempotency check removed, the test failed with `(True, True) != (True, False)`, which says that the second call charged again, and restoring the file fixed it.

{{< part "ops" "Keeping the suite healthy" >}}

- **Run tests on every change, in parallel.** `manage.py test --parallel` and `pytest -n auto` (pytest-xdist) use several processes, each with its own test database. This works only if tests are isolated, so avoid shared files, global state and fixed ports. `--keepdb` and pytest's `--reuse-db` skip recreating the database between runs.
- **Test on the production database engine.** SQLite hides differences in locking, JSON, constraints and case sensitivity. Run PostgreSQL in CI (a service container), at least for the tests that touch transactions, `select_for_update`, full-text search or raw SQL.
- **Control time and randomness.** Inject a clock as the example did, patch `timezone.now` where needed, or use a library such as `time-machine`. Seed random generators, and never depend on the current date in assertions.
- **Block the network by default.** Patch the specific client, or use a plugin that denies sockets (`pytest-socket`), and mock HTTP at the transport level for client code (`responses` for requests, `httpx.MockTransport` for httpx).
- **Keep fixtures small and explicit.** Prefer factories, `setUpTestData` for shared read-only data, and one assertion theme per test. Do not share mutable state between tests.
- **Test the migrations, too.** Run `makemigrations --check` in CI so that models and migrations agree, and test data migrations with the migration executor on a copy of realistic data.
- **Measure coverage as a tool, not a target.** Branch coverage shows untested decisions, but a high number does not prove that the assertions are good. Review untested code that handles money, permissions and deletion first.
- **Hunt flaky tests.** Quarantine them quickly, find the cause (shared state, time, ordering, real network) and fix or delete the test. A suite that people re-run "until green" has stopped protecting you.
- **Test the unhappy paths.** Failures of the gateway, duplicates, missing permissions and bad input are where production bugs live, so each rule deserves a negative test.

| Symptom | Likely cause | First action |
|---|---|---|
| `on_commit` code never runs in a test | `TestCase` rolls back and never commits | `captureOnCommitCallbacks(execute=True)` or `TransactionTestCase` |
| Tests pass alone and fail together | Shared state, a patched object not restored, data from another test | Isolate, use context managers for patches, check ordering with `--shuffle` or `pytest-randomly` |
| The suite takes minutes | Too many `TransactionTestCase`, large fixtures, real I/O | Move to `TestCase`, use factories, run in parallel, reuse the database |
| A test passes locally and fails in CI | Different database engine, time zone or locale | Run the same engine in CI, set `TIME_ZONE` and seeds explicitly |

{{< part "impact" "What you can do now" >}}

- Choose between `SimpleTestCase`, `TestCase`, `TransactionTestCase` and `LiveServerTestCase`, and use `setUpTestData` and factories.
- Isolate tests from the network, the clock, mail and settings, and run commit hooks on purpose.
- Pin behavior with query counts, idempotency checks and negative tests.
- Run the same suite with Django's runner or pytest-django, in parallel and in CI.

{{< callout type="exercise" title="Exercise: Test a discount service" >}}
In a temporary project, write a function `apply_discount(amount_cents, code, today)` in `shop/services.py` that returns the discounted amount: code `SAVE10` takes 10 percent off, `SAVE20` takes 20 percent off but only before 2026-12-31 (`today` is passed in), and any other code raises `ValueError`. Write a `SimpleTestCase` class in `shop/tests.py` with four tests (a normal code, the expiry boundary on and after the last day, an unknown code with `assertRaisesMessage`, and amounts rounding down to whole cents), run them with `python -m django test shop`, and assert that the process exits with status 0.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

project = Path(tempfile.mkdtemp())
(project / "shop").mkdir()
(project / "shop" / "__init__.py").write_text("")
(project / "settings.py").write_text('SECRET_KEY = "demo"\nINSTALLED_APPS = ["shop"]\nDATABASES = {}\n')
(project / "shop" / "services.py").write_text(textwrap.dedent("""
    from datetime import date

    def apply_discount(amount_cents, code, today):
        if code == "SAVE10":
            return amount_cents * 90 // 100
        if code == "SAVE20" and today <= date(2026, 12, 31):
            return amount_cents * 80 // 100
        raise ValueError(f"code {code!r} is not valid")
"""))
(project / "shop" / "tests.py").write_text(textwrap.dedent("""
    from datetime import date

    from django.test import SimpleTestCase
    from shop.services import apply_discount

    class DiscountTests(SimpleTestCase):
        def test_normal_code(self):
            self.assertEqual(apply_discount(1000, "SAVE10", date(2026, 1, 1)), 900)

        def test_expiry_boundary(self):
            self.assertEqual(apply_discount(1000, "SAVE20", date(2026, 12, 31)), 800)
            with self.assertRaises(ValueError):
                apply_discount(1000, "SAVE20", date(2027, 1, 1))

        def test_unknown_code(self):
            with self.assertRaisesMessage(ValueError, "'NOPE' is not valid"):
                apply_discount(1000, "NOPE", date(2026, 1, 1))

        def test_rounds_down_to_whole_cents(self):
            self.assertEqual(apply_discount(999, "SAVE10", date(2026, 1, 1)), 899)
"""))
env = {**os.environ, "PYTHONPATH": str(project), "DJANGO_SETTINGS_MODULE": "settings"}
result = subprocess.run([sys.executable, "-m", "django", "test", "shop"], cwd=project, env=env, capture_output=True, text=True)
assert result.returncode == 0, result.stderr
assert "Ran 4 tests" in result.stderr
```

</details>

{{< quiz id="dj62a" q="Why does a TestCase never run on_commit callbacks by itself?" options="It wraps the test in a transaction that is rolled back, so nothing commits|Callbacks are disabled in tests|Django ignores on_commit in tests" answer="0" explain="Without a real commit the callbacks never fire. captureOnCommitCallbacks(execute=True) runs them, and TransactionTestCase commits for real." >}}

{{< quiz id="dj62b" q="What is the main benefit of a factory function such as make_invoice(**overrides)?" options="Each test states only the fields it cares about, on top of valid defaults|It avoids using the database|It makes tests run in parallel" answer="0" explain="Defaults keep objects valid, and overrides make the test's intent explicit. Schema changes need one edit in the factory." >}}

**Further reading**

- [Django documentation: Testing in Django](https://docs.djangoproject.com/en/stable/topics/testing/) and [Advanced testing topics](https://docs.djangoproject.com/en/stable/topics/testing/advanced/)
- [pytest-django documentation](https://pytest-django.readthedocs.io/) and [factory_boy](https://factoryboy.readthedocs.io/)
- [Python documentation: unittest.mock](https://docs.python.org/3/library/unittest.mock.html)
- Harry Percival, *Test-Driven Development with Python*, 3rd edition (O'Reilly, 2024).
- Brian Okken, *Python Testing with pytest*, 2nd edition (Pragmatic Bookshelf, 2022).
- Titus Winters, Tom Manshreck and Hyrum Wright, *Software Engineering at Google* (O'Reilly, 2020), the chapters on testing.
