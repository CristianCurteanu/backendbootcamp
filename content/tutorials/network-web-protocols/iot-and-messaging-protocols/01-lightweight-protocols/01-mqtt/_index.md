---
title: "MQTT"
linkTitle: "MQTT"
description: "Learn how MQTT connects devices through a broker with topics, publish and subscribe, and quality of service, by building packets and a small broker yourself."
weight: 1
---

{{< part "concept" "Why MQTT" >}}

A sensor on a battery, with a weak mobile link, cannot afford HTTP's headers and connections. **MQTT** (Message Queuing Telemetry Transport) is made for this: **very small messages** (a header of 2 bytes), one **long-lived connection**, and **publish/subscribe** through a central **broker**.

The model:
- **Clients** never talk to each other. A client **publishes** a message to a **topic** like `home/kitchen/temp`. Clients that **subscribe** to that topic get a copy from the **broker**.
- Topics are paths separated by `/`. Subscriptions may use wildcards: `+` for exactly one level (`home/+/temp`) and `#` for all the remaining levels (`home/#`).
- **Quality of service (QoS)** per message: **0** = at most once (no confirmation), **1** = at least once (the receiver sends `PUBACK`, duplicates are possible), **2** = exactly once (a four-step exchange, the slowest).
- **Retained messages:** the broker keeps the last message of a topic and gives it to new subscribers. **Last Will:** a message that the broker publishes if a client disappears.
- **Keep-alive:** the client sends `PINGREQ` regularly, so the broker knows it is alive.

Each packet has a **fixed header**: one byte with the type (high 4 bits) and flags, followed by the **remaining length**, a number in 1 to 4 bytes, with 7 bits of value per byte and the high bit meaning "more bytes follow".

Clients never talk to each other; the broker routes messages by topic.

```mermaid
flowchart LR
  P["Sensor publishes home/temp"] --> B["Broker"]
  B --> S1["Dashboard subscribed to home/#"]
  B --> S2["Alert service subscribed to home/temp"]
```

{{< part "code" "Packets and a small broker" >}}

### Variable-length numbers and packet framing

MQTT packets start with a type byte and a length that uses one to four bytes.

```python {output=auto}
import socket
import struct
import threading

def encode_length(number: int) -> bytes:
    out = bytearray()
    while True:
        digit, number = number % 128, number // 128
        out.append(digit | 0x80 if number else digit)
        if not number:
            return bytes(out)

def utf8(text: str) -> bytes:
    raw = text.encode()
    return struct.pack("!H", len(raw)) + raw

def packet(first_byte: int, body: bytes) -> bytes:
    return bytes([first_byte]) + encode_length(len(body)) + body

def recv_exact(sock: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise ConnectionError("closed")
        data += chunk
    return data

```

### Build and parse the packet types

Helpers create CONNECT, SUBSCRIBE and PUBLISH packets, and parse a received PUBLISH.

```python {cont=true}
def read_packet(sock: socket.socket) -> tuple[int, bytes]:
    first = recv_exact(sock, 1)[0]
    length, multiplier = 0, 1
    while True:
        byte = recv_exact(sock, 1)[0]
        length += (byte & 0x7F) * multiplier
        multiplier *= 128
        if not byte & 0x80:
            break
    return first, recv_exact(sock, length)

def connect(client_id: str) -> bytes:
    return packet(0x10, utf8("MQTT") + bytes([4, 0x02]) + struct.pack("!H", 60) + utf8(client_id))

def subscribe(packet_id: int, topic: str) -> bytes:
    return packet(0x82, struct.pack("!H", packet_id) + utf8(topic) + bytes([0]))

def publish(topic: str, payload: bytes, qos: int = 0, packet_id: int = 0) -> bytes:
    body = utf8(topic) + (struct.pack("!H", packet_id) if qos else b"") + payload
    return packet(0x30 | (qos << 1), body)

def parse_publish(first: int, body: bytes) -> tuple[str, bytes]:
    topic_length = struct.unpack("!H", body[:2])[0]
    start = 2 + topic_length + (2 if (first >> 1) & 3 else 0)
    return body[2:2 + topic_length].decode(), body[start:]

```

### A minimal broker

The broker keeps a list of subscribers per topic and forwards each publish to them.

```python {cont=true}
subscribers: dict[str, list[socket.socket]] = {}

def serve_client(conn: socket.socket) -> None:
    try:
        while True:
            first, body = read_packet(conn)
            kind = first >> 4
            if kind == 1:
                conn.sendall(bytes([0x20, 2, 0, 0]))                                  # CONNACK, accepted
            elif kind == 8:
                packet_id = struct.unpack("!H", body[:2])[0]
                topic = body[4:4 + struct.unpack("!H", body[2:4])[0]].decode()
                subscribers.setdefault(topic, []).append(conn)
                conn.sendall(bytes([0x90, 3]) + struct.pack("!H", packet_id) + bytes([0]))   # SUBACK
            elif kind == 3:
                topic, payload = parse_publish(first, body)
                if (first >> 1) & 3 == 1:
                    conn.sendall(bytes([0x40, 2]) + body[2 + struct.unpack("!H", body[:2])[0]:][:2])   # PUBACK
                for target in subscribers.get(topic, []):
                    target.sendall(publish(topic, payload))
            elif kind == 14:
                return
    except ConnectionError:
        return

```

### Publish and subscribe

Two clients connect: one subscribes, and one publishes a reading.

```python {cont=true}
listener = socket.socket()
listener.bind(("127.0.0.1", 0))
listener.listen()
threading.Thread(target=lambda: [threading.Thread(target=serve_client, args=(listener.accept()[0],), daemon=True).start() for _ in range(2)], daemon=True).start()
address = listener.getsockname()

print("remaining length 127 ->", encode_length(127).hex(), "| 128 ->", encode_length(128).hex(), "| 16384 ->", encode_length(16384).hex(), "| max ->", encode_length(268_435_455).hex())
message = publish("a/b", b"21.5")
print("PUBLISH a/b 21.5:", message.hex(" "), f"({len(message)} bytes)")

watcher = socket.create_connection(address, timeout=5)
watcher.sendall(connect("watcher"))
print("CONNACK:", read_packet(watcher))
watcher.sendall(subscribe(1, "home/temp"))
print("SUBACK :", read_packet(watcher))

sensor = socket.create_connection(address, timeout=5)
sensor.sendall(connect("sensor"))
read_packet(sensor)
sensor.sendall(publish("home/temp", b"21.5", qos=1, packet_id=77))
print("PUBACK for the sensor, packet id:", struct.unpack("!H", read_packet(sensor)[1])[0])
print("watcher received:", parse_publish(*read_packet(watcher)))
sensor.sendall(bytes([0xE0, 0]))
watcher.sendall(bytes([0xE0, 0]))
```

```text {filename="Output"}
remaining length 127 -> 7f | 128 -> 8001 | 16384 -> 808001 | max -> ffffff7f
PUBLISH a/b 21.5: 30 09 00 03 61 2f 62 32 31 2e 35 (11 bytes)
CONNACK: (32, b'\x00\x00')
SUBACK : (144, b'\x00\x01\x00')
PUBACK for the sensor, packet id: 77
watcher received: ('home/temp', b'21.5')
```

- The topic (3 characters) and the 4-byte payload made an **11-byte** packet: 2 bytes of fixed header, 2 bytes for the topic length, 3 for the topic and 4 for the payload. An HTTP request for the same data would be many times larger.
- The sensor and the watcher never connected to each other. The broker routed the message by **topic**.
- With QoS 1 the sensor got a `PUBACK` with its own packet id (77), so it knows that the broker has the message.

{{< part "ops" "Running MQTT" >}}

- **Use TLS** (port **8883**) and authentication (user names, client certificates). Plain MQTT on port 1883 is readable. Never expose an open broker to the internet.
- **Authorize by topic.** An ACL should give each device only its own topics (`devices/<id>/#`). Without it, one stolen device can read everything.
- **Choose QoS by need.** QoS 0 for frequent readings that can be lost, QoS 1 for commands and events (and make handlers **idempotent**, because duplicates occur), QoS 2 only when you need it.
- **Unique client IDs.** Two clients with the same ID kick each other off, causing reconnect loops.
- **Reconnect with backoff, and set a Last Will** so that others see when a device goes offline. Use retained messages for the current state (such as "online").
- **Plan the topic tree early:** `site/device/measurement`. Avoid putting data inside the topic, and avoid a leading `/`.
- **Scale:** a single broker is a point of failure. Use a cluster (such as EMQX, HiveMQ, or Mosquitto with bridging), and watch connections, message rates and queue sizes.

```bash {norun=true}
mosquitto_sub -h broker.example.com -p 8883 --cafile ca.pem -t 'home/#' -v     # watch all topics below home
mosquitto_pub -h broker.example.com -p 8883 --cafile ca.pem -t home/temp -m 21.5 -q 1
```

| Symptom | Likely cause | First action |
|---|---|---|
| A device keeps disconnecting and reconnecting | Duplicate client ID, or a keep-alive too short | Give each device a unique ID, tune keep-alive |
| Subscriber misses messages while offline | QoS 0 or a clean session | Use QoS 1 and a persistent session |
| New subscribers see no current state | No retained message | Publish the state with the retain flag |
| A device can read other devices' data | No topic ACL | Add per-device ACLs |

{{< part "impact" "What you can do now" >}}

- Explain publish/subscribe, topics, wildcards, QoS levels, retained messages and Last Will.
- Encode MQTT packets, including the variable remaining length.
- Design a topic tree, and secure a broker with TLS and per-device topic permissions.

{{< callout type="exercise" title="Exercise: Match MQTT topic filters" >}}
Write `topic_matches(topic_filter, topic)`. `+` matches exactly one level. `#` matches any number of levels, but must be the last level of the filter, and also matches the parent (`sport/#` matches `sport`). Raise `ValueError` for a filter with a misplaced `#`.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
def topic_matches(topic_filter: str, topic: str) -> bool:
    filter_levels = topic_filter.split("/")
    topic_levels = topic.split("/")
    for index, level in enumerate(filter_levels):
        if level == "#":
            if index != len(filter_levels) - 1:
                raise ValueError("# must be the last level")
            return True
        if index >= len(topic_levels):
            return False
        if level != "+" and level != topic_levels[index]:
            return False
    return len(filter_levels) == len(topic_levels)

assert topic_matches("sport/tennis/player1", "sport/tennis/player1")
assert topic_matches("sport/+/player1", "sport/tennis/player1")
assert not topic_matches("sport/+", "sport/tennis/player1")
assert topic_matches("sport/#", "sport/tennis/player1")
assert topic_matches("sport/#", "sport")
assert topic_matches("#", "any/topic/at/all")
assert topic_matches("+/+", "a/b") and not topic_matches("+/+", "a")
assert not topic_matches("home/temp", "home/humidity")
try:
    topic_matches("sport/#/x", "sport/a/x")
except ValueError:
    pass
else:
    raise AssertionError("a misplaced # must be rejected")
```

</details>

{{< quiz id="mqtt1" q="Which MQTT QoS level can deliver a message more than once?" options="QoS 1, at least once|QoS 0|None of them" answer="0" explain="With QoS 1 the sender repeats a message until it is acknowledged, so a duplicate is possible." >}}

**Further reading**

- [MQTT Version 3.1.1 specification (OASIS)](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html)
- [MQTT specification overview (mqtt.org)](https://mqtt.org/mqtt-specification/)
- [Eclipse Mosquitto documentation](https://mosquitto.org/documentation/)
