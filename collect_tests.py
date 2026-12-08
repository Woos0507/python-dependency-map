"""Run a trusted unittest suite and export test-to-line evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import unittest

from coverage import Coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.project.resolve()
    sys.path.insert(0, str(root))
    coverage = Coverage(source=[str(root)], config_file=False, data_file=None)
    coverage.start()
    try:
        suite = unittest.defaultTestLoader.discover(str(root))

        class Results(unittest.TextTestResult):
            def startTest(self, test):
                coverage.switch_context(test.id())
                super().startTest(test)

            def stopTest(self, test):
                coverage.switch_context("")
                super().stopTest(test)

        result = unittest.TextTestRunner(resultclass=Results).run(suite)
    finally:
        coverage.stop()
    if not result.wasSuccessful() or not result.testsRun:
        raise SystemExit("성공한 테스트 실행 기록이 필요합니다.")
    data = coverage.get_data()
    files = {}
    for name in sorted(data.measured_files()):
        path = Path(name)
        if not path.is_relative_to(root):
            continue
        contexts = {line: sorted(set(names) - {""})
                    for line, names in data.contexts_by_lineno(name).items()}
        files[path.relative_to(root).as_posix()] = {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "lines": {line: names for line, names in contexts.items() if names},
        }
    args.output.write_text(json.dumps(files, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
