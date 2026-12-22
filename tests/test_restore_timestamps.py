"""Restored sources must invalidate build output from a mutant."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "mutate.py"
BUILD = """\
from pathlib import Path
import sys

for name in ('a', 'b'):
    source = Path(name + '.src')
    output = Path(name + '.out')
    if not output.exists() or source.stat().st_mtime_ns > output.stat().st_mtime_ns:
        output.write_bytes(source.read_bytes())
sys.exit(0 if Path('a.out').read_bytes() == b'good\\r\\n' else 1)
"""
GOOD = b"good\r\n"
BAD = b"bad\r\n"


class RestoreTimestampTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cwd = Path(directory.name)
        (self.cwd / "build.py").write_text(BUILD, encoding="utf-8")
        self.old = int(time.time()) - 3600
        for name in ("a.src", "b.src"):
            source = self.cwd / name
            source.write_bytes(GOOD)
            os.utime(source, (self.old, self.old))

    def run_python(self, *args):
        return subprocess.run(
            [sys.executable, *map(str, args)], cwd=self.cwd,
            capture_output=True, text=True, timeout=15,
        )

    def assert_build_passes(self):
        build = self.run_python("build.py")
        self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
        self.assertEqual((self.cwd / "a.out").read_bytes(), GOOD)

    def test_restoring_a_mutant_invalidates_build_before_next_mutant(self):
        (self.cwd / "mutants.json").write_text(json.dumps([
            {"id": name, "file": f"{name}.src", "find": "good", "replace": "bad"}
            for name in ("a", "b")
        ]), encoding="utf-8")
        result = self.run_python(
            SCRIPT, "--mutants", "mutants.json", "--cmd", f'"{sys.executable}" build.py',
            "--json", "report.json",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads((self.cwd / "report.json").read_text(encoding="utf-8"))
        self.assertEqual([row["outcome"] for row in report["results"]], ["KILLED", "SURVIVED"])
        self.assertEqual((self.cwd / "a.src").read_bytes(), GOOD)
        self.assertEqual((self.cwd / "b.src").read_bytes(), GOOD)
        self.assert_build_passes()
        self.assertEqual((self.cwd / "b.out").read_bytes(), GOOD)

    def test_crash_recovery_invalidates_stale_build_output(self):
        backup = self.cwd / ".tests-that-bite-backup"
        backup.mkdir()
        saved = backup / "a.src"
        saved.write_bytes(GOOD)
        os.utime(saved, (self.old, self.old))
        (self.cwd / "a.src").write_bytes(BAD)
        stale = self.cwd / "a.out"
        stale.write_bytes(BAD)
        # The mutant output is older than recovery, but newer than the backup.
        prior = self.old + 60
        os.utime(stale, (prior, prior))

        result = self.run_python(SCRIPT, "--restore")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.cwd / "a.src").read_bytes(), GOOD)
        self.assertFalse(backup.exists())
        self.assert_build_passes()
