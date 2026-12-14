---
title: "AMQP"
linkTitle: "AMQP"
description: "Learn how AMQP 0-9-1 routes messages through exchanges, bindings and queues, how its binary frames are built, and how to build reliable consumers."
weight: 1
---

{{< part "concept" "Why AMQP" >}}

**AMQP** (Advanced Message Queuing Protocol) is a protocol for **message brokers** such as RabbitMQ. A backend uses it to **decouple** services: a web server puts a job in a queue, and a worker takes it later. This evens out load spikes, and keeps one slow part from blocking the rest.

Version **0-9-1** (used by RabbitMQ) has this model:
- A **producer** publishes a message to an **exchange**, never directly to a queue.
- The exchange routes the message to **queues**, using **bindings** (rules) and the message's **routing key**. Types of exchange: **direct** (the key must equal the binding key), **fanout** (to all bound queues), **topic** (patterns: `*` is one word, `#` is zero or more words, words separated by dots), and **headers**.
- A **consumer** reads from a queue. It must **acknowledge** (`ack`) each message after it is processed. If the consumer dies without an ack, the broker gives the message to another consumer.
- One TCP connection carries many lightweight **channels**.

Compared with MQTT: AMQP is richer in routing and reliability and is made for **service-to-service** messaging. MQTT is lighter and made for **devices**. (Note: AMQP 1.0 is a different, standardised protocol.)

On the wire, AMQP 0-9-1 starts with the 8 bytes `AMQP\x00\x00\x09\x01`, then both sides exchange **frames**: a 1-byte type (1 method, 2 content header, 3 content body, 8 heartbeat), a 2-byte channel, a 4-byte size, the payload, and the end byte `0xCE`.

A producer sends to an exchange, bindings route to queues, and consumers acknowledge.

```mermaid
flowchart LR
  P["Producer"] --> X{"Exchange"}
  X -->|"binding: order.created"| Q1["Queue: billing"]
  X -->|"binding: order.paid"| Q2["Queue: shipping"]
  Q1 --> C1["Consumer, then ack"]
  Q2 --> C2["Consumer, then ack"]
```

{{< part "code" "Frames and routing" >}}

```python {output=auto}
import struct

HEADER = b"AMQP\x00\x00\x09\x01"
METHOD, CONTENT_HEADER, BODY, HEARTBEAT = 1, 2, 3, 8
FRAME_END = 0xCE

def frame(frame_type: int, channel: int, payload: bytes) -> bytes:
    return struct.pack("!BHI", frame_type, channel, len(payload)) + payload + bytes([FRAME_END])

def parse_frame(data: bytes) -> tuple[int, int, bytes]:
    frame_type, channel, size = struct.unpack("!BHI", data[:7])
    if data[7 + size] != FRAME_END:
        raise ValueError("bad frame end")
    return frame_type, channel, data[7:7 + size]

def short_string(text: str) -> bytes:
    raw = text.encode()
    return bytes([len(raw)]) + raw

print("protocol header:", HEADER)
print("heartbeat      :", frame(HEARTBEAT, 0, b"").hex(" "))

body = b'{"order": 42}'
publish = frame(METHOD, 1, struct.pack("!HH", 60, 40) + struct.pack("!H", 0) + short_string("orders") + short_string("order.created") + b"\x00")
content_header = frame(CONTENT_HEADER, 1, struct.pack("!HHQH", 60, 0, len(body), 0))
content_body = frame(BODY, 1, body)
for name, data in (("Basic.Publish", publish), ("content header", content_header), ("content body", content_body)):
    frame_type, channel, payload = parse_frame(data)
    print(f"{name:15} type={frame_type} channel={channel} payload={len(payload)} bytes")
print("class and method of the first frame:", struct.unpack("!HH", parse_frame(publish)[2][:4]), "(60 = Basic, 40 = Publish)")
```

```text {filename="Output"}
protocol header: b'AMQP\x00\x00\t\x01'
heartbeat      : 08 00 00 00 00 00 00 ce
Basic.Publish   type=1 channel=1 payload=28 bytes
content header  type=2 channel=1 payload=14 bytes
content body    type=3 channel=1 payload=13 bytes
class and method of the first frame: (60, 40) (60 = Basic, 40 = Publish)
```

One publish takes three frames: the **method**, the **content header** (which holds the body size), and the **body**.

Now the routing, with **direct** and **fanout** exchanges and acknowledgements:

```python {output=auto}
from collections import defaultdict, deque

class Broker:
    def __init__(self) -> None:
        self.queues: dict[str, deque] = defaultdict(deque)
        self.exchanges: dict[str, tuple[str, list[tuple[str, str]]]] = {}

    def declare_exchange(self, name: str, kind: str) -> None:
        self.exchanges[name] = (kind, [])

    def bind(self, exchange: str, queue: str, key: str = "") -> None:
        self.exchanges[exchange][1].append((queue, key))
        self.queues[queue]                                           # make sure the queue exists

    def publish(self, exchange: str, key: str, message: str) -> list[str]:
        kind, bindings = self.exchanges[exchange]
        targets = [q for q, k in bindings if kind == "fanout" or k == key]
        for queue in targets:
            self.queues[queue].append(message)
        return targets

broker = Broker()
broker.declare_exchange("orders", "direct")
broker.declare_exchange("events", "fanout")
broker.bind("orders", "billing", "order.created")
broker.bind("orders", "shipping", "order.paid")
broker.bind("events", "audit")
broker.bind("events", "analytics")

print("direct, key order.created ->", broker.publish("orders", "order.created", "order 42"))
print("direct, key unknown       ->", broker.publish("orders", "order.lost", "order 43"), "(dropped)")
print("fanout                    ->", broker.publish("events", "", "user signed in"))

unacknowledged = {}
message = broker.queues["billing"].popleft()                          # a consumer takes the message...
unacknowledged[1] = message                                           # ...the broker waits for an ack
print("waiting for ack:", unacknowledged)
broker.queues["billing"].appendleft(unacknowledged.pop(1))            # the consumer died: the message goes back
print("after a consumer crash, billing queue:", list(broker.queues["billing"]))
```

```text {filename="Output"}
direct, key order.created -> ['billing']
direct, key unknown       -> [] (dropped)
fanout                    -> ['audit', 'analytics']
waiting for ack: {1: 'order 42'}
after a consumer crash, billing queue: ['order 42']
```

{{< part "ops" "Running AMQP reliably" >}}

- **Acknowledge after the work is done,** not before. Use **manual acks**. With auto-ack a crash loses the message.
- **Expect duplicates.** A message can be delivered again after a failure, so consumers must be **idempotent** (use a message ID, and store handled IDs).
- **Make the data durable:** a durable queue, persistent messages (`delivery_mode=2`), and **publisher confirms**, so the producer knows that the broker has stored the message.
- **Set a prefetch limit** (`basic.qos`), so that one consumer does not take thousands of messages that it cannot handle.
- **Dead-letter queues:** send messages that fail again and again to a separate queue (DLX) for review, with a retry limit. A "poison" message should not block the queue.
- **Monitor queue length and consumer count.** A growing queue means the consumers are too slow or gone.
- **Secure it:** TLS on port **5671** (5672 is plain), one account per application, and limited permissions per virtual host.
- **Reconnect logic:** connections and channels close. Clients must reconnect and redeclare what they need.

```bash {norun=true}
rabbitmqctl list_queues name messages consumers      # queue length and number of consumers
rabbitmqctl list_exchanges name type
rabbitmq-diagnostics check_running
```

| Symptom | Likely cause | First action |
|---|---|---|
| Queue grows without end | Consumers too slow, or none connected | Scale the consumers, check for errors |
| Messages lost after a broker restart | Non-durable queue or non-persistent messages | Declare durable queues, publish as persistent, use confirms |
| The same job runs twice | Redelivery after a missing ack | Make handlers idempotent |
| One bad message loops forever | No retry limit | Add a dead-letter exchange and a limit |

{{< part "impact" "What you can do now" >}}

- Explain producers, exchanges, bindings, queues and consumers, and the exchange types.
- Read AMQP 0-9-1 frames, and explain how one publish becomes three frames.
- Design reliable messaging: manual acks, durable queues, confirms, idempotent consumers and dead-letter queues.

{{< callout type="exercise" title="Exercise: Match topic exchange routing keys" >}}
A **topic** exchange matches a routing key against a pattern. Both are words separated by dots. `*` matches exactly one word. `#` matches zero or more words. Write `topic_matches(pattern, key)` and test it with `stock.*.nyse`, `stock.#` and `#`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from functools import lru_cache

def topic_matches(pattern: str, key: str) -> bool:
    pattern_words = pattern.split(".")
    key_words = key.split(".") if key else []

    @lru_cache(maxsize=None)
    def match(p: int, k: int) -> bool:
        if p == len(pattern_words):
            return k == len(key_words)
        word = pattern_words[p]
        if word == "#":
            return any(match(p + 1, skip) for skip in range(k, len(key_words) + 1))
        if k == len(key_words):
            return False
        return (word == "*" or word == key_words[k]) and match(p + 1, k + 1)

    return match(0, 0)

assert topic_matches("stock.*.nyse", "stock.ibm.nyse")
assert not topic_matches("stock.*.nyse", "stock.nyse")
assert not topic_matches("stock.*.nyse", "stock.a.b.nyse")
assert topic_matches("stock.#", "stock")
assert topic_matches("stock.#", "stock.ibm.nyse")
assert topic_matches("#", "anything.at.all") and topic_matches("#", "")
assert topic_matches("#.error", "app.db.error") and topic_matches("#.error", "error")
assert not topic_matches("order.created", "order.paid")
assert topic_matches("*.paid.#", "order.paid") and topic_matches("*.paid.#", "order.paid.eu.1")
```

</details>

{{< quiz id="amqp1" q="What must a consumer send after processing a message so the broker can delete it?" options="An acknowledgement (ack)|A new publish|Nothing" answer="0" explain="Without an ack, the broker treats the message as unprocessed and delivers it again." >}}

**Further reading**

- [AMQP 0-9-1 specification (PDF)](https://www.rabbitmq.com/resources/specs/amqp0-9-1.pdf)
- [RabbitMQ: AMQP 0-9-1 Model Explained](https://www.rabbitmq.com/tutorials/amqp-concepts)
- [RabbitMQ: Reliability Guide](https://www.rabbitmq.com/docs/reliability)
