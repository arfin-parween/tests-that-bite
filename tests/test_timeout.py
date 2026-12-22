"""Exercise real subprocesses so a killed shell cannot hide a live test process."""

import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("mutate", ROOT / "scripts" / "mutate.py")
mutate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mutate)


def python_command(script):
    # Both cmd.exe and a POSIX shell accept a double-quoted executable path.
    return f'"{sys.executable}" {script}'


class TimeoutTests(unittest.TestCase):
    def test_timeout_stops_descendants_and_keeps_partial_output(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            (cwd / "child.py").write_text(
                "from pathlib import Path\n"
                "import time\n"
                "Path('started').touch()\n"
                "time.sleep(3)\n"
                "Path('escaped').touch()\n"
                "time.sleep(3)\n",
                encoding="utf-8",
            )
            (cwd / "parent.py").write_text(
                "import subprocess, sys\n"
                "child = subprocess.Popen([sys.executable, 'child.py'])\n"
                "print('before timeout', flush=True)\n"
                "child.wait()\n",
                encoding="utf-8",
            )
            start = time.monotonic()
            status, code, seconds, output = mutate.run_cmd(
                python_command("parent.py"), cwd, timeout=1
            )
            elapsed = time.monotonic() - start
            self.assertEqual(status, "timeout")
            self.assertIsNone(code)
            self.assertTrue((cwd / "started").exists(), "child never started")
            self.assertLess(elapsed, 4, "timeout waited for the child to finish")
            self.assertLess(seconds, 4)
            self.assertIn("before timeout", output)
            # Returning promptly alone is insufficient: the descendant must stop.
            time.sleep(max(0, 3.5 - elapsed))
            self.assertFalse((cwd / "escaped").exists(), "child survived the timeout")

    def test_normal_exit_status_and_output_tail_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            for exit_code, expected in ((0, "pass"), (7, "fail")):
                with self.subTest(exit_code=exit_code):
                    (cwd / "output.py").write_text(
                        f"import sys\nfor i in range(20): print(i)\nsys.exit({exit_code})\n",
                        encoding="utf-8",
                    )
                    status, code, _, output = mutate.run_cmd(
                        python_command("output.py"), cwd, timeout=5
                    )
                    self.assertEqual((status, code), (expected, exit_code))
                    self.assertEqual(output.splitlines(), [str(i) for i in range(5, 20)])

    def test_cli_restores_source_after_a_timed_out_mutant(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            for newline in (b"\n", b"\r\n"):
                with self.subTest(newline=newline):
                    source = b"import time\nDELAY = 0\ntime.sleep(DELAY)\n".replace(b"\n", newline)
                    (cwd / "subject.py").write_bytes(source)
                    (cwd / "mutants.json").write_text(json.dumps([
                        {"id": "hang", "file": "subject.py", "find": "DELAY = 0", "replace": "DELAY = 6"}
                    ]), encoding="utf-8")
                    start = time.monotonic()
                    result = subprocess.run(
                        [sys.executable, str(ROOT / "scripts" / "mutate.py"),
                         "--cwd", str(cwd), "--mutants", str(cwd / "mutants.json"),
                         "--cmd", python_command("subject.py"), "--timeout", "1",
                         "--json", str(cwd / "results.json")],
                        capture_output=True, text=True, timeout=15,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertLess(time.monotonic() - start, 4)
                    report = json.loads((cwd / "results.json").read_text(encoding="utf-8"))
                    self.assertEqual(report["results"][0]["outcome"], "TIMEOUT")
                    self.assertEqual(report["timeout"], 1)
                    self.assertEqual(report["killed"], 0)
                    self.assertEqual(report["results"][0]["timeout_seconds"], 1)
                    self.assertIn("1/1 detected (100%)", result.stdout)
                    self.assertIn("Timed out", result.stdout)
                    self.assertEqual(report["results"][0]["detail"], "timeout (hang, not an assertion)")
                    self.assertEqual((cwd / "subject.py").read_bytes(), source)
                    self.assertFalse((cwd / mutate.BACKUP_DIR).exists())

    def test_mixed_outcomes_keep_timeouts_in_score(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            source = cwd / "subject.py"
            source.write_text("value = 1\n", encoding="utf-8")
            mutants = cwd / "mutants.json"
            mutants.write_text(json.dumps([
                dict(id=name, file="subject.py", find="value = 1", replace="value = 2",
                     equivalent=name == "equivalent")
                for name in ("failed", "hang", "survivor", "equivalent")
            ] + [dict(id="invalid", file="missing.py", find="x", replace="y")]), encoding="utf-8")
            output = io.StringIO()
            with patch.object(sys, "argv", [
                "mutate.py", "--cwd", str(cwd), "--mutants", str(mutants),
                "--cmd", "synthetic", "--timeout", "2", "--json", str(cwd / "results.json"),
            ]), patch.object(mutate, "run_cmd", side_effect=[
                ("pass", 0, 0.1, ""), ("fail", 1, 0.2, ""),
                ("timeout", None, 2.1, ""), ("pass", 0, 0.2, ""), ("pass", 0, 0.2, ""),
            ]), redirect_stdout(output):
                self.assertEqual(mutate.main(), 0)
            report = json.loads((cwd / "results.json").read_text(encoding="utf-8"))
            self.assertEqual({key: report[key] for key in (
                "killed", "timeout", "survived", "equivalent", "invalid"
            )}, dict(killed=1, timeout=1, survived=1, equivalent=1, invalid=1))
            self.assertIn("2/3 detected (67%)", output.getvalue())
            self.assertIn("hang: 2.10s elapsed, limit 2s", output.getvalue())
            self.assertEqual(source.read_text(encoding="utf-8"), "value = 1\n")


if __name__ == "__main__":
    unittest.main()
