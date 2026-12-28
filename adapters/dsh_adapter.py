#!/usr/bin/env python3
import os
import re
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import PROXY, parse_args, base_env, execute, prompt_of

args = parse_args()
root = Path(__file__).resolve().parent.parent
home = Path(args.state) / "dsh"
home.mkdir(parents=True, exist_ok=True)
src = Path.home() / ".dsh"
for name in ("settings.yaml", ".env", "cordis.patch.yml"):
    s = src / name
    if s.exists() and not (home / name).exists():
        shutil.copy2(s, home / name)
settings = home / "settings.yaml"
if not settings.exists():
    shutil.copy2(root / "configs" / "dsh" / "settings.yaml", settings)
text = settings.read_text(encoding="utf-8")
text = re.sub(r"baseURL:\s*http://127\.0\.0\.1:\d+/v1", "baseURL: " + PROXY, text)
settings.write_text(text, encoding="utf-8")

patch = Path(args.state) / "dsh_patch.yml"
patch.write_text(
    "- id: agent-default-model\n"
    "  config:\n"
    "    provider: magpie\n"
    "    model: " + os.environ.get("BENCH_DSH_MODEL", "qwen4-local/Qwen4-35B-A3B") + "\n",
    encoding="utf-8",
)

env = base_env(args.state, {"DSH_HOME": str(home)})
cmd = ["dsh", "--profile", "headless", "--patch", str(patch), "--approval-policy", "never", prompt_of(args)]
execute(cmd, env, args.workdir, args.out, args.timeout)
