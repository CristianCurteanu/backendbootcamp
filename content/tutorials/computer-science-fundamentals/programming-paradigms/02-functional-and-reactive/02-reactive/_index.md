---
title: "Reactive Programming"
linkTitle: "Reactive Programming"
description: "Learn how to build programs that react to streams of events, with subscriptions, transformations and back-pressure, using a small stream class."
weight: 2
---

{{< part "concept" "Why reactive programming" >}}

Some programs do not run from start to end. They **wait for things to happen**: a click, a message, a sensor value, a new order. **Reactive programming** describes what should happen **whenever a new value arrives**, instead of asking for values in a loop.

Two ideas:
- A **stream** is a sequence of values over time. Streams can be transformed with `map` and `filter`, like lists.
- A **subscriber** is code that runs for each new value.

Reactive style is common in user interfaces, event-driven backends and data pipelines. The risk: control flow is harder to follow, because code runs when events arrive, not in the order you read it.

A change in a source is pushed to everything that depends on it.

```mermaid
flowchart LR
  S["source changes"] --> A["observer A"]
  S --> B["observer B"]
  A --> C["derived value"]
```

{{< part "code" "A tiny stream" >}}

```python {output=auto}
from collections.abc import Callable

class Stream:
    def __init__(self) -> None:
        self._subscribers: list[Callable] = []

    def subscribe(self, callback: Callable) -> Callable[[], None]:
        self._subscribers.append(callback)
        return lambda: self._subscribers.remove(callback)      # call it to unsubscribe

    def emit(self, value) -> None:
        for callback in list(self._subscribers):
            callback(value)

    def map(self, function: Callable) -> "Stream":
        out = Stream()
        self.subscribe(lambda value: out.emit(function(value)))
        return out

    def filter(self, predicate: Callable) -> "Stream":
        out = Stream()
        self.subscribe(lambda value: out.emit(value) if predicate(value) else None)
        return out

prices = Stream()
big_orders = prices.map(lambda cents: cents / 100).filter(lambda euros: euros >= 50)
received: list[float] = []
unsubscribe = big_orders.subscribe(received.append)

for cents in (1999, 5000, 12000):
    prices.emit(cents)
print(received)

unsubscribe()
prices.emit(99999)
print(received)
```

```text {filename="Output"}
[50.0, 120.0]
[50.0, 120.0]
```

- `emit` pushes a value to all subscribers. `map` and `filter` create **new streams** that react to the old one.
- `subscribe` returns a function that **cancels** the subscription.
- The code never loops over a list of orders: each value is handled when it arrives.

{{< part "ops" "What goes wrong with event streams" >}}

- **Forgotten subscriptions leak memory.** A subscriber stays in the list, with everything it references, until you unsubscribe.
- **One failing subscriber can stop the others.** Decide what an error should do: log and continue, or stop.
- **A fast producer can overwhelm a slow consumer.** This needs **back-pressure**: a way to slow the producer or drop values. A bounded queue is the simplest form.

```python {output=auto}
import asyncio

async def main() -> None:
    queue: asyncio.Queue[int] = asyncio.Queue(maxsize=2)
    queue.put_nowait(1)
    queue.put_nowait(2)
    try:
        queue.put_nowait(3)
    except asyncio.QueueFull:
        print("queue full: the producer must wait or drop")

    async def producer() -> None:
        await queue.put(3)                # waits until there is space
        print("producer finished after the consumer took one")

    task = asyncio.create_task(producer())
    await asyncio.sleep(0)
    print("consumer takes", await queue.get())
    await task

asyncio.run(main())
```

```text {filename="Output"}
queue full: the producer must wait or drop
consumer takes 1
producer finished after the consumer took one
```

| Symptom | Likely cause | First action |
|---|---|---|
| Memory grows over time | Subscribers never removed | Unsubscribe when the owner is finished |
| Events arrive in an unexpected order | Several producers, no ordering rule | Define ordering, or use one queue |
| Producer is far ahead of consumer | No back-pressure | Use a bounded queue, and decide: wait, drop or fail |

{{< part "impact" "What you can do now" >}}

- Explain streams, subscribers and why reactive code runs "when things happen".
- Build and combine streams with `map` and `filter`, and cancel subscriptions.
- Use a bounded queue to protect a consumer from a fast producer.

{{< callout type="exercise" title="Exercise: An observable value that notifies only on change" >}}
Write `Observable(initial)`. It has `.value`, `.set(new)` and `.subscribe(callback)`. Subscribers are called with the new value **only when it changes**. `subscribe` returns an unsubscribe function.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class Observable:
    def __init__(self, initial) -> None:
        self.value = initial
        self._subscribers = []

    def subscribe(self, callback):
        self._subscribers.append(callback)
        return lambda: self._subscribers.remove(callback)

    def set(self, new) -> None:
        if new == self.value:
            return
        self.value = new
        for callback in list(self._subscribers):
            callback(new)

seen = []
temp = Observable(20)
stop = temp.subscribe(seen.append)
temp.set(21)
temp.set(21)          # no change: no call
temp.set(25)
stop()
temp.set(30)
assert seen == [21, 25]
assert temp.value == 30
```

</details>

{{< quiz id="rx1" q="What is back-pressure?" options="A way to slow or limit a fast producer|A type of loop|An error code" answer="1" explain="It protects a slow consumer from a producer that sends too fast." >}}

**Further reading**

- [ReactiveX: Introduction](https://reactivex.io/intro.html)
- [The Reactive Manifesto](https://www.reactivemanifesto.org/)
- [Python Library: asyncio Queues](https://docs.python.org/3/library/asyncio-queue.html)
