"""Verifiers for the multi-file engineering tasks T6..T8 (shopkit overlay)."""

import subprocess
import sys
from pathlib import Path

ENV = {"PYTHONDONTWRITEBYTECODE": "1"}


def py_eval(repo, code):
    import os
    env = dict(os.environ, **ENV)
    r = subprocess.run([sys.executable, "-c", code], cwd=repo, env=env,
                       capture_output=True, text=True, timeout=60)
    return r.returncode == 0, (r.stdout + r.stderr)[-400:]


def _clean_changed(changed):
    return [f for f in changed if "__pycache__" not in f and not f.endswith(".pyc")]


def verify_eng(task, repo, changed, tests_ok, tests_log):
    repo = Path(repo)
    changed = _clean_changed(changed)

    if task == "T6":
        py_files = list((repo / "shopkit").glob("*.py")) + list((repo / "tests").glob("*.py"))
        leftover = [str(p.relative_to(repo)) for p in py_files
                    if "compute_shipping_fee" in p.read_text(encoding="utf-8")]
        scope_ok = bool(changed) and all(
            (f.startswith("shopkit/") or f.startswith("tests/")) and f.endswith(".py")
            for f in changed
        )
        ok, log = py_eval(repo,
            "from shopkit.shipping import shipping_fee\n"
            "from shopkit import dispatch, audit\n"
            "from shopkit.models import Customer, Order\n"
            "o = Order('T', Customer('C'), [{'sku':'A','qty':2,'price':10.0}])\n"
            "assert shipping_fee(o, 'standard', 20.0) == 5.0\n"
            "assert shipping_fee(o, 'standard', 60.0) == 0.0\n"
            "assert shipping_fee(o, 'express', 20.0) == 12.0\n"
            "assert dispatch.lookup_shipping_func() is shipping_fee\n"
            "assert audit.shipping_breakdown(o) == {'standard': 5.0, 'express': 12.0}\n"
        )
        good = ok and tests_ok and scope_ok and not leftover
        return good, f"hidden={ok}; tests={tests_ok}; scope={scope_ok}; leftover={leftover}; {log} {tests_log}"

    if task == "T7":
        scope_ok = bool(changed) and all(f.startswith("shopkit/") for f in changed)
        ok, log = py_eval(repo,
            "from shopkit.models import Customer, Order\n"
            "from shopkit import orders, discounts\n"
            "def mk(price, coupon=None, tier='standard', region='US'):\n"
            "    return Order('Q', Customer('C', tier), [{'sku':'A','qty':1,'price':price}], region=region, coupon=coupon)\n"
            "q1 = orders.quote(mk(100.0, 'SAVE10'))\n"
            "assert q1 == {'subtotal':100.0,'discount':10.0,'tax':7.2,'shipping':0.0,'total':97.2}, q1\n"
            "q2 = orders.quote(mk(55.0, 'SAVE10'))\n"
            "assert q2 == {'subtotal':55.0,'discount':5.5,'tax':3.96,'shipping':5.0,'total':58.46}, q2\n"
            "q3 = orders.quote(mk(3.0, 'SAVE5'))\n"
            "assert q3 == {'subtotal':3.0,'discount':3.0,'tax':0.0,'shipping':5.0,'total':5.0}, q3\n"
            "assert discounts.discount_amount(mk(3.0, 'SAVE5')) == 3.0\n"
            "q4 = orders.quote(mk(100.0, 'SAVE10', region='EU'), 'express')\n"
            "assert q4 == {'subtotal':100.0,'discount':10.0,'tax':18.0,'shipping':12.0,'total':120.0}, q4\n"
            "q5 = orders.quote(mk(100.0, 'VIP20', tier='vip'))\n"
            "assert q5 == {'subtotal':100.0,'discount':25.0,'tax':6.0,'shipping':0.0,'total':81.0}, q5\n"
        )
        return ok and tests_ok and scope_ok, f"hidden={ok}; tests={tests_ok}; scope={scope_ok}; {log} {tests_log}"

    if task == "T8":
        scope_ok = bool(changed) and all(
            f.startswith("shopkit/") or f.startswith("tests/") for f in changed
        )
        ok, log = py_eval(repo,
            "from shopkit.models import Customer, Order, STATUSES\n"
            "from shopkit import orders, validators, reports, cli\n"
            "c = Customer('C')\n"
            "def mk(price=60.0, status='pending'):\n"
            "    return Order('O1', c, [{'sku':'A','qty':1,'price':price}], status=status)\n"
            "assert 'refunded' in STATUSES\n"
            "r = mk(80.0, 'refunded')\n"
            "assert validators.validate_order(r) is True\n"
            "p = mk(60.0, 'paid')\n"
            "orders.transition(p, 'refunded')\n"
            "assert p.status == 'refunded'\n"
            "for src in ('pending', 'shipped'):\n"
            "    x = mk(10.0, src)\n"
            "    try:\n"
            "        orders.transition(x, 'refunded'); raise SystemExit(1)\n"
            "    except ValueError:\n"
            "        pass\n"
            "for dst in ('paid', 'cancelled'):\n"
            "    x = mk(10.0, 'refunded')\n"
            "    try:\n"
            "        orders.transition(x, dst); raise SystemExit(2)\n"
            "    except ValueError:\n"
            "        pass\n"
            "paid60 = mk(60.0, 'paid')\n"
            "s = reports.summarize([paid60, r])\n"
            "assert s['by_status']['refunded'] == 1, s\n"
            "assert s['revenue'] == 64.8, s\n"
            "line = cli.build_summary_line(r)\n"
            "assert 'REFUNDED' in line, line\n"
        )
        return ok and tests_ok and scope_ok, f"hidden={ok}; tests={tests_ok}; scope={scope_ok}; {log} {tests_log}"

    return False, "unknown engineering task"
