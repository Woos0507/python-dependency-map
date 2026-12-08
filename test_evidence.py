"""Match coverage records only to the source snapshot they measured."""
import ast
import hashlib
import json


def evidence(files, report):
    records = json.loads(report)
    if not isinstance(records, dict):
        raise ValueError("실행 기록의 최상위 형식은 객체여야 합니다.")
    matched = {}
    for name, blob in files.items():
        record = records.get(name)
        if not isinstance(record, dict) or record.get("sha256") != hashlib.sha256(blob).hexdigest():
            continue
        try:
            tree = ast.parse(blob)
        except (SyntaxError, ValueError, UnicodeError, RecursionError):
            continue
        lines = record.get("lines")
        if not isinstance(lines, dict) or any(
            not k.isascii() or not k.isdecimal() or len(k) > 7
            or not isinstance(v, list) or not all(isinstance(test, str) for test in v)
            for k, v in lines.items()
        ):
            raise ValueError("실행 기록의 줄 번호 또는 테스트 목록이 올바르지 않습니다.")
        functions = sorted((node.lineno, node.end_lineno, node.name) for node in ast.walk(tree)
                           if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))
        matched[name] = {"lines": lines, "functions": functions}
    return matched
