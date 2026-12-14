---
title: 'Abstract Base Classes'
description: 'Define abstract base classes with abc. Force subclasses to implement methods, share common code, and choose between ABC and Protocol.'
linkTitle: 'Abstract Base Classes'
weight: 8
---

{{< part "concept" "Why abstract base classes" >}}

An **abstract base class** (ABC) defines a **contract**: "every class of this kind must have these methods". If a subclass forgets one, Python raises an error when you try to create an object, not later in the middle of a request. This is useful for plug-in systems, payment providers, storage backends.

{{< part "code" "A contract for payment providers" >}}

```python {output=auto}
from abc import ABC, abstractmethod

class PaymentProvider(ABC):
    @abstractmethod
    def charge(self, cents: int) -> str: ...

    def describe(self) -> str:
        return f"{type(self).__name__} provider"

class Stripe(PaymentProvider):
    def charge(self, cents: int) -> str:
        return f"stripe charged {cents}"

class Broken(PaymentProvider):
    pass

provider = Stripe()
print(provider.charge(500), "|", provider.describe())
print(isinstance(provider, PaymentProvider))

try:
    Broken()
except TypeError as error:
    print("TypeError:", error)
```

```text {filename="Output"}
stripe charged 500 | Stripe provider
True
TypeError: Can't instantiate abstract class Broken without an implementation for abstract method 'charge'
```

- A class that inherits from `ABC` and has an `@abstractmethod` **cannot be created** until subclasses implement all abstract methods.
- The base class can also contain normal methods that subclasses share.
- `isinstance(obj, PaymentProvider)` works for the contract.

{{< part "ops" "Pitfalls and checks" >}}

- The check happens at **object creation**, not at class definition.
- Abstract methods can have a body. A subclass may call it with `super()`.
- Prefer **`typing.Protocol`** when you only need "has these methods" with no inheritance. Use an ABC when you want shared code or runtime checks.
- Do not build deep ABC hierarchies. One small contract is easier to understand.
- `abc.ABC.register(OtherClass)` marks an unrelated class as a virtual subclass, but it does not check the methods.

| Need | Use |
|---|---|
| Shared code plus required methods | ABC |
| Describe shape for type checkers | `Protocol` |
| Just data | `@dataclass` |

{{< part "impact" "What you can do now" >}}

- Create contracts with `ABC` and `@abstractmethod`.
- Get early errors for missing methods.
- Choose between ABC and Protocol.

{{< quiz id="abc1" q="When does Python raise TypeError for a missing abstract method?" options="When you create the object|When you define the class|When you call the method" answer="1" explain="The error happens at instantiation." >}}
