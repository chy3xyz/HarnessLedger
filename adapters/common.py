#!/usr/bin/env python3
"""Shared helpers for benchmark adapters."""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

PROXY = os.environ.get("BENCH_PROXY", "http://127.0.0.1:8787/v1")
MODEL = os.environ.get("BENCH_MODEL", "Qwen4-35B-A3B")
API_KEY = os.environ.get("BENCH_API_KEY", "local-benchmark-key")
CONTEXT_WINDOW = int(os.environ.get("BENCH_CONTEXT_WINDOW", "131072"))
MAX_OUTPUT = int(os.environ.get("BENCH_MAX_OUTPUT", "8192"))


def parse_args():
    p = argparse.ArgumentParser(description="HarnessLedger adapter — isolated agent launcher")
    p.add_argument("--prompt-file", required=True)
    p.add_argument("--workdir", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--state", required=True)
    p.add_argument("--tag", required=True)
    p.add_argument("--timeout", type=int, default=420)
    return p.parse_args()


def base_env(state, extra=None):
    env = dict(os.environ)
    for k in ("MCP_CONFIG", "CLAUDE_CODE_ENABLE_TELEMETRY", "DO_NOT_TRACK"):
        env.pop(k, None)
    env["BENCH_LOCAL_KEY"] = API_KEY
    env["OPENAI_API_KEY"] = API_KEY
    env["ANTHROPIC_API_KEY"] = API_KEY
    env["CODEBUDDY_API_KEY"] = API_KEY
    env["CODEBUDDY_BASE_URL"] = PROXY
    env["OPENAI_BASE_URL"] = PROXY
    env["DO_NOT_TRACK"] = "1"
    env["CI"] = "1"
    if extra:
        env.update(extra)
    return env


def execute(cmd, env, cwd, out, timeout, stdin_data=None):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, env=env, input=stdin_data,
            capture_output=True, text=True, timeout=timeout,
        )
        code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        code = 124
        stdout = (exc.stdout or b"").decode("utf-8", errors="ignore") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = "TIMEOUT after %ss" % timeout
    elapsed_ms = int((time.time() - t0) * 1000)
    out.write_text(stdout, encoding="utf-8")
    Path(str(out) + ".err").write_text(stderr, encoding="utf-8")
    Path(str(out) + ".meta.json").write_text(
        json.dumps({"cmd": cmd, "exit_code": code, "duration_ms": elapsed_ms}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[adapter] exit={code} elapsed={elapsed_ms}ms out={out}", flush=True)
    return code


def prompt_of(args):
    return Path(args.prompt_file).read_text(encoding="utf-8").strip()
