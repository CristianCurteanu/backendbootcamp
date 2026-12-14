---
title: "Concurrency Patterns"
linkTitle: "Concurrency Patterns"
description: "Limit concurrent work, retry failures with backoff and jitter, and combine these patterns safely so a service stays fast without overloading its dependencies."
weight: 4
---

{{< part "concept" "Why unlimited concurrency is a bug" >}}

The easiest way to speed up work on a list is `Promise.all(list.map(work))`. It starts everything at once. With ten items that is fine. With ten thousand, you open ten thousand connections, exhaust file descriptors and memory, trip the rate limits of the service you call, and make everything slower, or fail.

Backend code needs three patterns:
1. **Bounded concurrency.** Run at most *N* tasks at the same time, and start the next when one finishes. A **worker pool** does it.
2. **Retry with backoff.** Calls to other systems fail for short moments. Retry **temporary** failures, wait longer after each attempt (**exponential backoff**), and add a random amount (**jitter**) so that many clients do not retry at the same instant. Do not retry errors that cannot improve, such as a validation error.
3. **Timeouts.** Every wait for another system needs an upper limit.

Together they protect your service **and** the services behind it. A system that retries without limits during an outage creates a **retry storm** that makes recovery impossible.

Promise.all starts work together and fails fast, allSettled waits for everything, and race takes the first to settle.

```mermaid
flowchart LR
  S["Start three promises"] --> A["Promise.all: all values, or the first rejection"]
  S --> B["Promise.allSettled: every outcome"]
  S --> C["Promise.race: the first to settle"]
```

{{< part "code" "A worker pool and a retry helper" >}}

```js {output=auto}
import { setTimeout as sleep } from "node:timers/promises";

async function mapLimit(items, limit, worker) {
  const results = new Array(items.length);
  let next = 0;
  async function lane() {
    while (next < items.length) {
      const index = next++;                       // claiming the index is synchronous, so no two lanes share one
      results[index] = await worker(items[index], index);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, lane));
  return results;
}

let active = 0;
let peak = 0;
const task = async (n) => {
  active += 1;
  peak = Math.max(peak, active);
  await sleep(5);
  active -= 1;
  return n * n;
};
const squares = await mapLimit([1, 2, 3, 4, 5, 6, 7, 8], 3, task);
console.log("results keep their order:", squares, "| never more than 3 at once:", peak);

async function retry(operation, { attempts = 4, baseMs = 10, shouldRetry = () => true, sleepFn = sleep } = {}) {
  for (let attempt = 1; ; attempt += 1) {
    try {
      return await operation(attempt);
    } catch (error) {
      if (attempt >= attempts || !shouldRetry(error)) throw error;
      const delay = Math.random() * baseMs * 2 ** (attempt - 1);   // exponential backoff with full jitter
      await sleepFn(delay);
    }
  }
}

const temporary = Object.assign(new Error("service unavailable"), { temporary: true });
console.log("succeeds on the 3rd try:", await retry(async (attempt) => {
  if (attempt < 3) throw temporary;
  return `ok after ${attempt} attempts`;
}, { shouldRetry: (error) => error.temporary }));

let tries = 0;
try {
  await retry(async () => { tries += 1; throw new TypeError("bug, not temporary"); }, { shouldRetry: (error) => error.temporary });
} catch (error) {
  console.log("a permanent error is not retried:", error.message, "| tries:", tries);
}

const delays = [];
await retry(async (attempt) => { if (attempt < 4) throw temporary; }, { baseMs: 100, sleepFn: async (ms) => { delays.push(ms); } });
console.log("delay ceilings double each time:", [100, 200, 400].map((cap, i) => delays[i] <= cap), "| jitter keeps them random");
```

```text {filename="Output"}
results keep their order: [
   1,  4,  9, 16,
  25, 36, 49, 64
] | never more than 3 at once: 3
succeeds on the 3rd try: ok after 3 attempts
a permanent error is not retried: bug, not temporary | tries: 1
delay ceilings double each time: [ true, true, true ] | jitter keeps them random
```

Read the results:
- Eight tasks ran with at most three active at a time, and the results stayed in input order.
- The retry helper retried only errors marked as temporary, and a bug (`TypeError`) failed at once after one try.
- The maximum delay doubles with each attempt, and the actual delay is a random number below it.

{{< part "ops" "Protecting your service and its neighbours" >}}

- **Choose the limit from the target.** A database pool of 10 connections means a limit of at most 10. An external API with a rate limit of 50 per second needs a smaller limit or a rate limiter. Start low and measure.
- **Retry only what is safe.** Retrying a `GET` is safe. Retrying a payment `POST` can charge twice, unless the operation is **idempotent** (it has an idempotency key, so repeating it has no extra effect).
- **Cap the total.** Limit the number of attempts **and** the total time. A request that retries for ten minutes is worse than a clear failure.
- **Respect `Retry-After`.** When a server tells you when to return, wait at least that long.
- **Always add jitter.** Without it, a thousand clients that failed together retry together, over and over.
- **Use a circuit breaker for repeated failure.** After many failures, stop calling the service for a while and fail fast, so it can recover. Libraries such as `opossum` implement this.
- **Apply backpressure.** If work arrives faster than you can process it, queue it with a **bounded** queue, and reject or slow down the producer. An unbounded queue is a memory leak that waits for a traffic spike.
- **Make workers independent.** In `mapLimit`, one failure rejects the whole call and leaves other lanes running. Decide whether you want that, or use `allSettled` semantics and collect errors.
- **Measure concurrency.** Expose gauges for in-flight work, queue length, retries and timeouts in your metrics.

| Symptom | Likely cause | First action |
|---|---|---|
| `EMFILE: too many open files` | Unbounded parallel file or socket use | Limit concurrency |
| `429 Too Many Requests` from an API | Calls arrive faster than the limit | Lower the limit, honour `Retry-After` |
| Outage lasts longer after the service recovers | Retry storm without jitter and limits | Add backoff, jitter and a circuit breaker |
| Duplicate side effects after a retry | The operation is not idempotent | Add an idempotency key |

{{< part "impact" "What you can do now" >}}

- Run work with a fixed maximum concurrency, keeping results in order.
- Write a retry helper with backoff and jitter that retries only temporary errors.
- Explain how retry storms, queues and idempotency affect a whole system.

{{< callout type="exercise" title="Exercise: Retry with a total time budget" >}}
Write `retryWithin(operation, { budgetMs, delayMs })` that calls `operation()` until it succeeds, waiting `delayMs` between failures, and stops when the **total elapsed time** would exceed `budgetMs` before the next attempt. When it gives up, it rejects with an `Error` whose message is `gave up after <n> attempts` and whose `cause` is the last error. Test with a fake clock: pass an injectable `now()` and `sleep(ms)` in the options so the test does not really wait.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

async function retryWithin(operation, { budgetMs, delayMs, now = Date.now, sleep }) {
  const start = now();
  let attempts = 0;
  for (;;) {
    attempts += 1;
    try {
      return await operation();
    } catch (error) {
      if (now() - start + delayMs > budgetMs) {
        throw new Error(`gave up after ${attempts} attempts`, { cause: error });
      }
      await sleep(delayMs);
    }
  }
}

let clock = 0;
const fake = { now: () => clock, sleep: async (ms) => { clock += ms; } };

let calls = 0;
const flaky = async () => { calls += 1; if (calls < 3) throw new Error(`fail ${calls}`); return "ok"; };
assert.equal(await retryWithin(flaky, { budgetMs: 1000, delayMs: 100, ...fake }), "ok");
assert.equal(clock, 200);

clock = 0;
const alwaysFails = async () => { throw new Error("still down"); };
await assert.rejects(retryWithin(alwaysFails, { budgetMs: 250, delayMs: 100, ...fake }), (error) => {
  assert.equal(error.message, "gave up after 3 attempts");
  assert.equal(error.cause.message, "still down");
  return true;
});
console.log("virtual time used:", clock, "ms");
```

</details>

{{< quiz id="conc1" q="Why add jitter to retry delays?" options="So many clients do not retry at the same instant|To make retries faster|To avoid using timers" answer="0" explain="Without randomness, clients that failed together retry together, which keeps overloading the recovering service." >}}

**Further reading**

- [Node.js documentation: Don't block the event loop](https://nodejs.org/en/learn/asynchronous-work/dont-block-the-event-loop)
- [Google SRE book: Handling overload](https://sre.google/sre-book/handling-overload/)
- [AWS Architecture Blog: Exponential backoff and jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/)
