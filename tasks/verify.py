#!/usr/bin/env python3
"""Deterministic verifier for benchmark tasks T0..T5."""

import os
import subprocess
import sys
from pathlib import Path

ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True, timeout=60)


def diff_files(repo):
    r = run(["git", "status", "--porcelain"], repo)
    return [line[3:].strip() for line in r.stdout.splitlines() if line.strip()]


def unittest_ok(repo):
    r = run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], repo)
    return r.returncode == 0, (r.stdout + r.stderr)[-400:]


def py_eval(repo, code):
    r = run([sys.executable, "-c", code], repo)
    return r.returncode == 0, (r.stdout + r.stderr)[-400:]


def verify(task, repo, stdout_path):
    repo = Path(repo)
    out = Path(stdout_path).read_text(encoding="utf-8", errors="ignore") if stdout_path else ""
    changed = diff_files(repo)
    tests_ok, tests_log = unittest_ok(repo)

    if task == "T0":
        ok = "OK" in out and not changed
        return ok, f"stdout_has_OK={'OK' in out}; changed={changed}"

    if task == "T1":
        ok = "parse_args" in out and "format_result" in out and not changed
        return ok, f"keywords={'parse_args' in out and 'format_result' in out}; changed={changed}"

    if task == "T2":
        ok, log = py_eval(repo, "from mathkit.calc import divide\n"
                                "try:\n divide(1,0)\n raise SystemExit(1)\n"
                                "except ValueError as e:\n assert str(e)=='division by zero'\n")
        scope_ok = all(f in changed for f in ["mathkit/calc.py"]) and len(changed) <= 1
        return ok and tests_ok and scope_ok, f"hidden={ok}; tests={tests_ok}; changed={changed}; {log} {tests_log}"

    if task == "T3":
        files = ["mathkit/calc.py", "mathkit/__init__.py", "tests/test_calc.py"]
        has_new = all("DECIMAL_PLACES" in (repo / f).read_text() for f in files if (repo / f).exists())
        has_old = any("PRECISION" in (repo / f).read_text() for f in files if (repo / f).exists())
        ok = has_new and not has_old and tests_ok
        return ok, f"renamed_all={has_new}; leftover_old={has_old}; tests={tests_ok}; changed={changed}; {tests_log}"

    if task == "T4":
        ok, log = py_eval(repo, "from mathkit.calc import average\nassert average([])==0.0\nassert average([1,2,3])==2.0\n")
        scope_ok = "mathkit/calc.py" in changed and len(changed) <= 1
        return ok and tests_ok and scope_ok, f"hidden={ok}; tests={tests_ok}; changed={changed}; {log} {tests_log}"

    if task == "T5":
        ok, log = py_eval(repo, "from mathkit import median\nassert median([])==0.0\nassert median([3,1,2])==2\nassert median([1,2,3,4])==2.5\n")
        return ok and tests_ok, f"hidden={ok}; tests={tests_ok}; changed={changed}; {log} {tests_log}"

    if task in ("T6", "T7", "T8"):
        from verify_engineering import verify_eng
        return verify_eng(task, repo, changed, tests_ok, tests_log)

    return False, "unknown task"


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: verify.py TASK REPO [STDOUT_FILE]")
        sys.exit(2)
    ok, detail = verify(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    print(("PASS" if ok else "FAIL") + " | " + detail)
    sys.exit(0 if ok else 1)
