#!/usr/bin/env python3
"""Run the deterministic benchmark across agents and tasks."""

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = {
    "zaif": "zaif_adapter.py",
    "pi": "pi_adapter.py",
    "opencode": "opencode_adapter.py",
    "dsh": "dsh_adapter.py",
    "codebuddy": "codebuddy_adapter.py",
    "claude-code": "claude_code_adapter.py",
    "codex": "codex_adapter.py",
}
TASKS = ["T0", "T1", "T2", "T3", "T4", "T5"]


def main():
    p = argparse.ArgumentParser(
        description="HarnessLedger — AI Agent Token Efficiency Benchmark (框架开销 × 轮次，经统一计量代理记账)",
        epilog="示例: python3 runner/bench.py --run-id final --repeats 3",
    )
    p.add_argument("--run-id", default="run1")
    p.add_argument("--tools", default=",".join(TOOLS))
    p.add_argument("--tasks", default=",".join(TASKS))
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--timeout", type=int, default=420)
    p.add_argument("--resume", action="store_true", help="skip already completed cells")
    p.add_argument("--tool-policy", default="", help="proxy-side A/B policy (e.g. codebuddy-core4, strip-memory)")
    a = p.parse_args()

    run_dir = ROOT / "results" / a.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    state_dir = ROOT / "state" / a.run_id
    state_dir.mkdir(parents=True, exist_ok=True)
    summary = run_dir / "summary.jsonl"
    done = set()
    if a.resume and summary.exists():
        for line in summary.read_text().splitlines():
            try:
                r = json.loads(line)
                if r.get("exit_code") == 0:
                    done.add((r["tool"], r["task"], r["repeat"]))
            except Exception:
                pass

    tools = [t.strip() for t in a.tools.split(",") if t.strip()]
    tasks = [t.strip() for t in a.tasks.split(",") if t.strip()]
    fixture = ROOT / "fixtures" / "repo"

    for task in tasks:
        prompt_file = ROOT / "tasks" / f"{task}.txt"
        for tool in tools:
            for rep in range(1, a.repeats + 1):
                key = (tool, task, rep)
                if key in done:
                    print(f"[skip] {tool} {task} #{rep}", flush=True)
                    continue
                work = run_dir / "work" / f"{tool}_{task}_{rep}"
                if work.exists():
                    shutil.rmtree(work)
                shutil.copytree(fixture, work, ignore=shutil.ignore_patterns(".git"))
                overlay = ROOT / "fixtures" / "tasks" / task
                if overlay.is_dir():
                    shutil.copytree(overlay, work, dirs_exist_ok=True)
                subprocess.run(["git", "init", "-q"], cwd=work, check=True)
                subprocess.run(["git", "config", "user.email", "bench@local"], cwd=work, check=True)
                subprocess.run(["git", "config", "user.name", "bench"], cwd=work, check=True)
                subprocess.run(["git", "add", "-A"], cwd=work, check=True)
                subprocess.run(["git", "commit", "-q", "-m", "baseline"], cwd=work, check=True)

                tag = f"{tool}_{task}_{rep}"
                (ROOT / "state" / "active.json").write_text(json.dumps({
                    "run_id": a.run_id, "tool": tool, "task_id": task, "repeat": rep,
                    "tool_policy": a.tool_policy,
                }), encoding="utf-8")
                out = run_dir / "stdout" / f"{tag}.txt"
                t0 = time.time()
                print(f"[run ] {tool:9s} {task} #{rep} ...", flush=True)
                cmd = [
                    sys.executable, str(ROOT / "adapters" / TOOLS[tool]),
                    "--prompt-file", str(prompt_file),
                    "--workdir", str(work),
                    "--out", str(out),
                    "--state", str(state_dir),
                    "--tag", tag,
                    "--timeout", str(a.timeout),
                ]
                try:
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=a.timeout + 30)
                    exit_code = proc.returncode
                    adapter_err = (proc.stdout + proc.stderr)[-600:]
                except subprocess.TimeoutExpired:
                    exit_code = 125
                    adapter_err = "ADAPTER TIMEOUT"
                meta_path = Path(str(out) + ".meta.json")
                meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
                ver = subprocess.run(
                    [sys.executable, str(ROOT / "tasks" / "verify.py"), task, str(work), str(out)],
                    capture_output=True, text=True,
                )
                passed = ver.returncode == 0
                rec = {
                    "run_id": a.run_id, "tool": tool, "task": task, "repeat": rep,
                    "tool_policy": a.tool_policy,
                    "exit_code": exit_code, "duration_ms": meta.get("duration_ms", int((time.time() - t0) * 1000)),
                    "passed": passed, "verify": ver.stdout.strip(),
                    "adapter_err": "" if exit_code == 0 else adapter_err,
                }
                with summary.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(f"[{'PASS' if passed else 'FAIL'}] {tool:9s} {task} #{rep} "
                      f"exit={exit_code} {rec['duration_ms']}ms | {ver.stdout.strip()[:140]}", flush=True)


if __name__ == "__main__":
    main()
