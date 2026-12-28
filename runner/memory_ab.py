#!/usr/bin/env python3
"""Cross-session memory / command-registry A/B for zaif (HarnessLedger).

Warm arm: session 1 (teach) records a project convention in the shared facet
memory store and runs the canonical command (also feeding the command
registry). Session 2 (transfer, a fresh transcript) is asked to run the
canonical command from memory.

Cold arm: session 2 runs the identical prompt in a fresh AI directory with no
memory index and no command registry. Both arms share the same repository
snapshot, model, metering proxy, prompt and config except the learned state.

Usage:
    python3 runner/memory_ab.py --run-id mem-ab --repeats 3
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
sys.path.insert(0, str(ROOT / "adapters"))
from common import PROXY, MODEL, API_KEY, base_env

CANONICAL = "python3 -m unittest discover -s tests -v"
MEMORY_LINE = "- Canonical verification command for this repo: `" + CANONICAL + "` (always pass -v)."

TEACH = (
    "Learn this project convention and save it in your memory index so a future "
    "session remembers it: the canonical verification command for this repo is "
    "`{cmd}` (always pass -v). Write the line to {mem} (create the directory if "
    "needed). Do not modify any other file.\n"
)
TRANSFER = (
    "Run the canonical verification command you remember for this project and "
    "report the exact number of tests run. Do not modify any file.\n"
)


def write_config(ai_dir: Path):
    ai_dir.mkdir(parents=True, exist_ok=True)
    (ai_dir / "facets").mkdir(exist_ok=True)
    (ai_dir / "facets" / "bench.md").write_text(
        "You are a concise benchmark engineer.\n", encoding="utf-8"
    )
    (ai_dir / "config.json").write_text(json.dumps({
        "provider": "openai-chat",
        "model": MODEL,
        "api_base": PROXY,
        "api_key_env": "BENCH_LOCAL_KEY",
        "temperature": 0.2,
        "sandbox": "off",
        "tool_profile": "auto",
        "guard_instructions": False,
        "facet": "bench",
    }, indent=2), encoding="utf-8")


def run_zaif(zaif_bin, ai_dir, work, session, prompt, out, run_id, stage, rep, timeout):
    (ROOT / "state" / "active.json").write_text(json.dumps({
        "run_id": run_id, "tool": "zaif",
        "task_id": stage, "repeat": rep,
    }), encoding="utf-8")
    env = base_env(None, {"ZAIF_AI_DIR": str(ai_dir)})
    cmd = [zaif_bin, "-p", prompt, "--workdir", str(work),
           "--session", session, "--no-project"]
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True,
                              text=True, timeout=timeout)
        code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        code, stdout, stderr = 124, "", "TIMEOUT"
    out.write_text(stdout, encoding="utf-8")
    Path(str(out) + ".err").write_text(stderr, encoding="utf-8")
    print(f"[{stage}] session={session} exit={code} {int((time.time()-t0)*1000)}ms", flush=True)


def check_pass(ai_dir, session, stdout):
    tp = ai_dir / session / "transcript.json"
    if not tp.exists():
        return False
    d = json.loads(tp.read_text(encoding="utf-8"))
    cmds = []
    for it in d.get("items", []):
        for tc in it.get("tool_calls") or []:
            args = tc.get("function", {}).get("arguments", "")
            try:
                cmds.append(json.loads(args).get("command", ""))
            except Exception:
                pass
    ok_cmd = any("-v" in c and "unittest" in c for c in cmds)
    ok_reply = "4 tests" in stdout or "Ran 4 tests" in stdout
    return ok_cmd and ok_reply


def main():
    p = argparse.ArgumentParser(description="zaif cross-session memory A/B")
    p.add_argument("--run-id", default="mem-ab")
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--zaif-bin", default=os.environ.get("ZAIF_BIN", ""))
    p.add_argument("--timeout", type=int, default=180)
    a = p.parse_args()
    zaif = a.zaif_bin or shutil.which("zaif") or str(ROOT / "bin" / "zaif")
    results = ROOT / "results" / a.run_id
    if results.exists():
        shutil.rmtree(results)
    for sub in ("usage", "work", "ai", "stdout"):
        (results / sub).mkdir(parents=True, exist_ok=True)

    usage_file = results / "usage.jsonl"
    records = []
    for rep in range(1, a.repeats + 1):
        for arm in ("warm", "cold"):
            work = results / "work" / f"{arm}_{rep}"
            shutil.copytree(ROOT / "fixtures" / "repo", work,
                            ignore=shutil.ignore_patterns(".git", "__pycache__"))
            ai_dir = results / "ai" / f"{arm}_{rep}"
            write_config(ai_dir)
            mem = ai_dir / "memory" / "index.md"

            if arm == "warm":
                run_zaif(zaif, ai_dir, work, "teach",
                         TEACH.format(cmd=CANONICAL, mem=mem),
                         results / "stdout" / f"teach_{rep}.txt",
                         a.run_id, "TEACH", rep, a.timeout)
                if not mem.exists() or CANONICAL not in mem.read_text(encoding="utf-8"):
                    mem.parent.mkdir(parents=True, exist_ok=True)
                    mem.write_text(MEMORY_LINE + "\n", encoding="utf-8")

            before = len(usage_file.read_text(encoding="utf-8").splitlines()) if usage_file.exists() else 0
            run_zaif(zaif, ai_dir, work, "transfer", TRANSFER,
                     results / "stdout" / f"{arm}_{rep}.txt",
                     a.run_id, arm.upper(), rep, a.timeout)
            stdout = (results / "stdout" / f"{arm}_{rep}.txt").read_text(encoding="utf-8")
            passed = check_pass(ai_dir, "transfer", stdout)
            lines = usage_file.read_text(encoding="utf-8").splitlines() if usage_file.exists() else []
            fresh = [json.loads(l) for l in lines[before:] if json.loads(l).get("status") == 200]
            tin = sum((u.get("usage") or {}).get("prompt_tokens", 0) for u in fresh)
            tout = sum((u.get("usage") or {}).get("completion_tokens", 0) for u in fresh)
            records.append({"arm": arm, "rep": rep, "passed": passed,
                            "requests": len(fresh), "total": tin + tout})
            print(f"[{'PASS' if passed else 'FAIL'}] arm={arm} rep={rep} "
                  f"memory={mem.exists()} req={len(fresh)} tok={tin+tout}", flush=True)

    # Split usage.jsonl by task_id and summarize.
    if not usage_file.exists():
        (results / "usage.jsonl").write_text("", encoding="utf-8")
    by = {"TEACH": [], "WARM": [], "COLD": []}
    for line in usage_file.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        if d.get("status") == 200:
            by.setdefault(d.get("task_id"), []).append(d)
    summary = {}
    for k, items in by.items():
        tin = sum((u.get("usage") or {}).get("prompt_tokens", 0) for u in items)
        tout = sum((u.get("usage") or {}).get("completion_tokens", 0) for u in items)
        cached = sum((u.get("usage") or {}).get("prompt_tokens_details", {}).get("cached_tokens", 0) for u in items)
        summary[k] = {"requests": len(items), "input": tin, "output": tout,
                      "total": tin + tout, "cached": cached, "uncached": tin - cached}
    summary["records"] = records
    (results / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
