import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class MutationScoreTest(unittest.TestCase):
    def test_invalid_python_is_not_scored_as_a_kill(self):
        self.check_score(b"")

    def test_python_with_utf8_bom_is_scored(self):
        self.check_score(b"\xef\xbb\xbf")

    def check_score(self, prefix):
        script = Path(__file__).resolve().parents[1] / "scripts" / "mutate.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "example.py"
            original = prefix + b"x = 1\nassert x > 0\n"
            source.write_bytes(original)
            mutants = [
                {"id": name, "file": source.name, "find": "x = 1", "replace": replacement}
                for name, replacement in [
                    ("syntax", "x = = 1"), ("caught", "x = 0"), ("missed", "x = 2")
                ]
            ]
            (root / "mutants.json").write_text(json.dumps(mutants), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(script), "--mutants", "mutants.json",
                 "--cmd", f'"{sys.executable}" example.py', "--json", "report.json"],
                cwd=root, capture_output=True, text=True, check=True,
            )
            report = json.loads((root / "report.json").read_text(encoding="utf-8"))
            self.assertEqual([r["outcome"] for r in report["results"]],
                             ["INVALID", "KILLED", "SURVIVED"])
            self.assertIn("Mutation score: 1/2 detected", result.stdout)
            self.assertEqual(source.read_bytes(), original)
