---
title: "Classes and Prototypes"
linkTitle: "Classes and Prototypes"
description: "Model behaviour with classes, private fields, getters, static members and inheritance, and understand the prototype chain that sits under the class syntax."
weight: 7
---

{{< part "concept" "Why classes, and what they really are" >}}

A **class** groups data with the functions that work on it. It is a good fit when you have many objects of one kind that each keep their own state and share behaviour, such as a `Money` value, an `HttpError` or a `Connection`.

Under the syntax, JavaScript has no class system like Java. It has **prototypes**: every object has a hidden link to another object, its **prototype**. When you read `object.method`, JavaScript looks in the object, then in its prototype, then in the prototype's prototype, until it reaches `null`. This is the **prototype chain**. The `class` keyword is a clean way to build such chains, and `extends` links one prototype to another.

A class can have:
- a **constructor** that sets up the new object,
- **methods** that live on the prototype and are shared,
- **private fields** with a `#` prefix, which only code inside the class can read,
- **getters and setters** that look like properties,
- **static** members that belong to the class itself (`Money.zero()`).

{{< part "code" "A class with private state, and the chain behind it" >}}

```js {output=auto}
class Money {
  #cents;                                   // private field: invisible outside the class

  constructor(cents, currency = "EUR") {
    if (!Number.isInteger(cents)) throw new TypeError("cents must be an integer");
    this.#cents = cents;
    this.currency = currency;
    Object.freeze(this);                    // instances cannot be changed from outside
  }

  static fromAmount(amount, currency) {
    return new Money(Math.round(amount * 100), currency);
  }

  get amount() {
    return this.#cents / 100;
  }

  plus(other) {
    if (other.currency !== this.currency) throw new Error("currency mismatch");
    return new Money(this.#cents + other.#cents, this.currency);
  }

  toString() {
    return `${this.amount.toFixed(2)} ${this.currency}`;
  }
}

const price = Money.fromAmount(19.99);
const total = price.plus(new Money(1));
console.log("string:", `${total}`, "| getter:", total.amount, "| private from outside:", total.cents, Object.keys(total));
try { eval("total.#cents"); } catch (error) { console.log("outside access to #cents:", error.name); }

class Shape {
  constructor(name) { this.name = name; }
  area() { return 0; }
  describe() { return `${this.name} with area ${this.area().toFixed(2)}`; }
}
class Circle extends Shape {
  constructor(radius) { super("circle"); this.radius = radius; }
  area() { return Math.PI * this.radius ** 2; }
}
class Square extends Shape {
  constructor(side) { super("square"); this.side = side; }
  area() { return this.side ** 2; }
}
const shapes = [new Circle(1), new Square(2)];
console.log("polymorphism:", shapes.map((shape) => shape.describe()));
console.log("instanceof:", shapes[0] instanceof Circle, shapes[0] instanceof Shape, shapes[0] instanceof Square);

const circle = shapes[0];
console.log("the chain:", Object.getPrototypeOf(circle) === Circle.prototype, Object.getPrototypeOf(Circle.prototype) === Shape.prototype, Object.getPrototypeOf(Shape.prototype) === Object.prototype);
console.log("methods are shared, fields are per instance:", circle.area === new Circle(5).area, Object.hasOwn(circle, "area"), Object.hasOwn(circle, "radius"));
console.log("typeof class:", typeof Circle);

class Broken { constructor() { this.handler = this.handle; } handle() { return this?.name; } }
const { handle } = new Broken();
console.log("a detached method loses this:", handle());
```

```text {filename="Output"}
string: 20.00 EUR | getter: 20 | private from outside: undefined [ 'currency' ]
outside access to #cents: SyntaxError
polymorphism: [ 'circle with area 3.14', 'square with area 4.00' ]
instanceof: true true false
the chain: true true true
methods are shared, fields are per instance: true false true
typeof class: function
a detached method loses this: undefined
```

Read the results:
- `#cents` is truly private. Code outside cannot read it, and even `Object.keys` does not list it.
- `Circle` and `Square` both replace `area`. The loop calls `describe` once, and the right `area` runs. This is **polymorphism**.
- Methods exist once, on the prototype, and are shared by all instances. Fields such as `radius` belong to each instance.
- A class is a function (`typeof Circle` is `"function"`).

{{< part "ops" "Using classes well" >}}

- **Prefer composition to deep inheritance.** A chain of four classes is hard to follow. Give an object the helper it needs as a field, instead of inheriting from it.
- **Use classes for state plus behaviour.** For plain data, use an object. For a function with no state, use a function. Not everything needs a class.
- **Make value objects immutable** (`Object.freeze`, no setters, methods that return new objects) so that they can be shared safely.
- **Use `#private` instead of an underscore convention.** `_name` is only a hint, and any code can still read it.
- **Detached methods lose `this`.** Passing `object.method` as a callback calls it without its object. Use an arrow function wrapper, `.bind(object)` or an arrow-function class field.
- **Extend `Error` for your own errors,** and set `name`. Call `super()` before you use `this` in a subclass constructor.
- **Never put per-request state in a static field or a singleton.** It is shared by all requests, which causes data leaks and race conditions.
- **Do not modify built-in prototypes** (`Array.prototype.last = ...`). It breaks other code and libraries.
- **Check `instanceof` across packages carefully.** Two copies of the same library produce two different classes, and `instanceof` fails between them. Compare a `code` or `name` property for errors that cross package boundaries.

| Symptom | Likely cause | First action |
|---|---|---|
| `Must call super constructor before accessing 'this'` | `this` used before `super()` | Call `super(...)` first |
| `this` is `undefined` inside a callback | Method passed without its object | Wrap in an arrow function or bind |
| `TypeError: Class constructor X cannot be invoked without 'new'` | Called a class like a function | Use `new X()` |
| `SyntaxError: Private field '#x' must be declared in an enclosing class` | Access to `#x` from outside | Expose a getter or method |

{{< part "impact" "What you can do now" >}}

- Write classes with private fields, getters, static methods and inheritance.
- Explain the prototype chain that runs under classes, and how methods are shared.
- Choose between a class, an object and a function, and avoid shared mutable state.

{{< callout type="exercise" title="Exercise: A stack with private storage" >}}
Write a class `Stack` with a private array field `#items`. It needs `push(value)` (returns the new size), `pop()` (returns the last value, or throws `RangeError("stack is empty")`), `peek()` (returns the last value or `undefined`), a getter `size`, and a static method `Stack.from(iterable)`. The items must not be reachable from outside, and `[...stack]` must give the items from the top to the bottom (implement `[Symbol.iterator]`).
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```js {check=true}
import assert from "node:assert/strict";

class Stack {
  #items = [];

  static from(iterable) {
    const stack = new Stack();
    for (const value of iterable) stack.push(value);
    return stack;
  }

  push(value) {
    this.#items.push(value);
    return this.#items.length;
  }

  pop() {
    if (this.#items.length === 0) throw new RangeError("stack is empty");
    return this.#items.pop();
  }

  peek() {
    return this.#items.at(-1);
  }

  get size() {
    return this.#items.length;
  }

  *[Symbol.iterator]() {
    for (let i = this.#items.length - 1; i >= 0; i -= 1) yield this.#items[i];
  }
}

const stack = Stack.from([1, 2, 3]);
assert.equal(stack.size, 3);
assert.equal(stack.peek(), 3);
assert.deepEqual([...stack], [3, 2, 1]);
assert.equal(stack.pop(), 3);
assert.equal(stack.push(9), 3);
assert.equal(stack.items, undefined);
const empty = new Stack();
assert.equal(empty.peek(), undefined);
assert.throws(() => empty.pop(), { name: "RangeError", message: "stack is empty" });
console.log([...stack]);
```

</details>

{{< quiz id="cls1" q="What does the # prefix in a class field name do?" options="Makes the field private to the class|Makes the field static|Marks the field as a constant" answer="0" explain="A #name field can be read only by code inside the class body, unlike an underscore name, which is only a convention." >}}

**Further reading**

- [MDN: Classes](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Classes)
- [MDN: Inheritance and the prototype chain](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Inheritance_and_the_prototype_chain)
- [MDN: Private elements](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Classes/Private_elements)
