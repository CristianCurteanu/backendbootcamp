---
title: "Aggregation and Expressions"
linkTitle: "Aggregation and Expressions"
description: "Push computation into the database with aggregate and annotate, conditional expressions, subqueries, EXISTS and window functions, and avoid join fan-out."
weight: 3
---

{{< part "concept" "Let the database do the arithmetic" >}}

A common mistake is to load rows into Python to sum, rank or group them. Databases do this better: they work next to the data, use indexes, and send back only the answer. Django's ORM exposes this power through **expressions**, objects that describe a piece of SQL.

The main building blocks:

- **`aggregate()`** collapses the whole queryset into one dictionary of values: `Order.objects.aggregate(total=Sum("amount"))`. It is a terminal operation and does not return a queryset.
- **`annotate()`** adds a computed value to each object. With an aggregate (`Count`, `Sum`, `Avg`, `Max`), it groups by the model's primary key, so each customer gets its own total. `values("field").annotate(...)` changes the grouping to that field. A `filter()` placed **after** `annotate()` on an aggregate becomes a SQL `HAVING`.
- **Conditional expressions**: `Case(When(...), default=...)` is an `if` inside SQL. The `filter=Q(...)` argument of an aggregate computes several figures in one pass (`Count("id", filter=Q(status="paid"))`). `Coalesce` replaces `NULL` with a default.
- **`Subquery`, `OuterRef` and `Exists`** embed a second query that depends on the outer row, such as "the latest order of each customer". `Exists` is the efficient way to ask "has any related row" without loading it.
- **Window functions** (`Window`, `Rank`, `RowNumber`, `Sum` with `partition_by` and `order_by`) compute per-row values over a group of rows, such as a running total or the rank within a customer, without collapsing rows.

The biggest trap is the **join fan-out**. If you annotate two aggregates across two different to-many relations in one query, the JOINs multiply rows, and both counts are inflated. Use `distinct=True` for counts, or compute one of the values in a `Subquery`. Whenever a number looks too large, print `str(qs.query)` and look at the joins.

```mermaid
flowchart LR
  Q["QuerySet"] --> A["annotate(Count/Sum...) per object"]
  Q --> G["values(field).annotate(...) per group"]
  Q --> W["Window(...) per row, over a partition"]
  Q --> S["Subquery / Exists per outer row"]
  G --> H["filter(...) after annotate = HAVING"]
```

{{< part "code" "Reports without loading rows" >}}

### Set up customers, orders and tickets

The script registers itself as the installed app `shop`, so reverse relations work. Four customers have orders with different statuses, and two of them also have support tickets (used for the fan-out trap).

```python {output=auto}
import sys
from datetime import date

import django
from django.conf import settings

sys.modules["shop"] = sys.modules[__name__]
settings.configure(
    SECRET_KEY="demo", USE_TZ=True, INSTALLED_APPS=["django.contrib.contenttypes", "shop"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
)
django.setup()

from django.db import connection, models

class Customer(models.Model):
    name = models.CharField(max_length=40)

    class Meta:
        app_label = "shop"

class Order(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="orders")
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=10)
    placed = models.DateField()

    class Meta:
        app_label = "shop"

class Ticket(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="tickets")

    class Meta:
        app_label = "shop"

with connection.schema_editor() as editor:
    for model in (Customer, Order, Ticket):
        editor.create_model(model)

people = {name: Customer.objects.create(name=name) for name in ("Ada", "Grace", "Linus", "Nobody")}
rows = [("Ada", 100, "paid", date(2026, 1, 5)), ("Ada", 250, "paid", date(2026, 2, 7)), ("Ada", 80, "refunded", date(2026, 2, 9)),
        ("Grace", 400, "paid", date(2026, 1, 20)), ("Grace", 40, "pending", date(2026, 3, 1)), ("Linus", 60, "paid", date(2026, 3, 3))]
Order.objects.bulk_create([Order(customer=people[n], amount=a, status=s, placed=d) for n, a, s, d in rows])
Ticket.objects.bulk_create([Ticket(customer=people["Ada"]) for _ in range(3)] + [Ticket(customer=people["Grace"])])
print(Order.objects.count(), Ticket.objects.count())
```

### aggregate collapses, annotate keeps the rows

`aggregate()` returns one dictionary. `annotate()` adds a per-customer value, and a filter on that value becomes `HAVING`.

```python {cont=true}
from django.db.models import Avg, Count, F, Max, Q, Sum

print(Order.objects.aggregate(total=Sum("amount"), biggest=Max("amount"), average=Avg("amount"), n=Count("id")))
per_customer = Customer.objects.annotate(total=Sum("orders__amount"), n=Count("orders")).order_by("-total")
print([(c.name, c.total, c.n) for c in per_customer])
big = Customer.objects.annotate(total=Sum("orders__amount")).filter(total__gte=300)
print([c.name for c in big], "HAVING" in str(big.query))
```

### Several figures in one pass with filtered aggregates

Instead of three queries, each aggregate can have its own `filter`. `Coalesce` turns the empty sum of a customer without orders into `0`.

```python {cont=true}
from django.db.models.functions import Coalesce

report = Customer.objects.annotate(
    paid=Coalesce(Sum("orders__amount", filter=Q(orders__status="paid")), 0),
    refunded=Coalesce(Sum("orders__amount", filter=Q(orders__status="refunded")), 0),
    open_orders=Count("orders", filter=Q(orders__status="pending")),
).order_by("name")
print([(c.name, c.paid, c.refunded, c.open_orders) for c in report])
```

### Group by month with values().annotate()

`values()` first chooses the grouping column, and `annotate()` after it aggregates per group.

```python {cont=true}
from django.db.models.functions import TruncMonth

monthly = (Order.objects.filter(status="paid").annotate(month=TruncMonth("placed"))
           .values("month").annotate(revenue=Sum("amount"), orders=Count("id")).order_by("month"))
print([(row["month"].isoformat(), row["revenue"], row["orders"]) for row in monthly])
```

### The join fan-out trap

Counting orders and tickets together multiplies the rows: Ada has 3 orders and 3 tickets, so the join returns 9 rows. `distinct=True` removes the duplicates, and a subquery avoids the join entirely.

```python {cont=true}
from django.db.models import OuterRef, Subquery

wrong = Customer.objects.annotate(orders_n=Count("orders"), tickets_n=Count("tickets")).get(name="Ada")
print("wrong:", wrong.orders_n, wrong.tickets_n)
right = Customer.objects.annotate(orders_n=Count("orders", distinct=True), tickets_n=Count("tickets", distinct=True)).get(name="Ada")
print("distinct:", right.orders_n, right.tickets_n)

ticket_count = (Ticket.objects.filter(customer=OuterRef("pk")).order_by().values("customer").annotate(n=Count("id")).values("n"))
safe = Customer.objects.annotate(orders_n=Count("orders"), tickets_n=Coalesce(Subquery(ticket_count), 0)).get(name="Ada")
print("subquery:", safe.orders_n, safe.tickets_n)
```

### Case, When, Exists and Subquery

`Case` and `When` classify rows in SQL, `Exists` answers a yes/no question per customer, and a `Subquery` reads the latest order of each customer.

```python {cont=true}
from django.db.models import Case, CharField, Exists, Value, When

tiered = Order.objects.annotate(tier=Case(
    When(amount__gte=200, then=Value("large")), When(amount__gte=80, then=Value("medium")),
    default=Value("small"), output_field=CharField())).values_list("amount", "tier").order_by("amount")
print(list(tiered))

latest = Order.objects.filter(customer=OuterRef("pk")).order_by("-placed")
customers = Customer.objects.annotate(
    has_refund=Exists(Order.objects.filter(customer=OuterRef("pk"), status="refunded")),
    last_amount=Subquery(latest.values("amount")[:1]),
).order_by("name")
print([(c.name, c.has_refund, c.last_amount) for c in customers])
print([c.name for c in Customer.objects.filter(~Exists(Order.objects.filter(customer=OuterRef("pk"))))])
```

### Window functions: rank and running total

A window function keeps every row and adds a value computed over a partition. Here each order gets its rank within the customer and a running total of paid revenue by date.

```python {cont=true}
from django.db.models import Window
from django.db.models.functions import Rank

ranked = Order.objects.annotate(
    rank=Window(Rank(), partition_by=[F("customer")], order_by=F("amount").desc()),
    running=Window(Sum("amount"), partition_by=[F("customer")], order_by=F("placed").asc()),
).order_by("customer", "placed")
print([(o.customer.name, o.amount, o.rank, o.running) for o in ranked.select_related("customer")])
```

```text {filename="Output"}
6 4
{'total': 930, 'biggest': 400, 'average': 155.0, 'n': 6}
[('Grace', 440, 2), ('Ada', 430, 3), ('Linus', 60, 1), ('Nobody', None, 0)]
['Ada', 'Grace'] True
[('Ada', 350, 80, 0), ('Grace', 400, 0, 1), ('Linus', 60, 0, 0), ('Nobody', 0, 0, 0)]
[('2026-01-01', 500, 2), ('2026-02-01', 250, 1), ('2026-03-01', 60, 1)]
wrong: 9 9
distinct: 3 3
subquery: 3 3
[(40, 'small'), (60, 'small'), (80, 'medium'), (100, 'medium'), (250, 'large'), (400, 'large')]
[('Ada', True, 80), ('Grace', False, 40), ('Linus', False, 60), ('Nobody', False, None)]
['Nobody']
[('Ada', 100, 2, 100), ('Ada', 250, 1, 350), ('Ada', 80, 3, 430), ('Grace', 400, 1, 400), ('Grace', 40, 2, 440), ('Linus', 60, 1, 60)]
```

### Read the results

- `aggregate()` returned one dictionary for the whole table, and `annotate()` gave each customer a total and an order count. The filter on the aggregate used `HAVING`.
- One query produced paid, refunded and pending figures per customer, and the customer without orders got `0` instead of `NULL`.
- Grouping by month returned one row per month for paid orders (January 500 from two orders, February 250, March 60), as `values("month")` defined the groups.
- The fan-out example showed the trap: counting two relations at once reported 9 orders and 9 tickets for Ada, instead of 3 and 3. `distinct=True` and the subquery both fixed it.
- `Case` assigned the tiers, `Exists` found the customer with a refund, the subquery read the last order of each customer, and the negated `Exists` found the customer without orders.
- The window functions kept all six rows and added the rank by amount within each customer and the running total by date.

{{< part "ops" "Aggregations at scale" >}}

- **Look at the SQL.** Print `str(qs.query)` or use `qs.explain()` when a number looks wrong or a report is slow. Check for unintended `JOIN`s, and for `GROUP BY` on many columns.
- **Index the columns you group, filter and join on.** An aggregate over millions of rows without an index scans the table. A composite index that matches `WHERE` and `GROUP BY` can turn a scan into an index-only read.
- **Keep reports off the primary.** Heavy aggregation competes with the writes of the application. Use a read replica (a second entry in `DATABASES` and a database router), a materialized view, or a pre-aggregated summary table updated by a job.
- **Know the cost of `COUNT(*)`.** On PostgreSQL an exact count of a large table scans it. For dashboards use approximate counts or maintained counters, and do not show `count()` for deep pagination.
- **Be careful with floats and money.** `Avg` of an integer column returns a float or decimal depending on the backend. Store money as integers of minor units or `DecimalField`, and round in one place.
- **Time zones matter in groupings.** `TruncDate` and `TruncMonth` use the current time zone (with `USE_TZ = True`). Pass `tzinfo=` explicitly in reports so that day boundaries are the ones the business means.
- **Window functions need support.** SQLite from 3.25, PostgreSQL, MySQL 8 and later support them. Check the minimum versions of the databases you deploy on.
- **Do not hide business rules in clever annotations.** A long `Case` expression is hard to read and test. Name it in a custom queryset method with a docstring and a test that checks the figures on known data.
- **Test the numbers.** Aggregation bugs give plausible but wrong totals. Write tests with small, hand-checked data sets, as the examples do.

| Symptom | Likely cause | First action |
|---|---|---|
| Totals are multiplied | Two to-many joins in one query (fan-out) | `distinct=True`, or move one aggregate into a `Subquery` |
| `HAVING` expected but the filter ran before the aggregate | `filter()` placed before `annotate()` | Put `filter()` on the annotation after `annotate()` |
| `Sum` returns `None` | No rows matched | `Coalesce(Sum(...), 0)` |
| Report is slow only in production | Missing index, or a scan over a large table | `explain()` and add an index, or pre-aggregate |

{{< part "impact" "What you can do now" >}}

- Choose between `aggregate`, `annotate`, `values().annotate()` and window functions for a report.
- Compute several figures in one query with filtered aggregates, `Case` and `Coalesce`.
- Use `Subquery`, `OuterRef` and `Exists` for per-row questions.
- Recognize and fix the join fan-out, and read the generated SQL.

{{< callout type="exercise" title="Exercise: Top customer per month" >}}
Using `Customer` and `Order` as above, write `best_customer_per_month()` that returns a dictionary from month (`"2026-01"`) to the name of the customer with the highest total of paid orders in that month. Use one grouped query (`TruncMonth` on `placed`, `values` of month and customer name, a `Sum` of the paid amounts) and choose the top customer per month in Python from those rows. Check the result for the sample data: January goes to Grace (400), February to Ada (250) and March to Linus (60).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
import sys
from datetime import date

import django
from django.conf import settings

sys.modules["shop"] = sys.modules[__name__]
settings.configure(SECRET_KEY="demo", USE_TZ=True, INSTALLED_APPS=["django.contrib.contenttypes", "shop"],
                   DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}})
django.setup()

from django.db import connection, models
from django.db.models import Sum
from django.db.models.functions import TruncMonth

class Customer(models.Model):
    name = models.CharField(max_length=40)

    class Meta:
        app_label = "shop"

class Order(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="orders")
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=10)
    placed = models.DateField()

    class Meta:
        app_label = "shop"

with connection.schema_editor() as editor:
    editor.create_model(Customer)
    editor.create_model(Order)
people = {n: Customer.objects.create(name=n) for n in ("Ada", "Grace", "Linus")}
for n, a, s, d in [("Ada", 100, "paid", date(2026, 1, 5)), ("Ada", 250, "paid", date(2026, 2, 7)), ("Ada", 80, "refunded", date(2026, 2, 9)),
                   ("Grace", 400, "paid", date(2026, 1, 20)), ("Grace", 40, "pending", date(2026, 3, 1)), ("Linus", 60, "paid", date(2026, 3, 3))]:
    Order.objects.create(customer=people[n], amount=a, status=s, placed=d)

def best_customer_per_month():
    rows = (Order.objects.filter(status="paid").annotate(month=TruncMonth("placed"))
            .values("month", "customer__name").annotate(total=Sum("amount")))
    best = {}
    for row in rows:
        key = row["month"].strftime("%Y-%m")
        if key not in best or row["total"] > best[key][1]:
            best[key] = (row["customer__name"], row["total"])
    return {month: name for month, (name, _) in sorted(best.items())}

assert best_customer_per_month() == {"2026-01": "Grace", "2026-02": "Ada", "2026-03": "Linus"}
```

</details>

{{< quiz id="dj23a" q="Why can two Count() annotations over different to-many relations give inflated numbers?" options="The JOINs multiply rows, so each count sees duplicates|Count() ignores filters|annotate() only supports one aggregate" answer="0" explain="Joining two to-many relations returns the product of their rows. Use distinct=True or compute one aggregate in a Subquery." >}}

{{< quiz id="dj23b" q="What does a filter() after annotate(total=Sum(...)) become in SQL?" options="A HAVING clause|A WHERE clause on the raw column|A subquery in the SELECT list" answer="0" explain="A condition on an aggregate cannot be a WHERE. Django generates HAVING for filters on aggregate annotations." >}}

**Further reading**

- [Django documentation: Aggregation](https://docs.djangoproject.com/en/stable/topics/db/aggregation/), [Query expressions](https://docs.djangoproject.com/en/stable/ref/models/expressions/) and [Database functions](https://docs.djangoproject.com/en/stable/ref/models/database-functions/)
- [PostgreSQL documentation: Window functions](https://www.postgresql.org/docs/current/tutorial-window.html)
- Markus Winand, *SQL Performance Explained* (self-published, 2012).
- Alan Beaulieu, *Learning SQL*, 3rd edition (O'Reilly, 2020).
- Daniel Roy Greenfeld and Audrey Roy Greenfeld, *Two Scoops of Django 3.x* (Feldroy, 2021).
