---
title: 'Mock object library'
description: 'Replace slow or unsafe parts of your code in tests with unittest.mock. Use Mock, patch, side_effect and assertions on calls.'
linkTitle: 'Mock object library'
weight: 5
---

{{< part "concept" "Why mocks" >}}

A test should not call a real payment service, send real e-mail, or wait for the clock. A **mock** is a stand-in object that records how it was used. With **patch**, you replace a real object for the length of one test.

Mocks isolate your code, make tests fast, and let you test error cases (like "the service is down").

{{< part "code" "Mock and patch" >}}

```python {output=auto}
from unittest.mock import Mock, patch

class PaymentError(Exception):
    pass

def charge(client, amount: int) -> str:
    try:
        return client.pay(amount)
    except ConnectionError as error:
        raise PaymentError("gateway unavailable") from error

client = Mock()
client.pay.return_value = "ok-123"
print(charge(client, 500))
client.pay.assert_called_once_with(500)

client.pay.side_effect = ConnectionError("down")
try:
    charge(client, 700)
except PaymentError as error:
    print("handled:", error)

import time
with patch("time.time", return_value=1000.0):
    print(time.time())
print(time.time() > 1000.0)
```

```text {filename="Output"}
ok-123
handled: gateway unavailable
1000.0
True
```

- `Mock()` accepts any attribute or call. `return_value` sets the result.
- `side_effect = SomeError(...)` makes the call raise. A list gives different results on each call.
- `assert_called_once_with(...)` checks how the mock was used.
- `patch("module.name")` replaces the name **while the block runs**, then restores it.

{{< part "ops" "Pitfalls and checks" >}}

- **Patch where the name is used**, not where it is defined. If `app.py` does `from time import time`, patch `app.time`.
- A bare `Mock` accepts typos: `client.pya(5)` passes silently. Use `Mock(spec=RealClass)` or `create_autospec` so wrong names and arguments fail.
- Do not mock everything. If a test only checks mocks, it proves nothing. Mock the **boundaries** (network, disk, clock), not your own logic.
- `patch.dict(os.environ, {"MODE": "test"})` changes environment variables safely.

```python {output=auto}
from unittest.mock import Mock

strict = Mock(spec=["pay"])
try:
    strict.refund(5)
except AttributeError as error:
    print("AttributeError:", error)
```

```text {filename="Output"}
AttributeError: Mock object has no attribute 'refund'
```

{{< part "impact" "What you can do now" >}}

- Replace network, disk and clock in tests.
- Test error paths with `side_effect`.
- Use `spec` to catch typos.

{{< quiz id="mk1" q="Where should you patch a name?" options="Where it is defined|Where it is used|In the standard library" answer="2" explain="Patch the name in the module that looks it up." >}}
