#!/usr/bin/env python3
"""Run a test command against hand-written mutants and report which ones the tests catch.

A mutant is one small, deliberate bug: replace one exact snippet in one file.
For each mutant this script:
  1. backs up the file,
  2. applies the replacement,
  3. runs the test command,
  4. restores the original file (always, even on Ctrl-C or a crash).

Python mutants that fail to compile are INVALID and excluded from the score.
For the remaining mutants, the test command decides the outcome:
  non-zero -> KILLED   (a test failed: good, the tests caught the bug)
  zero     -> SURVIVED (every test passed with a bug in the code: a gap)
  timeout  -> TIMEOUT  (detected, but a hang is not a real assertion)

KILLED and TIMEOUT both count as detected in the mutation score.

Usage:
  python mutate.py --mutants mutants.json --cmd "python -m pytest -q -x" [--cwd DIR]
  python mutate.py --restore [--cwd DIR]      # recover after a hard crash

Add --fail-under PERCENT to use the score as a CI gate: the script then
exits non-zero when the mutation score is below PERCENT, when any mutant
is invalid, or when no mutant was scored. Without it, a completed run
always exits 0.

mutants.json is a list of objects:
  {"id": "M1", "file": "src/pricing.py", "find": "subtotal >= 50",
   "replace": "subtotal > 50", "why": "free-shipping boundary off by one"}
"find" must occur exactly once in the file; paths are relative to --cwd
and must stay inside it.
Add "equivalent": true to a mutant you have shown cannot change behaviour;
if it survives it is reported but left out of the score.
Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BACKUP_DIR = ".tests-that-bite-backup"


def read_text(path: Path) -> str:
    # newline="" keeps CRLF/LF exactly as on disk, so restoring is byte-identical.
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path: Path, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def run_cmd(cmd: str, cwd: Path, timeout: float) -> tuple[str, int | None, float, str]:
    """Return (status, exit_code, seconds, tail_of_output)."""
    env = dict(os.environ)
    # Stale bytecode can hide a mutant that keeps the file size the same.
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    start = time.monotonic()
    options = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
               if os.name == "nt" else {"start_new_session": True})
    # A descendant can inherit a pipe and keep communicate() blocked after its
    # shell is killed. A file also preserves partial output without that wait.
    with tempfile.TemporaryFile() as output:
        proc = subprocess.Popen(
            cmd, shell=True, cwd=cwd, env=env,
            stdout=output, stderr=subprocess.STDOUT, **options,
        )
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            stop_process_tree(proc)
            status, code = "timeout", None
        except BaseException:
            # Stop tests before the caller restores a mutated source file.
            stop_process_tree(proc)
            raise
        else:
            status = "pass" if proc.returncode == 0 else "fail"
            code = proc.returncode
        output.seek(0)
        text = output.read().decode("utf-8", errors="replace")
    tail = "\n".join(text.strip().splitlines()[-15:])
    return status, code, time.monotonic() - start, tail


def stop_process_tree(proc: subprocess.Popen) -> None:
    """Stop the command and its descendants, then reap the command's shell."""
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
            )
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass  # The group has already exited.
    finally:
        # taskkill may fail, or the shell may exit during cleanup.
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=5)


def refresh_mtime(target: Path) -> None:
    # A restored source must be newer than build output from the mutant.
    # Leave the access time copied from the backup alone.
    os.utime(target, ns=(target.stat().st_atime_ns, time.time_ns()))


def restore_all(cwd: Path) -> int:
    backup_root = cwd / BACKUP_DIR
    if not backup_root.exists():
        print("Nothing to restore.")
        return 0
    count = 0
    for saved in backup_root.rglob("*"):
        if saved.is_file():
            target = cwd / saved.relative_to(backup_root)
            shutil.copy2(saved, target)
            refresh_mtime(target)
            print(f"restored {target}")
            count += 1
    shutil.rmtree(backup_root)
    print(f"Restored {count} file(s).")
    return 0


def load_mutants(path: Path) -> list[dict]:
    data = json.loads(read_text(path))
    if not isinstance(data, list):
        sys.exit("mutants file must be a JSON list")
    for i, m in enumerate(data):
        for key in ("file", "find", "replace"):
            if key not in m:
                sys.exit(f"mutant #{i + 1} is missing '{key}'")
        m.setdefault("id", f"M{i + 1}")
        m.setdefault("why", "")
    return data


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mutants", help="path to mutants.json")
    ap.add_argument("--cmd", help="test command; must exit 0 when tests pass")
    ap.add_argument("--cwd", default=".", help="directory to run in; mutant paths are relative to it")
    ap.add_argument("--timeout", type=float, default=0, help="seconds per run (default: 5x baseline, min 30)")
    ap.add_argument("--json", dest="json_out", help="also write results to this JSON file")
    ap.add_argument("--restore", action="store_true", help="restore files left mutated by a crashed run")
    ap.add_argument("--fail-under", type=float, metavar="PERCENT",
                    help="exit non-zero if the mutation score is below PERCENT, "
                         "if any mutant is invalid, or if no mutant was scored")
    args = ap.parse_args()
    if args.fail_under is not None and not 0 <= args.fail_under <= 100:
        ap.error("--fail-under must be between 0 and 100")

    cwd = Path(args.cwd).resolve()
    if args.restore:
        return restore_all(cwd)
    if not args.mutants or not args.cmd:
        ap.error("--mutants and --cmd are required")

    backup_root = cwd / BACKUP_DIR
    if backup_root.exists():
        sys.exit(f"{backup_root} exists: a previous run may have left a file mutated. "
                 f"Run with --restore first.")

    mutants = load_mutants(Path(args.mutants))

    print(f"Baseline: {args.cmd}")
    status, code, secs, tail = run_cmd(args.cmd, cwd, timeout=max(args.timeout, 600))
    if status != "pass":
        print(tail)
        sys.exit("Baseline failed: the tests must pass on the unmodified code first.")
    timeout = args.timeout or max(30.0, secs * 5)
    print(f"Baseline passed in {secs:.1f}s. Running {len(mutants)} mutant(s), timeout {timeout:.0f}s each.\n")

    results = []
    try:
        for m in mutants:
            target = Path(os.path.normpath(cwd / m["file"]))
            row = {"id": m["id"], "file": m["file"], "why": m["why"]}
            try:
                rel = target.relative_to(cwd)
            except ValueError:
                # Its backup would land outside BACKUP_DIR and could overwrite another file.
                row.update(outcome="INVALID", detail="file is outside --cwd")
                results.append(row)
                continue
            if not target.is_file():
                row.update(outcome="INVALID", detail="file not found")
                results.append(row)
                continue
            original = read_text(target)
            find, replace = m["find"], m["replace"]
            # A multi-line "find" written with \n should still match a CRLF file
            # (e.g. a repo checked out on Windows with core.autocrlf=true).
            if "\r\n" in original and "\n" in find and "\r\n" not in find:
                find, replace = find.replace("\n", "\r\n"), replace.replace("\n", "\r\n")
            hits = original.count(find)
            if hits != 1:
                row.update(outcome="INVALID", detail=f"'find' occurs {hits} times, need exactly 1")
                results.append(row)
                continue

            mutated = original.replace(find, replace, 1)
            if target.suffix == ".py":
                try:
                    compile(mutated.encode("utf-8"), str(target), "exec", dont_inherit=True)
                except SyntaxError as exc:
                    row.update(outcome="INVALID", detail=f"{target.name}:{exc.lineno}: {exc.msg}")
                    results.append(row)
                    continue

            saved = backup_root / rel
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, saved)
            try:
                write_text(target, mutated)
                status, code, secs, tail = run_cmd(args.cmd, cwd, timeout)
            finally:
                shutil.copy2(saved, target)
                refresh_mtime(target)
                saved.unlink()

            if status == "fail":
                row.update(outcome="KILLED", detail=f"exit {code}")
            elif status == "timeout":
                row.update(outcome="TIMEOUT", detail="timeout (hang, not an assertion)",
                           timeout_seconds=timeout)
            elif m.get("equivalent"):
                row.update(outcome="EQUIVALENT", detail="survived, but marked as behaviour-identical")
            else:
                row.update(outcome="SURVIVED", detail="all tests passed with this bug")
            row["seconds"] = round(secs, 2)
            results.append(row)
            print(f"  {row['id']:<5} {row['outcome']:<9} {m['file']}  {m['why']}")
    finally:
        if backup_root.exists():
            shutil.rmtree(backup_root, ignore_errors=True)

    valid = [r for r in results if r["outcome"] in ("KILLED", "TIMEOUT", "SURVIVED")]
    killed = [r for r in valid if r["outcome"] == "KILLED"]
    timed_out = [r for r in valid if r["outcome"] == "TIMEOUT"]
    survived = [r for r in valid if r["outcome"] == "SURVIVED"]
    equivalent = [r for r in results if r["outcome"] == "EQUIVALENT"]
    invalid = [r for r in results if r["outcome"] == "INVALID"]

    print()
    if valid:
        detected = len(killed) + len(timed_out)
        print(f"Mutation score: {detected}/{len(valid)} detected ({100 * detected / len(valid):.0f}%)")
    if timed_out:
        print("\nTimed out (hangs, not failed assertions):")
        for r in timed_out:
            print(f"  {r['id']}: {r['seconds']:.2f}s elapsed, "
                  f"limit {r['timeout_seconds']:g}s; {r['why'] or r['file']}")
    if survived:
        print("\nSurvivors (bugs your tests did not notice):")
        for r in survived:
            print(f"  {r['id']}: {r['why'] or r['file']}")
    if equivalent:
        print("\nEquivalent mutants (not scored; no test can tell them apart):")
        for r in equivalent:
            print(f"  {r['id']}: {r['why'] or r['file']}")
    if invalid:
        print("\nInvalid mutants (fix and rerun):")
        for r in invalid:
            print(f"  {r['id']}: {r['detail']}")

    if args.json_out:
        Path(args.json_out).write_text(json.dumps({
            "command": args.cmd,
            "killed": len(killed), "survived": len(survived),
            "timeout": len(timed_out),
            "equivalent": len(equivalent), "invalid": len(invalid),
            "results": results,
        }, indent=2), encoding="utf-8")

    if args.fail_under is not None:
        problems = []
        if invalid:
            problems.append(f"{len(invalid)} invalid mutant(s)")
        if not valid:
            problems.append("no mutants were scored")
        elif 100 * len(killed) / len(valid) < args.fail_under:
            problems.append(f"mutation score {100 * len(killed) / len(valid):.0f}% "
                            f"is below --fail-under {args.fail_under:g}%")
        if problems:
            print("\nFAIL: " + "; ".join(problems) + ".")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
