# HarnessLedger

**Your coding agent may spend up to 26.7× more tokens on its own harness than on your task.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![English / 中文](https://img.shields.io/badge/docs-English%20%7C%20%E4%B8%AD%E6%96%87-lightgrey.svg)](README.zh-CN.md)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

HarnessLedger is a reproducible, neutral token-efficiency benchmark for AI coding agents. It runs **zaif, pi, opencode, dsh, codebuddy, Claude Code CLI, and Codex CLI** against the same local model, the same tasks, and the same automated checks — and routes every request through one metering proxy so that token accounting is **independent of each agent's own reporting**.

![HarnessLedger results](docs/results.svg)

> **TL;DR** — Across 6 tasks × 3 repeats (126 runs, 100% pass), the **26.66×** spread in total tokens came almost entirely from **harness input overhead × request turns**: `zaif` starts with 808 input tokens and 1 tool; `codebuddy` starts with 22,986 and 23 tools. With [zaif PR #12](https://github.com/chy3xyz/zaif/pull/12) merged, `zaif` now leads on **both** total tokens (4,112) and cache-weighted effective cost (`α=0.1`: 23,825), while `pi` has the lowest uncached input (8,806). Cutting `codebuddy`'s 23 tool schemas to 4 core tools alone drops its total by **58.7%** at 18/18 passes in a controlled A/B ([details](docs/codebuddy-tool-ab.md)). Claude Code and Codex use native Anthropic Messages / OpenAI Responses protocols, bridged transparently into the same upstream accounting ([details](docs/protocol-bridges.md)).

---

## The headline result

| Agent | Tokens / passed task | vs zaif | T0 fixed input | Tools (T0) | Cache hit | **Uncached input** | **Effective cost (α=0.1)** | Median latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **zaif** | **4,112** | **1.00×** | **808** | **1** | 81.0% | 13,092 | **23,825** | 2.84s |
| Claude Code | 7,552 | 1.84× | 1,174 | 3 | 87.2% | 16,455 | 35,453 | 2.73s |
| pi | 8,390 | 2.04× | 1,485 | 4 | 93.9% | **8,806** | 28,941 | 2.57s |
| Codex | 17,745 | 4.32× | 4,970 | 3 | 94.5% | 17,408 | 51,404 | 2.46s |
| opencode | 30,939 | 7.52× | 6,928 | 6 | 95.2% | 26,433 | 85,848 | 3.41s |
| dsh | 59,444 | 14.45× | 8,448 | 13 | 93.7% | 66,872 | 176,908 | 5.38s |
| codebuddy | 109,648 | 26.66× | 22,986 | 23 | 94.7% | 103,276 | 300,649 | 11.20s |

*Measured on `Qwen4-35B-A3B` (local, `reasoning_effort=low`), 6 tasks × 3 repeats, 574 metered requests, with zaif `98cdf65` (PR #12), Claude Code `2.1.358`, and Codex `0.180.0` (Claude Code / Codex connected via transparent protocol bridges). Latency reflects host load during this run and is not comparable across runs. Full data: [`docs/baseline/summary.json`](docs/baseline/summary.json), [`docs/baseline/detail.csv`](docs/baseline/detail.csv). Archives: [`docs/baseline-pre-pr12/`](docs/baseline-pre-pr12/) (previous seven-tool run) and [`docs/baseline-initial/`](docs/baseline-initial/) (pre-optimization 5-tool run).*

### Three findings worth caring about

1. **Harness overhead is a recurring tax, not a one-time cost.** System prompts and tool schemas are re-sent on every turn. A 23k-token preamble × 5 turns adds ~115k input tokens before the model writes a line of code. Codex is the clearest example: it generates the **fewest output tokens** (4,217 across 18 tasks) yet starts with 4,970 T0 input tokens from its default developer prompt.
2. **Total tokens lie when cache hits are high — discount cached reads.** Cache hit rates were 81.0%–95.2%. `pi` has the lowest uncached input (8,806), while `zaif` is close behind (13,092, down from 27,944 before PR #12). Once cached reads are discounted (`effective_cost_01 = uncached + 0.1×cached + output`, illustrative), `zaif` ranks first (23,825), `pi` is 1.21× (28,941), and `codebuddy` drops from a 26.66× raw-token ratio to **12.62×** (`effective_vs_min_01`). `pi`'s uncached lead and `zaif`'s effective-cost lead are consistent with the crossed pre/post PR #12 A/B (−20% to −31% effective cost, [study](docs/zaif-cost-ab.md)).
3. **Compare within a run, not across runs.** Between the previous seven-tool run and this one, `codebuddy` moved from 105,490 to 109,648 tokens / passed task (uncached 66,269 → 103,276) with no harness change; `zaif` moved from 4,408 to 4,112 with PR #12 plus path variance. Deterministic checks on `zaif`: redundant `cd /abs` stayed at 0, and in T3's `sed -i` attempts a same-command `grep` exposed BSD `\b` non-matches so the model self-corrected on the next turn (18/18 pass). Conclusions should rely on same-run rankings and crossed A/Bs, not cross-run absolutes.

### Does the ranking hold on multi-file engineering tasks?

On the opt-in T6–T8 pack (9 runs per tool; [full study and archives](docs/engineering-tasks.md)), the answer is **partly**:

| Agent | T6–T8 pass | Tokens / passed task | Effective cost α=0.1 | Uncached / request |
|---|---:|---:|---:|---:|
| zaif | 9/9 | **14,125** | 47,808 (1.09× pi) | 715 |
| pi | 9/9 | 22,540 | **43,707 (lowest)** | **259** |
| Claude Code | 9/9 | 24,411 | 54,959 | 379 |
| Codex | 9/9 | 45,202 | 68,961 | 372 |
| opencode | 9/9 | 73,757 | 102,555 | 328 |
| dsh | **8/9** | 191,480 | 229,069 | 486 |
| codebuddy | 9/9 | 228,650 | 280,946 | 791 |

- Cache-weighted effective-cost leadership moves to **pi** (43,707 vs zaif 47,808), because pi adds far fewer uncached tokens per request (259 vs zaif's 715) even though zaif makes fewer turns (44 vs 63 requests).
- On the T6 cross-file rename, Claude Code (median 9,097 tokens) and pi (9,340) beat bash-only zaif (14,567) by ~35% and run faster — dedicated tools pay off on matching tasks. Large-prefix tools (codebuddy, dsh) stay 13–16× zaif in raw tokens.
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
| **Native protocol bridges** | Claude Code's Anthropic Messages and Codex's OpenAI Responses are translated into the same chat-completions upstream call; see [protocol bridges](docs/protocol-bridges.md). |

```mermaid
flowchart LR
    R[Runner<br/>reset git snapshot] --> A[Agent adapter<br/>zaif / pi / opencode / dsh / codebuddy / claude-code / codex]
    A --> P[Metrics proxy<br/>127.0.0.1:8787<br/>openai-chat + Messages/Responses bridges]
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
| Claude Code | `npm install -g @anthropic-ai/claude-code` | `claude --version` |
| Codex | `npm install -g @openai/codex` | `codex --version` |

Only install the agents you plan to test: `--tools zaif,pi` runs just those two. `zaif` can also be supplied via `ZAIF_BIN=/path/to/zaif`. Claude Code runs with `--bare` and Codex with `--no-subagents` to align with the shared no-MCP / no-skills / no-auto-memory policy; see [fairness bounds](docs/protocol-bridges.md).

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
| `BENCH_TOOLS` / `BENCH_TASKS` | all 7 / T0–T5 | Subset used by `report/analyze.py` |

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
| T6 *(opt-in)* | Multi-file rename | Rename symbol incl. `__all__` and `getattr` strings | Hidden behaviour + zero leftover string + scope |
| T7 *(opt-in)* | Cross-module bug fix | Fix tax base, free-shipping threshold and coupon cap | 5 exact quote vectors + tests + `shopkit/` scope |
| T8 *(opt-in)* | Multi-file feature | Add `refunded` status across 5 modules | Transitions, revenue exclusion, labels + tests |

The fixture repo (`fixtures/repo`) is a tiny, self-contained Python package with `unittest` tests. Before every cell, the runner copies it into a clean directory and initializes a fresh `git` repo so no state leaks between agents. Default runs execute **T0–T5 only**.

T6–T8 use an **opt-in 13-module `shopkit` package** overlaid from `fixtures/tasks/<TASK>/` (T0–T5 snapshots are untouched). Run them with:

```bash
python3 runner/bench.py --run-id eng --tasks T0,T6,T7,T8 --repeats 3
BENCH_TASKS=T0,T6,T7,T8 python3 report/analyze.py --run-id eng
```

---

## Metrics

| Metric | Definition | What it reveals |
|---|---|---|
| `baseline_input` | T0 `prompt_tokens` | Fixed cost of system prompt + tool schemas |
| `tokens_per_passed_task` | Total `(input + output)` ÷ passing runs | Headline efficiency metric |
| `uncached_input` | `Σ(prompt_tokens − cached_tokens)` | True incremental context computed per run |
| `effective_cost_01` / `_05` | `uncached_input + α × cached_tokens + output` | Cache-weighted cost with `α=0.1` (Anthropic-like) / `0.5` (OpenAI-like); illustrative, not local pricing |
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
python3 runner/bench.py --run-id seven-tools --repeats 3 --timeout 240
python3 report/analyze.py --run-id seven-tools
```

All 126 runs passed (this baseline used zaif `98cdf65` with PR #12 merged). `docs/baseline/` contains the archived `summary.json` and `detail.csv` from that run; `docs/baseline-pre-pr12/` holds the previous seven-tool run and `docs/baseline-initial/` the pre-optimization 5-tool baseline.

---

## Extending HarnessLedger

**Add an agent:** create `adapters/<name>_adapter.py` that imports `parse_args, base_env, execute, prompt_of` from `common.py`, writes any isolated config under `args.state`, and calls `execute(cmd, env, args.workdir, args.out, args.timeout)`. Register it in `TOOLS` in `runner/bench.py` and `report/analyze.py`. See [CONTRIBUTING.md](CONTRIBUTING.md).

**Add a task:** drop `tasks/Tn.txt` with the prompt and add a deterministic checker in `tasks/verify.py` (pass `--tasks Tn` to select it; default list is `TASKS` in `runner/bench.py`). For larger repositories, add a fixture overlay at `fixtures/tasks/Tn/` and extend `scripts/test_verifiers.py` with passing reference fixes and failing negative cases — CI runs it on every push.

---

## Project layout

```text
HarnessLedger/
├── proxy/metrics_proxy.py      # Neutral metering proxy + protocol routing
├── proxy/protocol_bridge.py    # Anthropic Messages / OpenAI Responses bridges
├── proxy/tool_policy.py        # Optional per-cell tool-schema / memory A/B controls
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
- **Cache effects dominate raw token counts.** Always read `uncached_input` and `effective_cost_01` alongside total tokens; `α` is an illustrative discount, not a claim about local inference pricing.
- **Tool sets are intentionally not equal.** `zaif` ships 1 tool while `codebuddy` ships 23; the benchmark measures scaffolding cost on shell-friendly tasks, not general engineering capability. Use `--tool-policy` to isolate tool-schema volume ([A/B study](docs/codebuddy-tool-ab.md)).
- **Agent versions drift.** Record your CLI versions and model revision when publishing results.
- **No sandbox inside the harness by default.** Tasks run in disposable copies of a tiny fixture repo; do not point this at production code.

---

## Roadmap

- [x] Long-session context decay and compaction behavior — [negative result](docs/zaif-p1-ab.md)
- [x] Cross-session memory reuse (zaif persona / memory / life.log) — [3.31× saving](docs/zaif-memory-ab.md)
- [ ] Native-config comparison (each agent's own default model & pricing)
- [x] Anthropic Messages / OpenAI Responses client support — [protocol bridges](docs/protocol-bridges.md)
- [ ] More agents and multilingual tasks

## Case studies

- [Multi-file engineering tasks T6–T8: when do dedicated tools pay off?](docs/engineering-tasks.md) — 13-module `shopkit` overlays; `pi` leads effective cost α=0.1 and Claude Code/pi beat bash-only zaif on cross-file rename T6, while `dsh` drops to 8/9 pass.
- [Tool-side BSD `sed` hint: prompt advice vs deterministic feedback](docs/zaif-sed-hint-ab.md) — [PR #13](https://github.com/chy3xyz/zaif/pull/13) (merged) warns only on macOS `sed`+`\b` inside bash output: 19/19 deterministic trigger, T3 bash calls −13.4% and effective cost −24.9% at unchanged 19/19 pass.
- [Why trimming zaif's bash output volume backfired](docs/zaif-context-volume-ab.md) — negative A/B results: cutting `tool_output_max_chars` to 4,000 / 2,500 chars raised effective cost α=0.1 by **18.6% / 18.3%** (re-fetch turns outweigh cheap cached context), and a slice-reading prompt had inconsistent block signs; no cost PR shipped.
- [Why codebuddy costs 23.9×: tool-schema and memory-injection A/B](docs/codebuddy-tool-ab.md) — 23 tool schemas account for 16,528 of 22,719 fixed tokens; cutting to 4 tools saves 58.7% at 18/18 pass, and stripping the workdir-dependent memory reminder cuts uncached input by 71.2%.
- [Adding Claude Code and Codex CLI: protocol bridges and fairness bounds](docs/protocol-bridges.md) — how two native protocols (Anthropic Messages, OpenAI Responses) are translated into one upstream accounting without mocking agent behavior.
- [Optimizing zaif with HarnessLedger](docs/zaif-ab.md) — removing the per-turn telemetry line from the transcript saved **21.9% tokens per passed task** ([zaif PR #7](https://github.com/chy3xyz/zaif/pull/7)).
- [Why we did not change zaif's default compaction](docs/zaif-p1-ab.md) — long-session and 40 KB-output stress tests show the compression threshold never triggers; a documented negative result with the new `runner/long_session.py`.
- [Does zaif's cross-session memory save tokens?](docs/zaif-memory-ab.md) — facet-shared memory + command registry cut a new-session transfer from 7,486 to 2,262 tokens (**3.31×**) and improved convention adherence from 0/3 to 3/3.
- [Prompt caching in zaif: one shipped fix, one rejected experiment](docs/zaif-cache-ab.md) — [PR #9](https://github.com/chy3xyz/zaif/pull/9) enables Anthropic `cache_control`; moving session paths into the **user message** hit the prefix cache (+13,248 cached tokens / 18 tasks) but increased total tokens **43–57%** via model behaviour drift, so it was rejected.
- [Lowering zaif's effective cost by 20% with a path-free system prompt](docs/zaif-cost-ab.md) — [PR #12](https://github.com/chy3xyz/zaif/pull/12) passes `ZAIF_TRANSCRIPT` / `ZAIF_MEMORY_DIR` via bash env instead, freezing volatile registry counts and the bash exit marker; 10 crossed arms / 180 runs, 18/18 pass, effective cost α=0.1 down **20.1%** (final ABA: −30.6%).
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

**HarnessLedger** 是一个可复现、口径中立的 AI 编码智能体 Token 效率基准，对照 zaif、pi、opencode、dsh、codebuddy、Claude Code CLI、Codex CLI 七款工具。全部请求经同一个本地计量代理发出，以服务商返回的 `usage` 为唯一口径，避免各工具自报统计不一致。

核心发现：同一本地模型、同一 6 个任务、3 次重复共 126 次运行全部通过；总消耗相差 **26.66×**，差异几乎全部来自 **框架固定开销 × 请求轮数**。本轮使用 zaif `98cdf65`（已合并 [PR #12](https://github.com/chy3xyz/zaif/pull/12)）：T0 空任务输入 zaif 808（1 个工具）、Claude Code 1,174、pi 1,485、Codex 4,970、opencode 6,928、dsh 8,448、codebuddy 22,986（23 个工具）。zaif 同时拿到总 Token（4,112）与缓存折算有效成本 α=0.1（23,825）双第一，pi 非缓存输入最低（8,806）。codebuddy 工具集 A/B（独立对照组）证实裁到 4 个工具总消耗 −58.7%（仍 18/18 通过）— [详见拆解](docs/codebuddy-tool-ab.md)。跨轮绝对值受本地模型路径方差影响，应以同一轮横向对比与交叉 A/B 为准。

快速开始：`python3 scripts/doctor.py` → `python3 proxy/metrics_proxy.py` → `python3 runner/bench.py --run-id local --repeats 3` → `python3 report/analyze.py --run-id local`。
