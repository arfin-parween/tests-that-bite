"""Regression tests for mutate.py's restore path and run preconditions."""

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("mutate", ROOT / "scripts" / "mutate.py")
mutate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mutate)


class MutatePreconditionTests(unittest.TestCase):
    def test_restore_after_an_interrupted_run(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            original = b"value = 1\r\n"
            target = cwd / "subject.py"
            target.write_bytes(b"value = 2\r\n")
            backup_root = cwd / mutate.BACKUP_DIR
            backup_root.mkdir()
            (backup_root / "subject.py").write_bytes(original)

            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "mutate.py"),
                 "--cwd", str(cwd), "--restore"],
                capture_output=True, text=True, timeout=10,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(target.read_bytes(), original)
            self.assertIn("Restored 1 file(s).", result.stdout)
            self.assertFalse(backup_root.exists())

    def test_find_must_match_exactly_once(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            source = cwd / "subject.py"
            source.write_text("value = 1\nvalue = 1\n", encoding="utf-8")
            mutants = cwd / "mutants.json"
            mutants.write_text(json.dumps([
                {"id": "zero", "file": "subject.py", "find": "missing", "replace": "x"},
                {"id": "many", "file": "subject.py", "find": "value = 1", "replace": "value = 2"},
            ]), encoding="utf-8")
            output = io.StringIO()
            with patch.object(sys, "argv", [
                "mutate.py", "--cwd", str(cwd), "--mutants", str(mutants),
                "--cmd", "synthetic", "--json", str(cwd / "results.json"),
            ]), patch.object(mutate, "run_cmd", return_value=("pass", 0, 0.01, "")) as run, \
                    contextlib.redirect_stdout(output):
                self.assertEqual(mutate.main(), 0)

            report = json.loads((cwd / "results.json").read_text(encoding="utf-8"))
            self.assertEqual(run.call_count, 1, "only the baseline should run")
            self.assertEqual(report["invalid"], 2)
            self.assertEqual(report["killed"], 0)
            details = {row["id"]: row["detail"] for row in report["results"]}
            self.assertEqual(details["zero"], "'find' occurs 0 times, need exactly 1")
            self.assertEqual(details["many"], "'find' occurs 2 times, need exactly 1")
            self.assertEqual(source.read_text(encoding="utf-8"), "value = 1\nvalue = 1\n")
            self.assertFalse((cwd / mutate.BACKUP_DIR).exists())

    def test_failing_baseline_stops_before_mutating(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            source = cwd / "subject.py"
            source.write_text("value = 1\n", encoding="utf-8")
            mutants = cwd / "mutants.json"
            mutants.write_text(json.dumps([
                {"id": "m1", "file": "subject.py", "find": "value = 1", "replace": "value = 2"},
            ]), encoding="utf-8")
            output = io.StringIO()
            with patch.object(sys, "argv", [
                "mutate.py", "--cwd", str(cwd), "--mutants", str(mutants), "--cmd", "synthetic",
            ]), patch.object(mutate, "run_cmd", return_value=("fail", 1, 0.01, "baseline broke")) as run, \
                    contextlib.redirect_stdout(output):
                with self.assertRaises(SystemExit) as raised:
                    mutate.main()

            self.assertIn("Baseline failed", str(raised.exception.code))
            self.assertEqual(run.call_count, 1, "no mutant may run after a failing baseline")
            self.assertIn("baseline broke", output.getvalue())
            self.assertEqual(source.read_text(encoding="utf-8"), "value = 1\n")
            self.assertFalse((cwd / mutate.BACKUP_DIR).exists())

    def test_existing_backup_folder_refuses_to_start(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            source = cwd / "subject.py"
            source.write_text("value = 1\n", encoding="utf-8")
            backup_root = cwd / mutate.BACKUP_DIR
            backup_root.mkdir()
            sentinel = backup_root / "subject.py"
            sentinel.write_text("previous backup\n", encoding="utf-8")
            mutants = cwd / "mutants.json"
            mutants.write_text(json.dumps([
                {"id": "m1", "file": "subject.py", "find": "value = 1", "replace": "value = 2"},
            ]), encoding="utf-8")
            with patch.object(sys, "argv", [
                "mutate.py", "--cwd", str(cwd), "--mutants", str(mutants), "--cmd", "synthetic",
            ]), patch.object(mutate, "run_cmd") as run:
                with self.assertRaises(SystemExit) as raised:
                    mutate.main()

            self.assertIn("Run with --restore first.", str(raised.exception.code))
            run.assert_not_called()
            self.assertEqual(source.read_text(encoding="utf-8"), "value = 1\n")
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "previous backup\n")


if __name__ == "__main__":
    unittest.main()
