"""Add spacing and reduce edge crossings in dense dependency maps."""
from itertools import combinations
from math import ceil, sqrt
from random import Random

import networkx as nx


def _side(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _grid_score(coords, edges, crossing_pairs):
    lengths = sum((coords[u][0] - coords[v][0]) ** 2 + (coords[u][1] - coords[v][1]) ** 2
                  for u, v in edges)
    crossings = 0
    for u, v, s, t in crossing_pairs:
        a, b, c, d = coords[u], coords[v], coords[s], coords[t]
        if _side(a, b, c) * _side(a, b, d) < -1e-9 and _side(c, d, a) * _side(c, d, b) < -1e-9:
            crossings += 1
    return crossings * 2 + lengths


def automatic_positions(graph):
    seed = nx.spring_layout(graph, seed=17, iterations=100)
    if len(graph) < 8:
        return seed

    columns = ceil(sqrt(len(graph) * 1.15))
    rows = ceil(len(graph) / columns)
    ordered = sorted(graph, key=lambda n: (seed[n][0], n))
    slots = {}
    for col in range(columns):
        start = len(graph) * col // columns
        end = len(graph) * (col + 1) // columns
        members = sorted(ordered[start:end], key=lambda n: (seed[n][1], n))
        x = -.98 + 1.96 * col / (columns - 1)
        for row, name in enumerate(members):
            y = (row - (len(members) - 1) / 2) * 1.86 / (rows - 1)
            slots[name] = (x + .035 * (row % 2), y + .035 * (col % 2))

    # Reciprocal imports share a route for scoring purposes.
    edges = sorted({tuple(sorted((u, v))) for u, v in graph.edges if u != v})
    # shortcut: score crossings in small and medium maps, use edge lengths alone for large maps.
    crossing_pairs = [(u, v, s, t) for (u, v), (s, t) in combinations(edges, 2)
                      if len({u, v, s, t}) == 4] if len(edges) <= 110 else []
    score = _grid_score(slots, edges, crossing_pairs)
    random = Random(17)
    for _ in range(min(len(graph) * 15, 300)):
        a, b = random.sample(ordered, 2)
        slots[a], slots[b] = slots[b], slots[a]
        candidate = _grid_score(slots, edges, crossing_pairs)
        if candidate < score:
            score = candidate
        else:
            slots[a], slots[b] = slots[b], slots[a]
    return slots
