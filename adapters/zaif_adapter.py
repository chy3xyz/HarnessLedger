#!/usr/bin/env python3
import json
import os
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import PROXY, MODEL, API_KEY, parse_args, base_env, execute, prompt_of

args = parse_args()
ai_dir = Path(args.state) / "zaif" / "ai"
ai_dir.mkdir(parents=True, exist_ok=True)
cfg = {
    "provider": "openai-chat",
    "model": MODEL,
    "api_base": PROXY,
    "api_key_env": "BENCH_LOCAL_KEY",
    "temperature": 0.2,
    "sandbox": "off",
    "tool_profile": "auto",
    "guard_instructions": False,
}
if os.environ.get("ZAIF_TOOL_MAX_CHARS"):
    cfg["tool_output_max_chars"] = int(os.environ["ZAIF_TOOL_MAX_CHARS"])
if os.environ.get("ZAIF_INSTRUCTION") is not None and os.environ.get("ZAIF_INSTRUCTION") != "":
    cfg["instruction"] = os.environ["ZAIF_INSTRUCTION"]
(ai_dir / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")

env = base_env(args.state, {"ZAIF_AI_DIR": str(ai_dir)})
zaif = (
    os.environ.get("ZAIF_BIN")
    or shutil.which("zaif")
    or str(Path(__file__).resolve().parent.parent / "bin" / "zaif")
)
cmd = [zaif, "-p", prompt_of(args), "--workdir", args.workdir, "--session", args.tag, "--no-project"]
execute(cmd, env, args.workdir, args.out, args.timeout)
