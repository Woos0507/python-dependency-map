"""Extract explicit import edges among supplied modules without importing them."""
import ast
import io
import tokenize
from pathlib import PurePosixPath

import networkx as nx


def analyze(files):
    graph = nx.DiGraph()
    lookup = {}
    for path in sorted(files):
        parts = list(PurePosixPath(path).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        name = ".".join(parts)
        if name in lookup:
            raise ValueError(f"모듈 경로 중복: {path}, {lookup[name]}")
        lookup[name] = path
        graph.add_node(path, symbols=[], imports=[], error=None)

    for module, path in lookup.items():
        info = graph.nodes[path]
        try:
            blob = files[path]
            encoding, _ = tokenize.detect_encoding(io.BytesIO(blob).readline)
            source = blob.decode(encoding)
            tree = ast.parse(source, filename=path)
        except (SyntaxError, UnicodeError, ValueError, RecursionError) as exc:
            info["error"] = str(exc)
            continue
        package = module.split(".") if module else []
        if PurePosixPath(path).name != "__init__.py":
            package = package[:-1]
        lines = source.splitlines()
        for node in sorted(ast.walk(tree), key=lambda n: getattr(n, "lineno", 0)):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                info["symbols"].append((node.lineno, type(node).__name__, node.name))
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            statement = lines[node.lineno - 1].strip()
            info["imports"].append((node.lineno, statement))
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                if node.level and node.level > len(package):
                    continue
                prefix = package[:len(package) - node.level + 1] if node.level else []
                base = ".".join(prefix + ([node.module] if node.module else []))
                names = [base]
                names.extend(".".join(filter(None, (base, a.name))) for a in node.names)
            for target in sorted(set(names) & lookup.keys()):
                dest = lookup[target]
                if dest == path and isinstance(node, ast.ImportFrom) and not node.module and target == base:
                    continue
                if not graph.has_edge(path, dest):
                    graph.add_edge(path, dest, evidence=[])
                graph[path][dest]["evidence"].append((node.lineno, statement))
    groups = [sorted(c) for c in nx.strongly_connected_components(graph)
              if len(c) > 1 or any(graph.has_edge(n, n) for n in c)]
    return graph, sorted(groups)
