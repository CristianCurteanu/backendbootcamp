---
title: "Generics"
linkTitle: "Generics"
description: "Write reusable, type-safe functions and classes with generics, constrain them with extends and keyof, and use the built-in utility types to derive new types."
weight: 4
---

{{< part "concept" "Why generics" >}}

You write a function `first(list)` that returns the first item. In JavaScript it works for every list. In TypeScript, what is its type? If you write `(list: any[]) => any`, you lose all type information: the caller gets `any` back. If you write one version for numbers and one for strings, you repeat code.

A **generic** solves this with a **type parameter**: `function first<T>(list: T[]): T | undefined`. `T` stands for "whatever type the caller uses". If you call it with `string[]`, the result is `string | undefined`. The compiler **infers** `T` from the arguments, so callers rarely write it.

Generics are how libraries describe themselves: `Promise<T>`, `Array<T>`, `Map<K, V>`. You will write them for repositories, caches, result types and utilities. You can **constrain** a parameter with `extends` (`T extends { id: number }`) and relate two parameters with `keyof` (`K extends keyof T`).

TypeScript includes **utility types** that build new types from existing ones: `Partial<T>` (all fields optional), `Required<T>`, `Pick<T, K>`, `Omit<T, K>`, `Record<K, V>`, `Readonly<T>`, `ReturnType<F>`, `Awaited<T>`.

{{< part "code" "Generic functions, classes and utility types" >}}

```ts {tsc=ok output=auto}
function first<T>(items: readonly T[]): T | undefined {
  return items[0];
}
const n = first([10, 20]);                  // T is number
const s = first(["a", "b"]);                // T is string
console.log(n?.toFixed(1), s?.toUpperCase(), first([]));

function pluck<T, K extends keyof T>(items: T[], key: K): T[K][] {
  return items.map((item) => item[key]);
}
const users = [{ id: 1, name: "Ada" }, { id: 2, name: "Bo" }];
const names: string[] = pluck(users, "name");
console.log("pluck:", names, pluck(users, "id"));

interface HasId { id: number }
class Repository<T extends HasId> {
  readonly #items = new Map<number, T>();
  save(item: T): void { this.#items.set(item.id, item); }
  find(id: number): T | undefined { return this.#items.get(id); }
  all(): T[] { return [...this.#items.values()]; }
}
const repo = new Repository<{ id: number; name: string }>();
repo.save({ id: 1, name: "Ada" });
repo.save({ id: 2, name: "Bo" });
console.log("repository:", repo.find(2)?.name, repo.all().length);

interface User { id: number; name: string; email: string; passwordHash: string }
type PublicUser = Omit<User, "passwordHash">;
type UserPatch = Partial<Pick<User, "name" | "email">>;
type UserById = Record<number, PublicUser>;

const stored: User = { id: 1, name: "Ada", email: "ada@example.org", passwordHash: "x" };
function toPublic({ passwordHash, ...rest }: User): PublicUser {
  void passwordHash;
  return rest;
}
function applyPatch(user: User, patch: UserPatch): User {
  return { ...user, ...patch };
}
const byId: UserById = { 1: toPublic(stored) };
console.log("utility types:", byId[1], applyPatch(stored, { name: "Grace" }).name);

async function load(): Promise<{ ok: boolean }> { return { ok: true }; }
type Loaded = Awaited<ReturnType<typeof load>>;
const loaded: Loaded = await load();
console.log("derived from a function:", loaded);

function wrapResult<T>(compute: () => T): { ok: true; value: T } | { ok: false; error: unknown } {
  try { return { ok: true, value: compute() }; } catch (error) { return { ok: false, error }; }
}
const parsed = wrapResult(() => JSON.parse('{"a":1}') as { a: number });
console.log("generic wrapper:", parsed.ok ? parsed.value.a : "failed");
```

```text {filename="Output"}
10.0 A undefined
pluck: [ 'Ada', 'Bo' ] [ 1, 2 ]
repository: Bo 2
utility types: { id: 1, name: 'Ada', email: 'ada@example.org' } Grace
derived from a function: { ok: true }
generic wrapper: 1
```

The compiler keeps the types connected. These errors are from `tsc` 5.9 with `--strict`:

```ts {tsc=error norun=true}
function pluck<T, K extends keyof T>(items: T[], key: K): T[K][] {
  return items.map((item) => item[key]);
}
const users = [{ id: 1, name: "Ada" }];
pluck(users, "email");
const numbers: string[] = pluck(users, "id");
```

```text
error TS2345: Argument of type '"email"' is not assignable to parameter of type '"id" | "name"'.
error TS2322: Type 'number[]' is not assignable to type 'string[]'.
```

Read the results:
- `first` returned `number | undefined` for numbers and `string | undefined` for strings, from one definition.
- `pluck` linked the key to the object type. Only existing keys are allowed, and the result type follows the key (`name` gives `string[]`).
- `Omit`, `Pick` and `Partial` derived `PublicUser` and `UserPatch` from `User`. If a field is added to `User`, the derived types follow.

{{< part "ops" "Generics without over-engineering" >}}

- **Add a type parameter only when it connects types.** If the parameter appears once, you do not need it. `function log<T>(x: T): void` is just `(x: unknown) => void`.
- **Constrain parameters to what you use.** `T extends HasId` documents the requirement, and unlocks `item.id` in the body.
- **Derive types instead of repeating them.** `Omit`, `Pick`, `ReturnType`, `Awaited` and `typeof` keep types in sync with their source.
- **Do not build puzzle types.** Deeply nested conditional or mapped types are hard to read, slow the compiler and produce unreadable errors. A few explicit types are often better.
- **Use `Omit` to protect secrets in outputs,** but also build the real object explicitly. Types do not remove fields at run time. The `toPublic` function above removes the hash **in code**.
- **Default type parameters** (`<T = string>`) make a generic easier to use without arguments.
- **Make the inference work for the caller.** Callers should not need to write `<...>` in common cases. If they must, rethink the signature.
- **Generics are erased too.** You cannot do `new T()` or `typeof T` at run time. Pass a factory function or a constructor when you need one.
- **Use `readonly T[]` for parameters that you only read,** so that callers can pass both mutable and readonly arrays.

| Symptom | Likely cause | First action |
|---|---|---|
| Result is `unknown` or `any` | The generic could not be inferred | Add a type annotation or a constraint |
| `Type 'X' is not assignable to type 'T'` | Returning a concrete value for a generic type | Return something that is derived from the input |
| Slow type checking, huge error messages | Over-clever conditional types | Simplify with explicit types |
| Private fields removed from output at compile time only | `Omit` does not change the object | Remove the fields in code |

{{< part "impact" "What you can do now" >}}

- Write generic functions and classes with constraints, and use `keyof` to link keys and values.
- Derive types with the utility types instead of copying them.
- Recognise when a generic adds value and when it adds noise.

{{< callout type="exercise" title="Exercise: A typed event emitter" >}}
Write a generic class `TypedEmitter<Events extends Record<string, unknown>>` with `on<K extends keyof Events>(name: K, handler: (payload: Events[K]) => void): void` and `emit<K extends keyof Events>(name: K, payload: Events[K]): number` that calls all handlers for that name and returns how many it called. Prove with a `tsc=error` block that `emit("login", 5)` is rejected when the `login` payload is `{ user: string }`, and test the runtime behaviour.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```ts {tsc=error norun=true}
declare class TypedEmitter<E extends Record<string, unknown>> {
  on<K extends keyof E>(name: K, handler: (payload: E[K]) => void): void;
  emit<K extends keyof E>(name: K, payload: E[K]): number;
}
declare const emitter: TypedEmitter<{ login: { user: string } }>;
emitter.emit("login", 5);
emitter.emit("logout", { user: "ada" });
```

```ts {tsc=ok check=true}
import assert from "node:assert/strict";

class TypedEmitter<Events extends Record<string, unknown>> {
  readonly #handlers = new Map<keyof Events, Array<(payload: never) => void>>();

  on<K extends keyof Events>(name: K, handler: (payload: Events[K]) => void): void {
    const list = this.#handlers.get(name) ?? [];
    list.push(handler);
    this.#handlers.set(name, list);
  }

  emit<K extends keyof Events>(name: K, payload: Events[K]): number {
    const list = (this.#handlers.get(name) ?? []) as Array<(payload: Events[K]) => void>;
    for (const handler of list) handler(payload);
    return list.length;
  }
}

const emitter = new TypedEmitter<{ login: { user: string }; tick: number }>();
const seen: string[] = [];
emitter.on("login", (payload) => seen.push(payload.user));
emitter.on("login", (payload) => seen.push(payload.user.toUpperCase()));
emitter.on("tick", (n) => seen.push(String(n + 1)));

assert.equal(emitter.emit("login", { user: "ada" }), 2);
assert.equal(emitter.emit("tick", 1), 1);
assert.deepEqual(seen, ["ada", "ADA", "2"]);
console.log(seen);
```

</details>

{{< quiz id="gen1" q="What does K extends keyof T guarantee?" options="K must be an existing key of T|K must be a string|K must be optional" answer="0" explain="keyof T is the union of T's key names, so K can only be a key that actually exists on T." >}}

**Further reading**

- [TypeScript Handbook: Generics](https://www.typescriptlang.org/docs/handbook/2/generics.html)
- [TypeScript Handbook: Utility Types](https://www.typescriptlang.org/docs/handbook/utility-types.html)
- [TypeScript Handbook: Keyof and typeof](https://www.typescriptlang.org/docs/handbook/2/keyof-types.html)
