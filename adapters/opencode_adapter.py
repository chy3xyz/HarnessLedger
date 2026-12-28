#!/usr/bin/env python3
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import PROXY, MODEL, CONTEXT_WINDOW, MAX_OUTPUT, parse_args, base_env, execute, prompt_of

args = parse_args()
home = Path(args.state) / "opencode-home"
cfg_dir = home / ".config" / "opencode"
cfg_dir.mkdir(parents=True, exist_ok=True)
cfg = {
    "model": f"bench/{MODEL}",
    "providers": {
        "bench": {
            "name": "Bench",
            "package": "@opencode/ai/providers/openai-compatible",
            "settings": {"baseURL": PROXY, "apiKey": "local-benchmark-key"},
            "models": {
                MODEL: {
                    "name": MODEL,
                    "modelID": MODEL,
                    "limit": {"context": CONTEXT_WINDOW, "output": MAX_OUTPUT},
                }
            },
        }
    },
    "mcp": {},
    "plugins": [],
}
(cfg_dir / "opencode.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")

env = base_env(args.state, {
    "HOME": str(home),
    "OPENCODE_DISABLE_AUTOUPDATE": "1",
    "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
})
cmd = ["opencode", "run", "--auto", "--standalone", "--format", "json", "--model", f"bench/{MODEL}", prompt_of(args)]
execute(cmd, env, args.workdir, args.out, args.timeout)
