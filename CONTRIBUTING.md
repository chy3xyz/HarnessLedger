# Contributing to HarnessLedger

Thanks for helping make agent overhead measurable. Contributions are welcome: new agent adapters, task checkers, reproduction reports, and documentation improvements.

## Ground rules

1. **Never change the measurement contract.** All agents must talk to `BENCH_PROXY`, receive the same prompt, and start from a fresh fixture snapshot.
2. **Isolate state.** Write every agent's config, cache, and session under `args.state`. Do not touch the host's real `~/.config`, `~/.dsh`, or `~/.codebuddy`.
3. **Disable ambient features.** MCP, plugins, skills, and auto-memory should be off so the comparison measures the harness itself.
4. **No secrets or runtime dumps.** `state/`, `results/`, and `bin/` are gitignored — keep it that way.

## Adding an agent adapter

Create `adapters/<name>_adapter.py`:

```python
#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import PROXY, MODEL, parse_args, base_env, execute, prompt_of

args = parse_args()
env = base_env(args.state, {
    # Agent-specific isolated config / env vars pointing at PROXY
})
cmd = ["<agent-cli>", "-p", prompt_of(args)]  # headless, no persistence
execute(cmd, env, args.workdir, args.out, args.timeout)
```

Then register the script in `TOOLS` in both `runner/bench.py` and `report/analyze.py`, and add the install command to `README.md`.

## Adding a task

1. Add `tasks/T<n>.txt` with a self-contained prompt (no absolute paths).
2. Add a checker branch in `tasks/verify.py` that returns exit code 0 only when the acceptance criteria are met.
3. Update the task table in `README.md` and `README.zh-CN.md`.

## Reporting a reproduction

Include your CLI versions, `BENCH_MODEL`, upstream endpoint, `docs/baseline`-style `summary.json`, and any deviations from the default config. Reproduction reports that disagree with published numbers are especially valuable — they help improve the benchmark.

## Development checks

```bash
python3 -m compileall -q adapters proxy runner report tasks scripts
python3 scripts/doctor.py
```

## 中文说明

欢迎提交新工具适配器、任务检查器与复现报告。核心原则：**口径不变、状态隔离、禁用外部增强、不提交运行产物**。新增适配器参考 `adapters/pi_adapter.py`，新增任务参考 `tasks/T2.txt` 与 `tasks/verify.py`。

License: [MIT](LICENSE)
