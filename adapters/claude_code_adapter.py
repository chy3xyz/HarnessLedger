#!/usr/bin/env python3
"""Claude Code CLI adapter — isolated config, MCP/skills/hooks disabled."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import PROXY, MODEL, parse_args, base_env, execute, prompt_of

args = parse_args()
home = Path(args.state) / "claude-code"
home.mkdir(parents=True, exist_ok=True)
(home / "settings.json").write_text(json.dumps({
    "enableAllProjectMcpServers": False,
}, indent=2), encoding="utf-8")
empty_mcp = Path(args.state) / "claude_empty_mcp.json"
empty_mcp.write_text('{"mcpServers":{}}', encoding="utf-8")

env = base_env(args.state, {
    "HOME": str(home),
    "CLAUDE_CONFIG_DIR": str(home),
    "ANTHROPIC_BASE_URL": PROXY,
    "ANTHROPIC_AUTH_TOKEN": "local-benchmark-key",
    "CLAUDE_CODE_DISABLE_AUTOUPDATER": "1",
})
env.pop("NODE_OPTIONS", None)
for k in list(env):
    if k.startswith("CLAUDE_") and k not in ("CLAUDE_CONFIG_DIR",):
        env.pop(k, None)

cmd = [
    "claude", "--bare", "--print",
    "--model", MODEL,
    "--effort", "low",
    "--permission-mode", "bypassPermissions",
    "--strict-mcp-config", "--mcp-config", str(empty_mcp),
    "--no-session-persistence",
    "--output-format", "text",
    prompt_of(args),
]
execute(cmd, env, args.workdir, args.out, args.timeout)
