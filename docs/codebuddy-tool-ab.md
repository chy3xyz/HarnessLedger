# Why codebuddy costs 23.9×: an A/B decomposition of tool schemas and memory injection

[中文小结](#中文小结) · [`proxy/tool_policy.py`](../proxy/tool_policy.py) · [`report/analyze.py`](../report/analyze.py)

## Motivation

In the seven-tool baseline, `codebuddy` recorded 105,490 tokens per passed task — 23.93× `zaif` — despite almost identical output volume (11,276 vs 4,812 tokens across 18 runs). To separate *harness scaffolding* from *model work*, we first measured a real T0 request from `codebuddy` and then ran controlled A/B arms that shrink only its static prefix.

### Exact composition of a T0 request (22,719 tokens, measured against the upstream with `max_tokens=1`)

| Component | Characters | Tokens | Share |
|---|---:|---:|---:|
| 23 tool schemas (`tools[]`) | 68,517 | **16,528** | **72.8%** |
| System prompt | 17,896 | 3,751 | 16.5% |
| `<system-reminder data-role="memory">` injected into the user turn | 9,488 | 2,416 | 10.6% |
| Actual T0 task prompt ("Reply with exactly OK.") | 74 | ~23 | 0.1% |

The largest schemas are `Agent` (9,927 chars), `SendMessage` (6,617), `Bash` (6,131), `WebSearch` (5,695), `Skill` (4,808), `Grep` (3,769), `TaskCreate` (3,551), `TaskUpdate` (3,520). Most are never needed by the benchmark tasks, yet every one is re-sent on every model request. Notably, `CODEBUDDY_CODE_DISABLE_AUTO_MEMORY=1` did **not** stop the 9,488-character memory reminder from being injected.

## Method

`proxy/tool_policy.py` applies optional, per-cell request transformations selected via `state/active.json → "tool_policy"` (passed by `runner/bench.py --tool-policy`). The model, `reasoning_effort`, task prompt, verification rules, and tool implementations are unchanged. Five arms, each 6 tasks × 3 repeats = 18 runs, all on the same local `Qwen4-35B-A3B`:

| Run id | Policy | Effect |
|---|---|---|
| `cb-as-is` | none | Original 23 tools + memory reminder (control) |
| `cb-core4` | `codebuddy-core4` | Keep only `Bash`, `Read`, `Edit`, `Write` |
| `cb-bash1` | `codebuddy-bash1` | Keep only `Bash` |
| `cb-nomem` | `strip-memory` | Remove `<system-reminder data-role="memory">…</system-reminder>` from user messages |
| `cb-core4-nomem` | `codebuddy-core4+strip-memory` | Both |

## Results (all 90 runs passed, 18/18 per arm)

| Arm | T0 fixed input | Tools | Requests | Tokens / passed task | Δ vs as-is | Effective cost α=0.1 | Uncached input | Cache hit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `cb-as-is` | 22,982 | 23 | 82 | 109,841 | — | 269,300 | 67,630 | 96.6% |
| `cb-core4` | 9,410 | 4 | 78 | 45,310 | **−58.7%** | 158,630 | 74,825 | 90.7% |
| `cb-bash1` | 7,974 | 1 | 72 | 35,745 | **−67.5%** | 141,168 | 74,357 | 88.2% |
| `cb-nomem` | 20,345 | 23 | 79 | 94,049 | −14.4% | 196,949 | **19,455** | 98.8% |
| `cb-core4-nomem` | **6,775** | 4 | 78 | **33,825** | **−69.2%** | **87,658** | **18,093** | 97.0% |

### Causal attribution

1. **Tool schemas are the dominant driver.** Cutting 23 → 4 tools removes 13,572 tokens from T0 (−59.1%) and 64,531 tokens per passed task (−58.7%) with identical 100% pass rate. Cutting to 1 tool removes 15,008 from T0 (−65.3%) and 74,096 per passed task (−67.5%). This isolates tool-definition volume as the primary cause of the 23.93× headline.
2. **The memory reminder is worse than its 2,416 static tokens.** Stripping it lowers T0 by only 2,637 (−11.5%), yet **uncached input drops 67,630 → 19,455 (−71.2%)** and cache hit rises 96.6% → 98.8%. The reminder embeds the workdir-specific memory path, so its content varies between workspaces and breaks prefix-cache reuse across requests.
3. **Both effects compound.** `codebuddy-core4+strip-memory` reaches 33,825 tokens per passed task (−69.2%) and 87,658 effective cost (−67.4%), still passing 18/18.
4. **Output is not the story.** Output stays within 10,810–11,910 tokens across all five arms; request counts stay within 72–82. The entire spread is input prefix × turns.

## What this changes about the benchmark

`report/analyze.py` now emits two additional cache-aware metrics alongside full-price `tokens_per_passed_task`:

- `effective_cost_01 = uncached_input + 0.1 × cached_tokens + sum_output`
- `effective_cost_05 = uncached_input + 0.5 × cached_tokens + sum_output`

On the seven-tool baseline (`α=0.1`, illustrative discount following Anthropic / OpenAI cache-read pricing, not local Splash pricing), `pi` becomes the cheapest (31,992), followed by `zaif` (37,415, 1.17×) and `Claude Code` (38,239, 1.20×); `codebuddy` drops from 23.93× to 8.12× (259,673). Full-price totals remain in the report as a measure of context throughput. See [`docs/baseline/summary.json`](baseline/summary.json) and [`report/seven-tools/report.html`](../report/seven-tools/report.html).

### Caveats

- These policies are **diagnostic A/B controls**, not default `codebuddy` configurations; the published baseline remains the unmodified as-is run.
- Tool schemas were removed from the wire request, but the system prompt prose mentioning those tools was left intact, so the arms measure the token cost of *schema injection* (a conservative lower bound on full decluttering).
- 18 runs per arm on a local model still carry path variance; the T0 fixed-input differences are deterministic and much larger than that variance, while per-task totals should be read as same-batch comparisons.

### Reproduce

```bash
python3 proxy/metrics_proxy.py                                      # terminal 1
for spec in "cb-as-is:" "cb-core4:codebuddy-core4" "cb-bash1:codebuddy-bash1" \
            "cb-nomem:strip-memory" "cb-core4-nomem:codebuddy-core4+strip-memory"; do
  rid="${spec%%:*}"; pol="${spec#*:}"
  python3 runner/bench.py --run-id "$rid" --tools codebuddy --repeats 3 --tool-policy "$pol"
  python3 report/analyze.py --run-id "$rid"
done
```

## 中文小结

codebuddy 的 105,490 Token/通过任务并非模型输出更多，而是 **每轮重发约 23k 固定前缀 × 82 轮**。实测拆解：23 个工具 schema 占 16,528 tokens（72.8%），系统提示 3,751（16.5%），用户消息里注入的 memory reminder 2,416（10.6%），真实任务仅约 23 tokens。代理层 A/B 显示：裁到 4 个工具后总消耗 −58.7%，裁到 1 个 bash −67.5%，剥离 memory reminder 后非缓存输入 −71.2%，两者叠加 −69.2%，全部 18/18 通过。报告同时新增缓存折算有效成本，避免把「静态前缀 × 轮数」误读为真实计算成本。
