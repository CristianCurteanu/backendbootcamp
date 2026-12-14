---
title: "EventEmitter"
linkTitle: "EventEmitter"
description: "Use EventEmitter to decouple parts of a program, handle the special error event, avoid listener leaks, and wait for events with once, on and async iteration."
weight: 1
---

{{< part "concept" "Why events" >}}

Some things happen **more than once, at times you do not control**: a connection arrives, a chunk of data is ready, a file finishes, a job completes. A function that returns one value cannot describe that. The **observer pattern** can: one side **emits** named events, and any number of listeners **react**, without the emitter knowing who they are.

In Node.js, `EventEmitter` from `node:events` is this pattern, and it is under almost everything: streams, HTTP servers, sockets, child processes and `process` itself are all emitters. A class that extends `EventEmitter` gets:
- `on(name, listener)` and `once(name, listener)` to subscribe, `off` to unsubscribe,
- `emit(name, ...args)` to call all listeners **synchronously, in the order they were added**,
- `listenerCount`, `prependListener`, `removeAllListeners`.

Two rules matter for correctness:
- The event named **`"error"` is special.** If you emit `"error"` and **nobody listens**, `emit` **throws** the error, which usually crashes the process. Every emitter that can fail needs an `error` listener.
- `emit` is **synchronous**. The listeners run before `emit` returns, on the same call stack. A slow listener slows the emitter, and an exception in a listener propagates to the code that called `emit`.

Listeners subscribe to a named event, and emit calls them in order with the arguments.

```mermaid
flowchart LR
  A["emitter.on('data', f1)"] --> E(("EventEmitter"))
  B["emitter.on('data', f2)"] --> E
  C["emitter.emit('data', 42)"] --> E
  E -->|"calls in order"| F["f1(42) then f2(42)"]
```

{{< part "code" "Emit, listen, fail, and wait" >}}

### A class that emits events

An EventEmitter subclass announces progress, and listeners react.

```js {output=auto}
import { EventEmitter, once, on } from "node:events";

class Job extends EventEmitter {
  run(items) {
    process.nextTick(() => {                                      // let the caller attach listeners first
      try {
        items.forEach((item, index) => {
          if (item < 0) throw new RangeError(`bad item ${item}`);
          this.emit("progress", { index, item });
        });
        this.emit("done", items.length);
      } catch (error) {
        this.emit("error", error);
      }
    });
    return this;
  }
}

const seen = [];
const job = new Job();
job.on("progress", ({ item }) => seen.push(`first:${item}`));
job.on("progress", ({ item }) => seen.push(`second:${item}`));       // same event, second listener
job.once("done", (count) => seen.push(`done:${count}`));
job.run([1, 2]);
await once(job, "done");
console.log("listeners run in order, synchronously:", seen);
console.log("once removed itself:", job.listenerCount("done"), "| progress listeners:", job.listenerCount("progress"));

```

### Errors, and the once helper

An error event with no listener throws, and once turns an event into a promise.

```js {cont=true}
const failing = new Job();
try {
  failing.emit("error", new Error("nobody is listening"));
} catch (error) {
  console.log("emit('error') without a listener throws:", error.message);
}

const withHandler = new Job();
withHandler.on("error", (error) => console.log("error handled:", error.message));
withHandler.run([1, -1]);
await once(withHandler, "error");

try {
  await once(new Job().run([-5]), "done");
} catch (error) {
  console.log("once() rejects when 'error' is emitted first:", error.message);
}

```

### Async iteration, ordering and leaks

on iterates events, listeners run synchronously in order, and forgotten listeners are reported.

```js {cont=true}
const ticker = new EventEmitter();
setTimeout(() => { for (const n of [1, 2, 3]) ticker.emit("tick", n); ticker.emit("end"); }, 5);
const ac = new AbortController();
ticker.once("end", () => ac.abort());
const values = [];
try {
  for await (const [n] of on(ticker, "tick", { signal: ac.signal })) values.push(n);
} catch (error) {
  console.log("events.on as an async iterator saw:", values, "| ended by", error.name);
}

const sync = new EventEmitter();
const order = [];
sync.on("x", () => order.push("listener"));
order.push("before emit");
sync.emit("x");
order.push("after emit");
console.log("emit is synchronous:", order);

const leaky = new EventEmitter();
let warning;
process.once("warning", (w) => { warning = w.name; });
for (let i = 0; i < 11; i += 1) leaky.on("data", () => {});
await new Promise((resolve) => setTimeout(resolve, 5));
console.log("11 listeners on one event warn:", warning);
```

```text {filename="Output"}
listeners run in order, synchronously: [ 'first:1', 'second:1', 'first:2', 'second:2', 'done:2' ]
once removed itself: 0 | progress listeners: 2
emit('error') without a listener throws: nobody is listening
error handled: bad item -1
once() rejects when 'error' is emitted first: bad item -5
events.on as an async iterator saw: [ 1, 2, 3 ] | ended by AbortError
emit is synchronous: [ 'before emit', 'listener', 'after emit' ]
11 listeners on one event warn: MaxListenersExceededWarning
```

Read the results:
- Both `progress` listeners ran for each item, in the order of registration, and the `once` listener removed itself.
- `emit("error")` with no listener threw an exception, and with a listener it was handled.
- `once()` returns a promise for the **next** event, and rejects if `error` comes first. `on()` gives an **async iterator** of events, and ends when its signal aborts.
- The 11th listener on one event triggered `MaxListenersExceededWarning`, the usual sign of a listener leak.

{{< part "ops" "Emitters in real systems" >}}

- **Always handle `"error"`.** For every emitter that touches the outside world (sockets, streams, child processes), attach an `error` listener before you do anything else. An unhandled `error` event is a common cause of crashes.
- **Remove listeners you add to long-lived emitters.** A listener added on every request to a shared emitter (`process`, a database client, a global bus) is a **memory leak** and a performance problem. Use `once`, `off`, or an `AbortSignal` (`on(emitter, name, { signal })`).
- **Do not silence `MaxListenersExceededWarning`** with `setMaxListeners(0)` until you know why it appears. Raise the limit only for emitters that really have many subscribers.
- **Keep listeners short and non-throwing.** `emit` runs them synchronously. A throw in listener 1 means listeners 2 and 3 never run for that emit, and the exception reaches the emitter's caller. Catch inside listeners, or use `captureRejections: true` for async listeners.
- **Async listeners hide errors.** `emitter.on("x", async () => { throw ... })` produces an unhandled rejection. Use `new EventEmitter({ captureRejections: true })` (errors go to the `error` event), or wrap the listener body.
- **Emit after the caller can listen.** An emitter that emits in its constructor cannot be heard. Defer with `process.nextTick`, as `Job.run` does.
- **Document your events.** Name, arguments, and when they fire. For larger programs, a typed emitter (as in the TypeScript tutorial) catches mistakes at compile time.
- **Prefer a function or a promise for a single result.** Events suit repeated or optional notifications. A one-time answer is simpler as a returned promise.
- **Do not use an emitter as a message queue.** It has no persistence, no retries, no back-pressure and no delivery across processes. For that, use a real queue (a later tutorial).
- **Order is registration order.** Use `prependListener` for a listener that must run first, and avoid designs in which the order matters between unrelated listeners.

| Symptom | Likely cause | First action |
|---|---|---|
| `Unhandled 'error' event` crashes the process | No `error` listener | Attach one before starting work |
| `MaxListenersExceededWarning` | Listeners added repeatedly and not removed | Remove with `off` or a signal, find the loop |
| An event handler never runs | The event was emitted before `on` was called | Defer the emit, or attach first |
| Unhandled rejection from a listener | An `async` listener threw | Use `captureRejections`, or catch inside |

{{< part "impact" "What you can do now" >}}

- Build classes on `EventEmitter`, with events that callers can rely on.
- Handle `error` events, listener leaks and async listeners correctly.
- Wait for events with `once` and `on`, with cancellation.

{{< callout type="exercise" title="Exercise: A typed-by-convention message bus" >}}
Write `createBus()` returning an object with `subscribe(topic, handler)` (returns an **unsubscribe function**), `publish(topic, message)` (returns the number of handlers called) and `size(topic)`. A handler that **throws** must not stop the other handlers, and the error must be reported to an optional `onError(error, topic)` callback passed to `createBus`. Build it on `EventEmitter`, and test ordering, unsubscribe, error isolation and that unsubscribing twice is harmless.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";
import { EventEmitter } from "node:events";

function createBus({ onError = () => {} } = {}) {
  const emitter = new EventEmitter();
  emitter.setMaxListeners(0);                                   // many subscribers per topic are expected here
  return {
    subscribe(topic, handler) {
      const wrapped = (message) => {
        try { handler(message); } catch (error) { onError(error, topic); }
      };
      emitter.on(topic, wrapped);
      return () => { emitter.off(topic, wrapped); };
    },
    publish(topic, message) {
      const count = emitter.listenerCount(topic);
      emitter.emit(topic, message);
      return count;
    },
    size(topic) {
      return emitter.listenerCount(topic);
    },
  };
}

const errors = [];
const bus = createBus({ onError: (error, topic) => errors.push(`${topic}:${error.message}`) });
const log = [];
const offA = bus.subscribe("orders", (m) => log.push(`A${m}`));
bus.subscribe("orders", () => { throw new Error("handler failed"); });
bus.subscribe("orders", (m) => log.push(`C${m}`));
assert.equal(bus.publish("orders", 1), 3);
assert.deepEqual(log, ["A1", "C1"]);
assert.deepEqual(errors, ["orders:handler failed"]);
offA();
offA();
assert.equal(bus.size("orders"), 2);
assert.equal(bus.publish("orders", 2), 2);
assert.deepEqual(log, ["A1", "C1", "C2"]);
assert.equal(bus.publish("nobody", 0), 0);
console.log("the bus isolates failures and unsubscribes cleanly");
```

</details>

{{< quiz id="ee1" q="What happens when you emit an error event and no listener is attached?" options="emit throws the error, which may crash the process|The event is ignored|The event is queued" answer="0" explain="The error event is special: without a listener, EventEmitter throws the error argument." >}}

**Further reading**

- [Node.js documentation: Events](https://nodejs.org/api/events.html)
- [Node.js documentation: events.once and events.on](https://nodejs.org/api/events.html#eventsonceemitter-name-options)
- [Node.js documentation: Don't block the event loop](https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop)
