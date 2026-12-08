"""Build the same self-contained dependency workspace for the app and offline use."""
import json
from pathlib import Path

import networkx as nx
from plotly.offline import get_plotlyjs


LOGO = Path(__file__).with_name("logo.svg").read_text(encoding="utf-8").strip()


def workspace(graph, groups, title, initial=None, tests=None, previews=None, test_line=None):
    initial = initial if initial in graph else max(graph, key=graph.in_degree)
    # Fixed order and seed keep files stationary when the selection changes.
    positions = nx.spring_layout(graph, seed=17, iterations=100)
    paths = {n: {p: list(reversed(path)) for p, path in
                 nx.single_source_shortest_path(graph.reverse(copy=False), n).items() if p != n}
             for n in graph}
    data = dict(title=title, initial=initial, nodes=dict(graph.nodes(data=True)),
                positions={n: list(xy) for n, xy in positions.items()},
                edges=[dict(a=a, b=b, lines=e["evidence"]) for a,b,e in graph.edges(data=True)],
                witnesses=[nx.find_cycle(graph.subgraph(group)) for group in groups],
                impact={n: sorted(p) for n, p in paths.items()}, paths=paths, groups=groups, tests=tests or {}, previews=previews or [], testLine=test_line)
    template = Path(__file__).with_name("workspace.html").read_text(encoding="utf-8")
    return template.replace("__LOGO__", LOGO).replace("__PLOTLY__", get_plotlyjs()).replace("__PAYLOAD__", json.dumps(data, ensure_ascii=False).replace("<", r"\u003c"))
