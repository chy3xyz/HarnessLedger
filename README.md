# HarnessLedger

**Your coding agent may spend up to 15× more tokens on its own harness than on your task.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![English / 中文](https://img.shields.io/badge/docs-English%20%7C%20%E4%B8%AD%E6%96%87-lightgrey.svg)](README.zh-CN.md)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

HarnessLedger is a reproducible, neutral token-efficiency benchmark for AI coding agents. It runs **zaif, pi, opencode, dsh, and codebuddy** against the same local model, the same tasks, and the same automated checks — and routes every request through one metering proxy so that token accounting is **independent of each agent's own reporting**.

![HarnessLedger results](docs/results.svg)

> **TL;DR** — Across 6 tasks × 3 repeats (90 runs, 100% pass), output tokens were nearly identical (6.4k–11.4k per agent). The 15.4× spread in total tokens came almost entirely from **harness input overhead × request turns**: `zaif` starts with 985 input tokens and 1 tool; `codebuddy` starts with 22,968 and 23 tools.

---

## The headline result

| Agent | Tokens / passed task | vs zaif | T0 fixed input | Tools (T0) | Cache hit | **Uncached input** | Median latency |
|---|---:|---:|---:|---:|---:|---:|---:|
| **zaif** | **7,023** | **1.00×** | **985** | **1** | 68.6% | 37,259 | 5.01s |
| pi | 8,210 | 1.17× | 1,482 | 4 | 94.2% | **8,145** | 4.26s |
| opencode | 30,539 | 4.35× | 6,922 | 6 | 97.2% | 15,061 | 6.67s |
| dsh | 58,676 | 8.36× | 8,442 | 13 | 94.1% | 61,309 | 9.78s |
| codebuddy | 108,060 | 15.39× | 22,968 | 23 | 96.6% | 66,040 | 13.09s |

*Measured on `Qwen4-35B-A3B` (local, `reasoning_effort=low`), 6 tasks × 3 repeats, 445 metered requests, after zaif PRs #7/#8/#9/#10/#11. Latency reflects host load during this run and is not comparable across runs; token counts are. Full data: [`docs/baseline/summary.json`](docs/baseline/summary.json), [`docs/baseline/detail.csv`](docs/baseline/detail.csv); the pre-optimization run is archived in [`docs/baseline-initial/`](docs/baseline-initial/).*

### Three findings worth caring about

1. **Harness overhead is a recurring tax, not a one-time cost.** System prompts and tool schemas are re-sent on every turn. A 23k-token preamble × 5 turns adds ~115k input tokens before the model writes a line of code.
2. **Total tokens lie when cache hits are high.** Cache hit rates were 68.6%–97.2%. Looking at **uncached input** instead, `pi` is the most economical (8,145) because its prefix stays stable; `zaif` has the lowest cold-start cost but its per-session paths and self-managed transcript change the prefix more often.
3. **Minimalism has a real trade-off.** `zaif`'s single `bash -lc` tool wins on short, precise edits, but needs more turns on multi-file refactors. There is no free lunch — which is exactly why you should measure.

---

## Why another benchmark?

Most agent leaderboards compare **model quality** or **final-code correctness**. HarnessLedger isolates a different variable: **how much an agent's scaffolding costs to get the same passing result**.

| Design choice | Why it matters |
|---|---|
| **One neutral metering proxy** | No reliance on inconsistent `/cost`, session logs, or self-reported usage. Every upstream `usage` block is captured verbatim into JSONL. |
| **One model, one prompt, one snapshot** | All agents point at the same OpenAI-compatible endpoint, receive identical task text, and start from a fresh `git` copy of the fixture repo. |
| **Automated verification, no vibes** | Every task ships a deterministic checker (unit tests + diff scope + keyword assertions). Pass rate is 100% across all runs — token counts are compared **only among passing runs**. |
| **Auxiliary calls included** | Title generation and other background requests are counted as real consumption, not silently dropped. |
| **Cache-aware metrics** | Reports both `prompt_tokens` and `uncached_input`, so cached-prefix effects do not distort conclusions. |
| **Isolated profiles** | Each agent gets its own HOME / state / config directory; MCP, skills, plugins, and auto-memory are disabled. |

```mermaid
flowchart LR
    R[Runner<br/>reset git snapshot] --> A[Agent adapter<br/>zaif / pi / opencode / dsh / codebuddy]
    A --> P[Metrics proxy<br/>127.0.0.1:8787]
    P --> U[Upstream OpenAI-compatible model<br/>127.0.0.1:8080]
    P --> J[(usage.jsonl<br/>upstream usage)]
    R --> V[verify.py<br/>tests + diff scope]
    J --> AN[analyze.py]
    V --> AN
    AN --> O[HTML / CSV / JSON report]
```

---

## Quick start

Requires Python 3.10+, an OpenAI-compatible local model endpoint with tool calling, and the agents you want to compare.

```bash
git clone https://github.com/chy3xyz/HarnessLedger.git
cd HarnessLedger

# 1. Check agents, upstream model, and proxy connectivity
python3 scripts/doctor.py

# 2. Start the metering proxy (terminal 1)
python3 proxy/metrics_proxy.py

# 3. Run the benchmark (terminal 2)
python3 runner/bench.py --run-id local --repeats 3

# 4. Generate the report
python3 report/analyze.py --run-id local
# -> report/local/report.html, detail.csv, summary.json
```

### Install the agents

| Agent | Install | Verify |
|---|---|---|
| zaif | `curl -fsSL https://raw.githubusercontent.com/chy3xyz/zaif/main/install.sh \| sh -s -- --dir ./bin` | `./bin/zaif --version` |
| pi | Follow the pi project's install guide | `pi --version` |
| opencode | `npm install -g opencode-ai` | `opencode --version` |
| dsh | Follow the DeepSeek Harness install guide | `dsh --version` |
| codebuddy | `npm install -g @tencent-ai/codebuddy-code` | `codebuddy --version` |

Only install the agents you plan to test: `--tools zaif,pi` runs just those two. `zaif` can also be supplied via `ZAIF_BIN=/path/to/zaif`.

### Configuration

All paths and model IDs are configurable via environment variables — no hardcoded machine-specific setup required.

| Variable | Default | Purpose |
|---|---|---|
| `BENCH_MODEL` | `Qwen4-35B-A3B` | Model id forced on every request for a fair comparison |
| `BENCH_FORCE_MODEL` | `1` | Set `0` to let each agent choose its own model |
| `BENCH_UPSTREAM_HOST` / `BENCH_UPSTREAM_PORT` | `127.0.0.1` / `8080` | Upstream OpenAI-compatible endpoint |
| `BENCH_UPSTREAM_KEY` | *(empty)* | Bearer token for the upstream endpoint |
| `BENCH_REASONING_EFFORT` | `low` | Default `reasoning_effort`; set empty to disable |
| `BENCH_PROXY_PORT` | `8787` | Port the metering proxy listens on |
| `BENCH_PROXY` | `http://127.0.0.1:8787/v1` | Proxy URL used by adapters |
| `BENCH_CONTEXT_WINDOW` / `BENCH_MAX_OUTPUT` | `131072` / `8192` | Declared context/output limits for adapters |
| `BENCH_TOOLS` / `BENCH_TASKS` | all 5 / T0–T5 | Subset used by `report/analyze.py` |

Example with a different local model:

```bash
export BENCH_MODEL=Qwen2.5-Coder-32B-Instruct
export BENCH_UPSTREAM_PORT=8000
python3 proxy/metrics_proxy.py
python3 runner/bench.py --run-id qwen32b --tools zaif,pi --repeats 3
```

---

## Task suite

| ID | Category | What it tests | Automated acceptance |
|---|---|---|---|
| T0 | Baseline | Reply `OK` with no tool calls | Output contains `OK`, no files changed — isolates fixed harness overhead |
| T1 | Read-only retrieval | Locate a function and explain its call chain | Required keyword set in stdout |
| T2 | Precise edit | Add argument validation to one file | Unit tests + diff scope whitelist |
| T3 | Cross-file refactor | Rename a constant and sync all references | Unit tests + no out-of-scope edits |
| T4 | Debugging | Fix a planted bug in the fixture repo | Hidden regression tests |
| T5 | New feature | Add a small CLI subcommand to a spec | Behavior tests + file whitelist |

The fixture repo (`fixtures/repo`) is a tiny, self-contained Python package with `unittest` tests. Before every cell, the runner copies it into a clean directory and initializes a fresh `git` repo so no state leaks between agents.

---

## Metrics

| Metric | Definition | What it reveals |
|---|---|---|
| `baseline_input` | T0 `prompt_tokens` | Fixed cost of system prompt + tool schemas |
| `tokens_per_passed_task` | Total `(input + output)` ÷ passing runs | Headline efficiency metric |
| `uncached_input` | `Σ(prompt_tokens − cached_tokens)` | True incremental context computed per run |
| `cache_hit_rate` | `cached_tokens ÷ prompt_tokens` | How well the agent preserves a stable prefix |
| `output_ratio` | `output_tokens ÷ total_tokens` | Share of budget spent on actual generation |
| `median_requests` | Model requests per task | Turn efficiency / loop overhead |

---

## Reproducing the published results

```bash
# Baseline environment: local Splash serving Qwen4-35B-A3B at 127.0.0.1:8080
export BENCH_MODEL=Qwen4-35B-A3B
export BENCH_REASONING_EFFORT=low
python3 proxy/metrics_proxy.py
python3 runner/bench.py --run-id post-edit --repeats 3 --timeout 240
python3 report/analyze.py --run-id post-edit
```

All 90 runs passed. `docs/baseline/` contains the archived `summary.json` and `detail.csv` from that run; `docs/baseline-initial/` holds the pre-optimization baseline.

---

## Extending HarnessLedger

**Add an agent:** create `adapters/<name>_adapter.py` that imports `parse_args, base_env, execute, prompt_of` from `common.py`, writes any isolated config under `args.state`, and calls `execute(cmd, env, args.workdir, args.out, args.timeout)`. Register it in `TOOLS` in `runner/bench.py` and `report/analyze.py`. See [CONTRIBUTING.md](CONTRIBUTING.md).

**Add a task:** drop `tasks/T6.txt` with the prompt and extend `tasks/verify.py` with a deterministic checker. No runner changes needed — `TASKS` in `runner/bench.py` picks it up.

---

## Project layout

```text
HarnessLedger/
├── proxy/metrics_proxy.py      # Neutral OpenAI-compatible metering proxy
├── adapters/                   # One isolated launcher per agent + shared helpers
├── runner/bench.py             # Snapshot -> execute -> verify -> record
├── tasks/                      # T0..T5 prompts and deterministic verify.py
├── fixtures/repo/              # Small Python repo with unit tests
├── configs/                    # Portable agent config templates
├── report/analyze.py           # Aggregates usage + verification into HTML/CSV/JSON
├── docs/                       # Baseline results + chart
├── scripts/doctor.py           # Preflight environment check
└── results/ state/ bin/        # Runtime artifacts (gitignored)
```

---

## Honest limitations

- **Single model, single task set.** These numbers characterize harness overhead on a local 35B-A3B model with short coding tasks; re-run with your own model and workload before making procurement decisions.
- **Cache effects dominate raw token counts.** Always read `uncached_input` alongside total tokens.
- **Agent versions drift.** Record your CLI versions and model revision when publishing results.
- **No sandbox inside the harness by default.** Tasks run in disposable copies of a tiny fixture repo; do not point this at production code.

---

## Roadmap

- [x] Long-session context decay and compaction behavior — [negative result](docs/zaif-p1-ab.md)
- [x] Cross-session memory reuse (zaif persona / memory / life.log) — [3.31× saving](docs/zaif-memory-ab.md)
- [ ] Native-config comparison (each agent's own default model & pricing)
- [ ] Anthropic-compatible upstream routing
- [ ] More agents and multilingual tasks

## Case studies

- [Optimizing zaif with HarnessLedger](docs/zaif-ab.md) — removing the per-turn telemetry line from the transcript saved **21.9% tokens per passed task** ([zaif PR #7](https://github.com/chy3xyz/zaif/pull/7)).
- [Why we did not change zaif's default compaction](docs/zaif-p1-ab.md) — long-session and 40 KB-output stress tests show the compression threshold never triggers; a documented negative result with the new `runner/long_session.py`.
- [Does zaif's cross-session memory save tokens?](docs/zaif-memory-ab.md) — facet-shared memory + command registry cut a new-session transfer from 7,486 to 2,262 tokens (**3.31×**) and improved convention adherence from 0/3 to 3/3.
- [Prompt caching in zaif: one shipped fix, one rejected experiment](docs/zaif-cache-ab.md) — [PR #9](https://github.com/chy3xyz/zaif/pull/9) enables Anthropic `cache_control`; making the system prompt session-invariant hit the prefix cache (+13,248 cached tokens / 18 tasks) but increased total tokens **43–57%** via model behaviour drift, so it was rejected.
- [Making zaif's shell contract explicit](docs/zaif-cwd-ab.md) — [PR #10](https://github.com/chy3xyz/zaif/pull/10) removed 100% of redundant `cd /abs/workdir` prefixes (77/118 → 0/118); a crossed A/B showed −31.2%, with an independent full rerun showing the deterministic part is smaller and the rest is model variance.
- [Eliminating silent BSD `sed` failures](docs/zaif-edit-ab.md) — [PR #11](https://github.com/chy3xyz/zaif/pull/11) adds one portability hint; `sed -i` went to zero and zaif dropped **17.4%** in an independent 90/90 rerun (8,502 → 7,023 tokens / passed task).

## Contributing

Issues and PRs are welcome — especially new agent adapters, task checkers, and reproduction reports on different local models. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE) © 2026 chy3xyz

## Citation

```bibtex
@software{harnessledger2026,
  title  = {HarnessLedger: A Neutral Token-Efficiency Benchmark for AI Coding Agents},
  author = {chy3xyz},
  year   = {2026},
  url    = {https://github.com/chy3xyz/HarnessLedger}
}
```

---

## 中文速览 · [完整中文文档](README.zh-CN.md)

**HarnessLedger** 是一个可复现、口径中立的 AI 编码智能体 Token 效率基准，对照 zaif、pi、opencode、dsh、codebuddy 五款工具。全部请求经同一个本地计量代理发出，以服务商返回的 `usage` 为唯一口径，避免各工具自报统计不一致。

核心发现：同一本地模型、同一 6 个任务、3 次重复共 90 次运行全部通过；各工具输出 Token 接近，但总消耗相差最高 **12.96×**，差异几乎全部来自 **框架固定开销 × 请求轮数**。T0 空任务输入：zaif 949（1 个工具）、pi 1,482、opencode 6,922、dsh 8,485、codebuddy 22,968（23 个工具）。注意高缓存命中下应同时看「非缓存输入」：pi 最省（10,816），zaif 冷启动最低但长编辑轮次偏多。

快速开始：`python3 scripts/doctor.py` → `python3 proxy/metrics_proxy.py` → `python3 runner/bench.py --run-id local --repeats 3` → `python3 report/analyze.py --run-id local`。
