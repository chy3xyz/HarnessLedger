#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import PROXY, MODEL, parse_args, base_env, execute, prompt_of

args = parse_args()
env = base_env(args.state, {
    "CODEBUDDY_CONFIG_DIR": str(Path(args.state) / "codebuddy"),
    "CODEBUDDY_STRICT_MCP_CONFIG": "1",
    "CODEBUDDY_CODE_DISABLE_AUTO_MEMORY": "1",
    "CODEBUDDY_DISABLE_TRACE_COLLECTOR": "1",
    "CODEBUDDY_DISABLE_FILE_LOGS": "1",
})
cmd = [
    "codebuddy", "-p", prompt_of(args),
    "--model", MODEL,
    "--effort", "low",
    "--permission-mode", "bypassPermissions",
    "--max-turns", "20",
    "--no-session-persistence",
    "--strict-mcp-config",
    "--output-format", "text",
]
execute(cmd, env, args.workdir, args.out, args.timeout)
