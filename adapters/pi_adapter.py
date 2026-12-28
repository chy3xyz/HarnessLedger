#!/usr/bin/env python3
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import PROXY, MODEL, CONTEXT_WINDOW, MAX_OUTPUT, parse_args, base_env, execute, prompt_of

args = parse_args()
agent_dir = Path(args.state) / "pi" / "agent"
agent_dir.mkdir(parents=True, exist_ok=True)
(agent_dir / "models.json").write_text(json.dumps({
    "providers": {
        "bench": {
            "api": "openai-completions",
            "apiKey": "local-benchmark-key",
            "baseUrl": PROXY,
            "name": "bench",
            "models": [{
                "id": MODEL,
                "name": MODEL,
                "api": "openai-completions",
                "contextWindow": CONTEXT_WINDOW,
                "maxTokens": MAX_OUTPUT,
                "input": ["text"],
                "reasoning": True,
            }],
        }
    }
}, indent=2), encoding="utf-8")
(agent_dir / "settings.json").write_text(json.dumps({"defaultProvider": "bench", "defaultModel": MODEL}), encoding="utf-8")

env = base_env(args.state)
# WorkBuddy's node-language-shim breaks pi's lock-directory cleanup (EISDIR).
# The benchmark runs in an isolated agent-dir, so drop NODE_OPTIONS for pi only.
env.pop("NODE_OPTIONS", None)
cmd = [
    "pi", "--agent-dir", str(agent_dir),
    "--provider", "bench", "--model", MODEL,
    "--thinking", "low", "--mode", "text",
    "--no-session", "--no-extensions", "--no-mcp",
    "--no-skills", "--no-context-files", "--no-approve",
    "-p", prompt_of(args),
]
execute(cmd, env, args.workdir, args.out, args.timeout)
