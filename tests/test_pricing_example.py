"""End-to-end check for the documented pricing example scores."""

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "pricing"
HAS_PYTEST = importlib.util.find_spec("pytest") is not None


@unittest.skipUnless(HAS_PYTEST, "pytest is not installed")
class PricingExampleScoreTests(unittest.TestCase):
    def test_pricing_example_scores_one_of_eight_then_eight_of_eight(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory) / "pricing"
            shutil.copytree(
                EXAMPLE, work, ignore=shutil.ignore_patterns(".pytest_cache", "__pycache__")
            )
            original = (work / "pricing.py").read_bytes()

            for tests_dir, killed, survived in (
                ("tests_before", 1, 7),
                ("tests_after", 8, 0),
            ):
                with self.subTest(tests_dir=tests_dir):
                    report = work / f"report-{tests_dir}.json"
                    result = subprocess.run(
                        [
                            sys.executable,
                            str(ROOT / "scripts" / "mutate.py"),
                            "--mutants",
                            "mutants.json",
                            "--cmd",
                            f'"{sys.executable}" -m pytest -q -x {tests_dir}',
                            "--json",
                            str(report),
                        ],
                        cwd=work,
                        capture_output=True,
                        text=True,
                        timeout=120,
                    )

                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(f"Mutation score: {killed}/8 detected", result.stdout)
                    data = json.loads(report.read_text(encoding="utf-8"))
                    self.assertEqual(
                        (data["killed"], data["survived"], data["equivalent"], data["invalid"]),
                        (killed, survived, 1, 0),
                    )
                    self.assertEqual((work / "pricing.py").read_bytes(), original)
                    self.assertFalse((work / ".tests-that-bite-backup").exists())


if __name__ == "__main__":
    unittest.main()
