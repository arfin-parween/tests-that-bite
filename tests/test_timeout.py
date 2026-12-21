"""Exercise real subprocesses so a killed shell cannot hide a live test process."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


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
                    self.assertEqual(report["results"][0]["outcome"], "KILLED")
                    self.assertEqual(report["results"][0]["detail"], "timeout (hang, not an assertion)")
                    self.assertEqual((cwd / "subject.py").read_bytes(), source)
                    self.assertFalse((cwd / mutate.BACKUP_DIR).exists())


if __name__ == "__main__":
    unittest.main()
