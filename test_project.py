import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest
from analyzer import analyze
from cycle_preview import cycle_previews
from test_evidence import evidence

ROOT = Path(__file__).parent

class Checks(unittest.TestCase):
    def test_cycle_and_real_failure(self):
        files = {p.name:p.read_bytes() for p in (ROOT/"example").glob("*.py")}
        graph, groups = analyze(files)
        self.assertEqual(set(graph.edges), {("main.py","report.py"),("report.py","stats.py"),
                                             ("report.py","labels.py"),("stats.py","report.py")})
        self.assertEqual(groups, [["report.py","stats.py"]])
        self.assertEqual(graph["stats.py"]["report.py"]["evidence"][0][0], 1)
        with tempfile.TemporaryDirectory() as temp:
            for name, blob in files.items():
                Path(temp,name).write_bytes(blob)
            def run():
                return subprocess.run([sys.executable,"main.py"],cwd=temp,capture_output=True,text=True)
            self.assertIn("ImportError", run().stderr)
            files["stats.py"] = files["stats.py"].split(b"\n",1)[1]
            Path(temp,"stats.py").write_bytes(files["stats.py"])
            self.assertEqual(analyze(files)[1], [])
            self.assertEqual(run().stdout.strip(), "평균: 2.0")

    def test_package_and_partial_results(self):
        g, cycles = analyze({"pkg/a.py":b"from . import b as helper\nasync def go(): pass",
                             "pkg/b.py":b"import pkg.a as a", "bad.py":b"def !",
                             "outside.py":b'import os\ntext="import pkg.a"'})
        self.assertEqual(cycles,[["pkg/a.py","pkg/b.py"]])
        self.assertEqual(len(g.edges),2)
        self.assertTrue(g.nodes["bad.py"]["error"])
        self.assertIn((2,"AsyncFunctionDef","go"),g.nodes["pkg/a.py"]["symbols"])

    @unittest.skipUnless(sys.version_info[:2] == (3, 13), "CPython 3.13 기준표")
    def test_real_json_package(self):
        root = Path(json.__file__).parent
        g, groups = analyze({f"json/{p.name}": p.read_bytes() for p in root.glob("*.py")})
        expected = {("__init__", "decoder"), ("__init__", "encoder"), ("decoder", "__init__"),
                    ("decoder", "scanner"), ("tool", "__init__")}
        self.assertEqual(set(g.edges), {(f"json/{a}.py",f"json/{b}.py") for a,b in expected})
        self.assertTrue(groups)
        self.assertEqual(json.loads("[1]"), [1])

    def test_version_matched_test_evidence(self):
        source = b"def run(): return 1\n"
        report = json.dumps({"sample.py": {"sha256": hashlib.sha256(source).hexdigest(),
                                          "lines": {"1": ["test_sample.test_run"]}}})
        self.assertEqual(evidence({"sample.py": source}, report)["sample.py"]["lines"]["1"],
                         ["test_sample.test_run"])
        self.assertEqual(evidence({"sample.py": source + b"# changed"}, report), {})

    def test_cycle_preview_keeps_referenced_imports(self):
        files = {"a.py": b"from b import b\n\ndef a(): return b()\n",
                 "b.py": b"from a import a\n\ndef b(): return 1\n"}
        graph, groups = analyze(files)
        previews = cycle_previews(files, graph, groups)
        self.assertEqual([(p["path"], p["line"]) for p in previews], [("b.py", 1)])
        self.assertEqual(previews[0]["remaining"], [])
        self.assertIn("-from a import a", previews[0]["diff"])

    def test_ui(self):
        app = AppTest.from_file(str(ROOT/"app.py")).run(timeout=30)
        self.assertFalse(app.exception)
        def payload():
            html = app.get("iframe")[0].proto.srcdoc
            return json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>', html).group(1))

        self.assertEqual(app.radio[0].value, "파일 선택")
        self.assertEqual(len(app.get("iframe")), 0)
        app.radio[0].set_value("순환 예제").run()
        self.assertEqual(payload()["groups"], [["report.py", "stats.py"]])
        self.assertEqual(len(payload()["witnesses"][0]), 2)
        app.radio[0].set_value("수정 예제").run()
        self.assertFalse(app.exception)
        self.assertEqual(payload()["groups"], [])
        app.radio[0].set_value("파일 선택").run()
        self.assertEqual(len(app.get("iframe")), 0)

if __name__ == "__main__":
    unittest.main()
