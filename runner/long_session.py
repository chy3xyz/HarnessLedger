#!/usr/bin/env python3
"""Long-session stress benchmark: one agent session, six sequential stages.

Measures context growth, compaction and cached vs uncached tokens across a
continuous development flow. Unlike bench.py, every stage shares the same
workdir and the same agent session, so earlier tool outputs stay in context.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGES = ["LS1", "LS2", "LS3", "LS4", "LS5", "LS6"]
PROMPT_OF = {
    "LS1": "T1.txt",
    "LS2": "LS2.txt",
    "LS3": "T2.txt",
    "LS4": "T3.txt",
    "LS5": "T4.txt",
    "LS6": "T5.txt",
}


def base_env(state):
    env = dict(os.environ)
    env["BENCH_LOCAL_KEY"] = "local-benchmark-key"
    env["OPENAI_API_KEY"] = "local-benchmark-key"
    env["NO_COLOR"] = "1"
    env["CI"] = "1"
    env.pop("NODE_OPTIONS", None)
    env["ZAIF_STATE_DIR"] = str(state)
    return env


def check_ls2(work, big_log=False):
    inv = work / "inventory.txt"
    if big_log:
        expected = subprocess.run(["cat", "-n", "data/big.log"], cwd=work, capture_output=True, text=True).stdout
        return inv.exists() and inv.read_text() == expected
    files = ["README.md", "mathkit/__init__.py", "mathkit/calc.py", "mathkit/cli.py", "tests/test_calc.py"]
    expected = subprocess.run(["cat", "-n"] + files, cwd=work, capture_output=True, text=True).stdout
    return inv.exists() and inv.read_text() == expected


def evaluate(work, stdout_files, ls2_ok):
    checks = {"LS2_inventory": ls2_ok}
    joined = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in stdout_files)
    checks["LS1_keywords"] = "parse_args" in joined and "format_result" in joined
    probes = {
        "LS3_divide": "from mathkit.calc import divide\ntry:\n divide(1,0)\n raise SystemExit(1)\nexcept ValueError as e:\n assert str(e)=='division by zero'",
        "LS4_rename": "import mathkit, mathkit.calc\nassert mathkit.DECIMAL_PLACES == 2\nassert not hasattr(mathkit.calc, 'PRECISION')",
        "LS5_average": "from mathkit.calc import average\nassert average([])==0.0\nassert average([1,2,3])==2.0",
        "LS6_median": "from mathkit import median\nassert median([])==0.0\nassert median([3,1,2])==2\nassert median([1,2,3,4])==2.5",
    }
    for name, code in probes.items():
        r = subprocess.run([sys.executable, "-c", code], cwd=work, capture_output=True, text=True)
        checks[name] = r.returncode == 0
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                       cwd=work, capture_output=True, text=True)
    checks["unittest"] = r.returncode == 0
    ok = all(checks.values())
    return ok, checks, None


def main():
    p = argparse.ArgumentParser(description="HarnessLedger long-session stress runner")
    p.add_argument("--run-id", required=True)
    p.add_argument("--zaif-bin", default=None)
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--timeout", type=int, default=240)
    p.add_argument("--config-json", default="{}", help="extra keys written to zaif config.json")
    p.add_argument("--big-log", action="store_true", help="generate a 40KB data/big.log and use LS2B as stage 2")
    a = p.parse_args()
    if a.big_log:
        PROMPT_OF["LS2"] = "LS2B.txt"

    run_dir = ROOT / "results" / a.run_id
    state_dir = ROOT / "state" / a.run_id
    out_dir = run_dir / "stdout"
    for d in (out_dir, state_dir):
        d.mkdir(parents=True, exist_ok=True)
    extra_cfg = json.loads(a.config_json)
    ai_dir = state_dir / "zaif" / "ai"
    ai_dir.mkdir(parents=True, exist_ok=True)
    cfg = {
        "provider": "openai-chat",
        "model": os.environ.get("BENCH_MODEL", "Qwen4-35B-A3B"),
        "api_base": os.environ.get("BENCH_PROXY", "http://127.0.0.1:8787/v1"),
        "api_key_env": "BENCH_LOCAL_KEY",
        "temperature": 0.2,
        "sandbox": "off",
        "tool_profile": "auto",
        "guard_instructions": False,
    }
    cfg.update(extra_cfg)
    (ai_dir / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    zaif = a.zaif_bin or os.environ.get("ZAIF_BIN") or shutil.which("zaif")
    if not zaif:
        sys.exit("zaif binary not found; pass --zaif-bin")
    env = base_env(state_dir)
    env["ZAIF_AI_DIR"] = str(ai_dir)

    for rep in range(1, a.repeats + 1):
        work = run_dir / "work" / f"long_{rep}"
        if work.exists():
            shutil.rmtree(work)
        shutil.copytree(ROOT / "fixtures" / "repo", work, ignore=shutil.ignore_patterns(".git"))
        for args in (["git", "init", "-q"], ["git", "config", "user.email", "bench@local"],
                     ["git", "config", "user.name", "bench"], ["git", "add", "-A"],
                     ["git", "commit", "-q", "-m", "baseline"]):
            subprocess.run(args, cwd=work, check=True)
        if a.big_log:
            data = work / "data"
            data.mkdir(exist_ok=True)
            lines = [f"{i:04d} event={i:04d} level=INFO service=mathkit msg=processed batch {i % 37:02d} checksum={i * 2654435761 % 1000000007:09d}"
                     for i in range(1, 601)]
            (data / "big.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
        session = f"long_{rep}"
        # Fresh session state for each repeat
        for p in (ai_dir / session).glob("*"):
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
        stdout_files = []
        ls2_ok = False
        for stage in STAGES:
            prompt = (ROOT / "tasks" / PROMPT_OF[stage]).read_text(encoding="utf-8")
            (ROOT / "state" / "active.json").write_text(json.dumps({
                "run_id": a.run_id, "tool": "zaif", "task_id": stage, "repeat": rep,
            }), encoding="utf-8")
            out = out_dir / f"zaif_{stage}_{rep}.txt"
            stdout_files.append(out)
            t0 = time.time()
            proc = subprocess.run(
                [zaif, "-p", prompt, "--workdir", str(work), "--session", session, "--no-project"],
                cwd=work, env=env, capture_output=True, text=True, timeout=a.timeout,
            )
            out.write_text(proc.stdout, encoding="utf-8")
            (out_dir / f"zaif_{stage}_{rep}.txt.err").write_text(proc.stderr, encoding="utf-8")
            if stage == "LS2":
                ls2_ok = check_ls2(work, a.big_log)
            print(f"[stage] {stage} #{rep} exit={proc.returncode} {int((time.time()-t0)*1000)}ms", flush=True)
        ok, checks, _ = evaluate(work, stdout_files, ls2_ok)
        print(f"[{'PASS' if ok else 'FAIL'}] long_{rep} checks={checks}", flush=True)


if __name__ == "__main__":
    main()
