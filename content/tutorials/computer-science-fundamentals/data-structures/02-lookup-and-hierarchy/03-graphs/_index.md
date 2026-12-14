---
title: "Graphs"
linkTitle: "Graphs"
description: "Learn how graphs model networks of things, how to store them with adjacency lists, and how breadth-first and depth-first search explore them."
weight: 3
---

{{< part "concept" "Why graphs" >}}

A **graph** is a set of **nodes** (also called vertices) connected by **edges**. It models anything with connections: roads between cities, friends in a social network, services that call each other, links between web pages.

- In a **directed** graph, an edge has a direction (`A → B` does not mean `B → A`). In an **undirected** graph, it does not.
- Edges can have a **weight**, such as a distance or a cost.
- A tree is a graph with no cycles. A general graph can have **cycles**.

Common questions: *Can I get from A to B? What is the shortest path? Are there loops?*

Nodes are connected by edges, and breadth-first search visits them level by level.

```mermaid
flowchart LR
  A["A (start)"] --- B["B"]
  A --- C["C"]
  B --- D["D"]
  C --- D
  D --- E["E"]
```

{{< part "code" "Store a graph and search it" >}}

The simplest storage for most programs is an **adjacency list**: a dict from each node to its neighbors.

```python {output=auto}
from collections import deque

graph = {
    "A": ["B", "C"],
    "B": ["D"],
    "C": ["D", "E"],
    "D": ["F"],
    "E": ["F"],
    "F": [],
}

def bfs(start: str) -> list[str]:
    """Breadth-first: visit nodes level by level, nearest first."""
    seen = {start}
    order = []
    queue = deque([start])
    while queue:
        node = queue.popleft()
        order.append(node)
        for neighbor in graph[node]:
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return order

def dfs(node: str, seen: set[str] | None = None) -> list[str]:
    """Depth-first: follow one path to its end, then go back."""
    seen = set() if seen is None else seen
    seen.add(node)
    order = [node]
    for neighbor in graph[node]:
        if neighbor not in seen:
            order += dfs(neighbor, seen)
    return order

print("BFS:", bfs("A"))
print("DFS:", dfs("A"))
```

```text {filename="Output"}
BFS: ['A', 'B', 'C', 'D', 'E', 'F']
DFS: ['A', 'B', 'D', 'F', 'C', 'E']
```

- **BFS** uses a **queue**. It finds the **fewest-edges** path in an unweighted graph.
- **DFS** uses recursion (a stack). It is good for "is there a path?", finding cycles and ordering tasks.
- Both visit each node and edge once: `O(nodes + edges)`.

{{< part "ops" "Real-world behavior" >}}

- **Always remember visited nodes.** In a graph with cycles, a search without a `seen` set runs forever.
- **Adjacency list vs matrix:** a list uses memory for the edges that exist. A matrix uses `n × n` cells. Use a list for sparse graphs (most real graphs).
- **Weighted shortest paths** need Dijkstra's algorithm (with a heap), not plain BFS.
- Very deep graphs make recursive DFS hit the recursion limit. Use an explicit stack.

```python {output=auto}
cyclic = {"X": ["Y"], "Y": ["Z"], "Z": ["X"]}

def has_path(graph, start, goal) -> bool:
    seen, stack = set(), [start]
    while stack:
        node = stack.pop()
        if node == goal:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(graph[node])
    return False

print(has_path(cyclic, "X", "Z"))
print(has_path({"A": ["B"], "B": []}, "B", "A"))
```

```text {filename="Output"}
True
False
```

| Symptom | Likely cause | First action |
|---|---|---|
| The search never ends | No visited set in a graph with cycles | Add a `seen` set |
| Memory use is huge | Adjacency matrix for a sparse graph | Use an adjacency list |
| BFS gives a wrong "shortest" path | Edges have different weights | Use Dijkstra |

{{< part "impact" "What you can do now" >}}

- Model a connected problem as nodes and edges, and store it as an adjacency list.
- Run BFS and DFS and say when to use each.
- Avoid infinite loops with a visited set.

{{< callout type="exercise" title="Exercise: Find the shortest path" >}}
Write `shortest_path(graph, start, goal)` for an adjacency-list graph. Return the list of nodes from `start` to `goal` with the **fewest edges**, or `None` if there is no path. Use BFS, and remember the previous node of each visited node.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```python {check=true}
from collections import deque

def shortest_path(graph, start, goal):
    previous = {start: None}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == goal:
            path = []
            while node is not None:
                path.append(node)
                node = previous[node]
            return path[::-1]
        for neighbor in graph.get(node, []):
            if neighbor not in previous:
                previous[neighbor] = node
                queue.append(neighbor)
    return None

graph = {"A": ["B", "C"], "B": ["D"], "C": ["D", "E"], "D": ["F"], "E": ["F"], "F": []}
assert shortest_path(graph, "A", "F") in (["A", "B", "D", "F"], ["A", "C", "D", "F"], ["A", "C", "E", "F"])
assert len(shortest_path(graph, "A", "F")) == 4
assert shortest_path(graph, "A", "A") == ["A"]
assert shortest_path(graph, "F", "A") is None
```

</details>

{{< quiz id="gr1" q="Which structure does breadth-first search use?" options="A queue|A stack|A sorted list" answer="1" explain="BFS takes the oldest discovered node first, so it uses a queue." >}}

**Further reading**

- [Wikipedia: Breadth-first search](https://en.wikipedia.org/wiki/Breadth-first_search)
- [Wikipedia: Depth-first search](https://en.wikipedia.org/wiki/Depth-first_search)
- [Python Library: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque)
