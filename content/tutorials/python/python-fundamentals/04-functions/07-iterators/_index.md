---
title: "Iterators and Iterables"
linkTitle: "Iterators and Iterables"
description: "Learn how the for loop really works: iterables, iterators, __iter__ and __next__, StopIteration, and how to write your own iterator class."
weight: 7
---

{{< part "concept" "What a for loop really does" >}}

A `for` loop works on any **iterable**: an object that can give you its items one at a time. Lists, strings, dictionaries, sets, files and `range` objects are all iterables.

Two terms matter:

- An **iterable** has an `__iter__()` method that returns an iterator. You get one with `iter(obj)`.
- An **iterator** has a `__next__()` method that returns the next item, and raises `StopIteration` when there are no more. You get the next item with `next(it)`.

A `for` loop calls `iter()` once, then calls `next()` again and again until `StopIteration`. The loop catches that exception for you.

Two facts help avoid bugs:
- An iterator is **used up**. After the last item, it stays empty. A list is an iterable that can give a **new** iterator every time, so you can loop over it many times.
- An iterator is **lazy**: it computes one item at a time, so it can represent a very long, or endless, sequence without storing it.

```mermaid
flowchart LR
  A["iterable (list, file, range)"] -- "iter()" --> B["iterator"]
  B -- "next()" --> C["item"]
  B -- "no more items" --> D["StopIteration ends the loop"]
```

{{< part "code" "From a manual loop to your own iterator" >}}

### The loop, written by hand

This is what Python does for `for item in items:`.

```python {output=auto}
items = ["a", "b", "c"]
iterator = iter(items)
print(type(items).__name__, type(iterator).__name__)

while True:
    try:
        item = next(iterator)
    except StopIteration:
        break
    print("got", item)

print(next(iterator, "empty"))        # a default avoids the exception
```

```text {filename="Output"}
list list_iterator
got a
got b
got c
empty
```

### Iterators are used up

An iterator returns each item once. Looping a second time gives nothing.

```python {output=auto}
numbers = iter([1, 2, 3])
print(sum(numbers), sum(numbers))      # the second sum sees an empty iterator

data = [1, 2, 3]
print(sum(data), sum(data))            # a list gives a fresh iterator each time
print(iter(data) is iter(data))
```

```text {filename="Output"}
6 0
6 6
False
```

### Write an iterator class

A class with `__iter__` (returning itself) and `__next__` is an iterator. This one counts down.

```python {output=auto}
class Countdown:
    """Yield start, start - 1, ... 1."""

    def __init__(self, start):
        self.current = start

    def __iter__(self):
        return self

    def __next__(self):
        if self.current <= 0:
            raise StopIteration
        value = self.current
        self.current -= 1
        return value

print(list(Countdown(4)))
for n in Countdown(2):
    print("tick", n)
```

```text {filename="Output"}
[4, 3, 2, 1]
tick 2
tick 1
```

### Separate the iterable from the iterator

If `__iter__` returns a **new** iterator each time, the object can be looped many times, like a list.

```python {output=auto}
class Playlist:
    def __init__(self, *songs):
        self.songs = list(songs)

    def __iter__(self):
        return iter(self.songs)         # a new iterator for each loop

playlist = Playlist("intro", "verse", "outro")
print(list(playlist), list(playlist))
print(", ".join(playlist), len(list(playlist)))
```

```text {filename="Output"}
['intro', 'verse', 'outro'] ['intro', 'verse', 'outro']
intro, verse, outro 3
```

### Built-in tools that consume iterators

`enumerate`, `zip`, `sorted`, `min`, `max`, `any`, `all` and `list` all accept any iterable.

```python {output=auto}
names = ["ann", "bob", "cy"]
scores = iter([90, 70, 85])
for index, (name, score) in enumerate(zip(names, scores), start=1):
    print(index, name, score)

print(any(n.startswith("b") for n in names), all(len(n) == 3 for n in names))
print(max(names, key=len), sorted(names, reverse=True))
```

```text {filename="Output"}
1 ann 90
2 bob 70
3 cy 85
True False
ann ['cy', 'bob', 'ann']
```

{{< part "ops" "Working safely with iterators" >}}

- **Do not reuse an exhausted iterator.** A second pass is empty and gives no error, so totals come out as 0. If you need two passes, build a list with `list(it)` or call the source again.
- **Do not change a list while you loop over it.** Removing items shifts positions, so some items are skipped. Loop over a copy (`for x in items[:]`) or build a new list.
- **Do not catch `StopIteration` inside generators or `__next__` by accident.** Let it end the loop. Since Python 3.7 a stray `StopIteration` inside a generator becomes a `RuntimeError`.
- **Use `next(it, default)`** when "no more items" is a normal case.
- **Beware of endless iterators.** `itertools.count()` and `cycle()` never end. `list()` on them fills memory, so limit them with `itertools.islice`.
- **Files are iterators.** `for line in file` reads one line at a time, so memory stays small. A file iterator is also used up when read.

| Symptom | Likely cause | First action |
|---|---|---|
| A sum or a loop gives 0 the second time | The iterator was already used up | Make a list, or create a new iterator |
| `TypeError: object is not iterable` | The class has no `__iter__` | Add `__iter__`, or loop over an attribute |
| `StopIteration` shown in a traceback | `next()` called on an empty iterator | Use `next(it, default)` |
| A loop never ends | An endless iterator such as `count()` | Add a stop condition or `islice` |

{{< part "impact" "What you can do now" >}}

- Explain the difference between an iterable and an iterator.
- Use `iter()` and `next()` by hand, with a default value.
- Write an iterator class, and an iterable that can be looped many times.
- Spot the bug of reusing a used-up iterator.

{{< callout type="exercise" title="Exercise: A range with a step" >}}
Write a class `FloatRange(start, stop, step)` that can be looped over many times and gives `start`, `start + step`, and so on while the value is less than `stop`. It must raise `ValueError` when `step` is zero or negative. Check that `list(FloatRange(0, 1, 0.25))` is `[0.0, 0.25, 0.5, 0.75]`, and that a second `list(...)` of the same object gives the same result.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
class FloatRange:
    def __init__(self, start, stop, step):
        if step <= 0:
            raise ValueError("step must be positive")
        self.start, self.stop, self.step = start, stop, step

    def __iter__(self):
        return _FloatRangeIterator(self.start, self.stop, self.step)

class _FloatRangeIterator:
    def __init__(self, start, stop, step):
        self.index = 0
        self.start, self.stop, self.step = start, stop, step

    def __iter__(self):
        return self

    def __next__(self):
        value = self.start + self.index * self.step
        if value >= self.stop:
            raise StopIteration
        self.index += 1
        return float(value)

r = FloatRange(0, 1, 0.25)
assert list(r) == [0.0, 0.25, 0.5, 0.75]
assert list(r) == [0.0, 0.25, 0.5, 0.75]
assert list(FloatRange(1, 1, 1)) == []
for bad in (0, -1):
    try:
        FloatRange(0, 1, bad)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")
```

</details>

{{< quiz id="it1" q="What does a for loop call to get the iterator from a list?" options="iter(list)|next(list)|len(list)" answer="0" explain="The loop calls iter() once to get an iterator, then calls next() on that iterator until StopIteration." >}}

{{< quiz id="it2" q="Why does sum(it) return 0 the second time for an iterator it?" options="The iterator was used up by the first sum|sum caches the first result|Iterators cannot hold numbers" answer="0" explain="An iterator gives each item once. After the first pass it is empty, and no error is raised." >}}

**Further reading**

- [Python Tutorial: Iterators](https://docs.python.org/3/tutorial/classes.html#iterators)
- [Python Library: Iterator types](https://docs.python.org/3/library/stdtypes.html#iterator-types)
- [Python Glossary: iterable](https://docs.python.org/3/glossary.html#term-iterable)
