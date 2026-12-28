#!/usr/bin/env python3
"""Preflight check for HarnessLedger: agents, upstream model, and metering proxy."""

import json
import os
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROXY = os.environ.get("BENCH_PROXY", "http://127.0.0.1:8787/v1").rstrip("/")
UPSTREAM_HOST = os.environ.get("BENCH_UPSTREAM_HOST", "127.0.0.1")
UPSTREAM_PORT = os.environ.get("BENCH_UPSTREAM_PORT", "8080")
TOOLS = ["zaif", "pi", "opencode", "dsh", "codebuddy", "claude-code", "codex"]
BIN_NAMES = {"claude-code": "claude"}


def check(label, ok, hint=""):
    mark = "OK  " if ok else "FAIL"
    print(f"[{mark}] {label}" + (f" — {hint}" if hint else ""))
    return ok


def main():
    ok = True
    print("HarnessLedger preflight\n")

    for tool in TOOLS:
        bin_name = BIN_NAMES.get(tool, tool)
        found = bool(os.environ.get("ZAIF_BIN") and tool == "zaif") or shutil.which(bin_name) is not None
        if tool == "zaif" and not found:
            found = (ROOT / "bin" / "zaif").exists()
        ok &= check(f"agent: {tool}", found, "" if found else "not in PATH (see README Install section)")

    upstream = f"http://{UPSTREAM_HOST}:{UPSTREAM_PORT}/v1/models"
    try:
        with urllib.request.urlopen(upstream, timeout=3) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            model_ids = [m.get("id") for m in payload.get("data", [])]
            ok &= check(f"upstream model: {upstream}", True, f"models={model_ids[:4]}")
    except Exception as exc:
        ok &= check(f"upstream model: {upstream}", False, str(exc))

    try:
        with urllib.request.urlopen(PROXY.rsplit("/v1", 1)[0] + "/health", timeout=3) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            ok &= check(f"metering proxy: {PROXY}", bool(payload.get("ok")), str(payload))
    except Exception as exc:
        ok &= check(f"metering proxy: {PROXY}", False, "start proxy/metrics_proxy.py first")

    print("\n" + ("Ready to run: python3 runner/bench.py --run-id local --repeats 3"
                  if ok else "Fix the FAIL items above before running the benchmark."))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
