#!/usr/bin/env python3
"""Codex CLI adapter — isolated CODEX_HOME, Responses API via metering proxy."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import PROXY, MODEL, parse_args, base_env, execute, prompt_of

args = parse_args()
home = Path(args.state) / "codex"
home.mkdir(parents=True, exist_ok=True)
(home / "config.toml").write_text(
    'model = "%s"\n'
    'model_provider = "bench"\n'
    'approval_policy = "never"\n'
    'sandbox_mode = "danger-full-access"\n'
    'mcp_servers = {}\n\n'
    '[model_providers.bench]\n'
    'name = "bench"\n'
    'base_url = "%s"\n'
    'env_key = "OPENAI_API_KEY"\n'
    'wire_api = "responses"\n' % (MODEL, PROXY),
    encoding="utf-8",
)

env = base_env(args.state, {
    "HOME": str(home),
    "CODEX_HOME": str(home),
})
env.pop("NODE_OPTIONS", None)
cmd = [
    "codex", "exec",
    "--ephemeral",
    "--skip-git-repo-check",
    "--dangerously-bypass-approvals-and-sandbox",
    "--no-subagents",
    "--effort", "low",
    prompt_of(args),
]
execute(cmd, env, args.workdir, args.out, args.timeout)
