"""Preview conservative candidates for breaking a static import cycle."""
import difflib
from pathlib import PurePosixPath

import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider, ScopeProvider
from libcst.metadata.scope_provider import ImportAssignment

from analyzer import analyze


def cycle_previews(files, graph, groups):
    previews = []
    for group in groups:
        for path in group:
            if PurePosixPath(path).name == "__init__.py":
                continue
            candidates = {line for dest in graph.successors(path) if dest in group
                          for line, _ in graph[path][dest]["evidence"]}
            if not candidates:
                continue
            try:
                wrapper = MetadataWrapper(cst.parse_module(files[path]))
                positions = wrapper.resolve(PositionProvider)
                scopes = wrapper.resolve(ScopeProvider)
            except (ValueError, SyntaxError, cst.ParserSyntaxError, RecursionError):
                continue
            referenced = {a.node for scope in set(scopes.values()) for a in scope.assignments
                          if isinstance(a, ImportAssignment) and a.references}
            for index, stmt in enumerate(wrapper.module.body):
                if not isinstance(stmt, cst.SimpleStatementLine) or len(stmt.body) != 1:
                    continue
                node = stmt.body[0]
                if not isinstance(node, (cst.Import, cst.ImportFrom)) or node in referenced:
                    continue
                if not isinstance(node.names, (tuple, list)) or len(node.names) != 1:
                    continue
                line = positions[node].start.line
                if line not in candidates:
                    continue
                old = wrapper.module.code
                updated = wrapper.module.with_changes(body=(
                    *wrapper.module.body[:index], *wrapper.module.body[index + 1:],
                ))
                _, after = analyze({**files, path: updated.bytes})
                if any(set(other) >= set(group) for other in after):
                    continue
                diff = "".join(difflib.unified_diff(old.splitlines(keepends=True),
                                                     updated.code.splitlines(keepends=True),
                                                     path, path))
                previews.append(dict(path=path, line=line, diff=diff, remaining=after))
                if len(previews) == 12:
                    return previews
    return previews
