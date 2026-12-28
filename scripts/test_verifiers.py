#!/usr/bin/env python3
"""Offline self-test for benchmark verifiers (positive reference fixes, negative cases)."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def prep(task):
    td = tempfile.mkdtemp(prefix=f"hl-verify-{task}-")
    work = Path(td) / "work"
    shutil.copytree(ROOT / "fixtures" / "repo", work, ignore=shutil.ignore_patterns(".git"))
    overlay = ROOT / "fixtures" / "tasks" / task
    if overlay.is_dir():
        shutil.copytree(overlay, work, dirs_exist_ok=True)
    for cmd in (["git", "init", "-q"], ["git", "config", "user.email", "b@l"],
                ["git", "config", "user.name", "b"], ["git", "add", "-A"],
                ["git", "commit", "-q", "-m", "base"]):
        subprocess.run(cmd, cwd=work, check=True)
    return work


def verify(task, work):
    out = work.parent / "stdout.txt"
    out.write_text("parse_args format_result\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "tasks" / "verify.py"), task, str(work), str(out)],
                       cwd=ROOT, capture_output=True, text=True, env=ENV)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def rep(path, old, new):
    s = path.read_text(encoding="utf-8")
    assert old in s, f"missing {old!r} in {path}"
    path.write_text(s.replace(old, new), encoding="utf-8")


def run():
    failures = []

    def expect(label, task, work, want):
        got, detail = verify(task, work)
        status = "ok" if got == want else "FAIL"
        print(f"[{status}] {label}: expected={'PASS' if want else 'FAIL'} got={'PASS' if got else 'FAIL'}")
        if got != want:
            failures.append(f"{label}: {detail}")
        shutil.rmtree(work.parent, ignore_errors=True)

    # Negative cases on untouched baselines
    for t in ("T2", "T3", "T6", "T7", "T8"):
        expect(f"{t} baseline rejected", t, prep(t), False)

    # T2 reference fix
    w = prep("T2")
    p = w / "mathkit" / "calc.py"
    p.write_text(p.read_text(encoding="utf-8").replace("return a / b", 'if b == 0:\n        raise ValueError("division by zero")\n    return a / b'), encoding="utf-8")
    expect("T2 reference fix accepted", "T2", w, True)

    # T6 global rename + negative string leftover / out-of-scope edit
    w = prep("T6")
    for f in list((w / "shopkit").glob("*.py")) + list((w / "tests").glob("*.py")):
        f.write_text(f.read_text(encoding="utf-8").replace("compute_shipping_fee", "shipping_fee"), encoding="utf-8")
    expect("T6 reference rename accepted", "T6", w, True)

    w = prep("T6")
    rep(w / "shopkit" / "shipping.py", "compute_shipping_fee", "shipping_fee")
    rep(w / "shopkit" / "orders.py", "compute_shipping_fee", "shipping_fee")
    rep(w / "shopkit" / "audit.py", "compute_shipping_fee", "shipping_fee")
    rep(w / "shopkit" / "reports.py", "compute_shipping_fee", "shipping_fee")
    rep(w / "tests" / "test_shopkit.py", "compute_shipping_fee", "shipping_fee")
    expect("T6 leftover getattr string rejected", "T6", w, False)

    # T7 reference fix + partial fix / test modification rejected
    def fix_t7(w):
        rep(w / "shopkit" / "orders.py", "tax = tax_amount(order, sub)", "tax = tax_amount(order, after_discount)")
        rep(w / "shopkit" / "orders.py", "compute_shipping_fee(order, shipping_method, sub)",
            "compute_shipping_fee(order, shipping_method, after_discount)")
        rep(w / "shopkit" / "discounts.py", "return round(value, 2)", "return round(min(value, sub), 2)")

    w = prep("T7")
    fix_t7(w)
    expect("T7 reference fix accepted", "T7", w, True)

    w = prep("T7")
    rep(w / "shopkit" / "orders.py", "tax = tax_amount(order, sub)", "tax = tax_amount(order, after_discount)")
    expect("T7 partial fix rejected", "T7", w, False)

    w = prep("T7")
    fix_t7(w)
    (w / "tests" / "test_shopkit.py").write_text("# edited\n" + (w / "tests" / "test_shopkit.py").read_text(encoding="utf-8"), encoding="utf-8")
    expect("T7 out-of-scope test edit rejected", "T7", w, False)

    # T8 reference feature + partial rejected
    def add_refunded(w):
        rep(w / "shopkit" / "models.py", '"shipped", "cancelled")', '"shipped", "cancelled", "refunded")')
        rep(w / "shopkit" / "orders.py", '"paid": ("shipped", "cancelled"),', '"paid": ("shipped", "cancelled", "refunded"),')
        rep(w / "shopkit" / "orders.py", '    "cancelled": (),\n}', '    "cancelled": (),\n    "refunded": (),\n}')
        rep(w / "shopkit" / "validators.py", '"cancelled": 3}', '"cancelled": 3, "refunded": 4}')
        rep(w / "shopkit" / "reports.py", '"cancelled": 0}', '"cancelled": 0, "refunded": 0}')
        rep(w / "shopkit" / "cli.py", '"cancelled": "CANCELLED",', '"cancelled": "CANCELLED",\n    "refunded": "REFUNDED",')

    w = prep("T8")
    add_refunded(w)
    expect("T8 reference feature accepted", "T8", w, True)

    w = prep("T8")
    rep(w / "shopkit" / "models.py", '"shipped", "cancelled")', '"shipped", "cancelled", "refunded")')
    expect("T8 partial status-only edit rejected", "T8", w, False)

    if failures:
        print("\n".join(failures), file=sys.stderr)
        sys.exit(1)
    print("all verifier self-tests passed")


if __name__ == "__main__":
    run()
