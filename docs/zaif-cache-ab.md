# Case study: prompt caching in zaif — one shipped fix, one rejected experiment

[中文小结](#中文小结) · [zaif PR #9](https://github.com/chy3xyz/zaif/pull/9)

Two distinct caching questions came out of the HarnessLedger baseline:

1. **Does zaif enable caching on the native Anthropic Messages API?** No — and we fixed it ([PR #9](https://github.com/chy3xyz/zaif/pull/9)).
2. **Can zaif make its system prompt session-invariant so OpenAI-compatible prefix caches hit on turn 1 of every new session?** Technically yes — but on the local model it made total token use **worse**, so we rejected it.

## 1. Shipped: Anthropic `cache_control` (PR #9)

`src/anthropic.zig` already parsed `cache_read_input_tokens` and `cache_creation_input_tokens` in both streamed and non-streamed replies, and `src/meter.zig` already priced them — but `buildBody` never emitted `cache_control`. On native Anthropic endpoints prompt caching was therefore **never enabled**.

PR #9 sends `system` as a text block and places `cache_control: {"type": "ephemeral"}` on the system block, the bash tool definition, and the last transcript block. A new `prompt_caching: bool = true` config key (passed through `CallOpts`) lets gateways that reject `cache_control` restore the old plain-string body. OpenAI-chat providers are unaffected.

Verified at the protocol and accounting level: `zig fmt --check`, 219/219 Zig unit tests, `tools/ai-smoke/run.py anthropic` 9/9 (asserting all three breakpoints on the first and second requests), `tools/scenarios/run.py` all green; Ubuntu CI passed. Merged into `chy3xyz/zaif` at `3563a85`. The local benchmark uses an OpenAI-compatible model, so the Anthropic cache-hit discount cannot be measured locally — we do not claim a local speedup for this PR.

## 2. Rejected: session-invariant system prompt

### The finding

In the baseline, `zaif` had `cached_tokens = 0` on the **first request of every session** (18/18), while `pi` hit ~96% on its first request. Upstream Splash's prefix cache is global and reusable across sessions once a prefix is confirmed by a second request, so the cold first turn was not an upstream limitation — it was zaif's system prompt.

Four values made zaif's system prompt unique per session (or growing across runs):

| Source | File | Why it changes |
|---|---|---|
| `{transcript_path}` | `src/prompt.md` | contains the session name |
| `Directory: {memory_dir}` | `src/memory.zig` | default memory store is `<session dir>/memory` |
| `registry.promptNote` | `src/agent/run.zig` | command names + `ok / uses` counts grow after every bash call |
| `{workdir}` | `src/prompt.md` | one snapshot directory per task in the benchmark |

Moving all four into a `[session context]` block in the first user message made the system prompt **byte-identical across all 6 sessions** (`system_chars = 1846`). First-turn cache hits jumped from **0 → 736 tokens** on 5/6 sessions (the first session warms the cache): **13,248 cached tokens per 18 tasks**.

### A/B results (why we did not ship it)

Method: `Qwen4-35B-A3B`, `reasoning_effort=low`, 6 tasks (T0–T5) × 3 repeats × 2 rounds = 36 runs per arm, 100% pass. Baseline is `zaif` main `3563a85`; patched is the session-invariant-prompt branch. Two placements of the context block were tested.

| Arm | Tokens / passed task (round 1 / round 2) | Mean | Uncached input | Output tokens | Requests |
|---|---:|---:|---:|---:|---:|
| baseline (`main`) | 8,399.1 / 7,786.9 | **8,093.0** | 35,953 | 10,201 | 68 |
| patched v1 (context before task) | 12,838.0 / 10,360.9 | 11,599.4 (+43.3%) | 31,223 (−13.2%) | 18,341 (+79.8%) | 78.5 |
| patched v2 (context after task) | 13,041.2 / 12,343.1 | 12,692.1 (+56.8%) | 35,573 (−1.1%) | 18,341 (+79.8%) | 85 |

The deterministic cache win is real (13,248 tokens cached on first turns in v1; uncached input −13.2%), but it is swamped by a **behavioural regression**: output tokens rose ~80% and requests rose 10–17. T0/T1/T2/T4 were unchanged or slightly better; all of the regression came from T3 (cross-file refactor) and T5 (new feature).

Transcript inspection shows why: on `Qwen4-35B-A3B`, paths placed in the **user message** are read as task instructions. On T3 the model spends extra turns writing its own memory file (`MEM=.../memory && mkdir -p "$MEM" && cat > "$MEM/MEMORY.md"`) and re-checking `git diff`; on T5 it adds extra verification turns. Moving the context block after the task prompt (v2) did not fix this.

We also tried keeping the session paths in a second `system` message (static first system message + session-specific second system message). Splash accepted it but did not cache effectively (`cached_tokens = 0`, `prefix_tokens = 32`), so that route was dropped too.

### Conclusion

For an OpenAI-compatible prefix cache, a session-invariant system prompt is a sound mechanism but not a free win: **prompt layout changes model behaviour**, and on this 35B local model the cost of extra turns dwarfs the cache saving. We keep per-session paths in zaif's system prompt and accept the cold first turn on OpenAI-compatible endpoints. Native Anthropic caching is handled by PR #9 instead.

## Reproduce

```bash
# Re-run the post-PR #7/#8/#9 five-agent baseline
ZAIF_BIN=/path/to/zaif-main python3 runner/bench.py --run-id post-opt --repeats 3
python3 report/analyze.py --run-id post-opt

# Crossed A/B of any zaif variant against main
ZAIF_BIN=/path/to/zaif-main python3 runner/bench.py --run-id sess2-base --tools zaif --repeats 3
ZAIF_BIN=/path/to/zaif-variant python3 runner/bench.py --run-id sess2-opt --tools zaif --repeats 3
ZAIF_BIN=/path/to/zaif-variant python3 runner/bench.py --run-id sess2-opt2 --tools zaif --repeats 3
ZAIF_BIN=/path/to/zaif-main python3 runner/bench.py --run-id sess2-base2 --tools zaif --repeats 3
```

## 中文小结

PR #9 修复了 `anthropic.zig` 已解析缓存用量却从未发送 `cache_control` 的问题：在 system、bash 工具与最后一条 transcript block 上设置 `cache_control: ephemeral`，并新增 `prompt_caching` 开关；已在协议与记账层验证并合并（`3563a85`）。

另一个尝试是把 zaif 系统提示里的会话专属信息（transcript 路径、memory 目录、命令注册表、workdir）移入首条用户消息，使系统提示跨会话完全一致。机制上确实生效：首轮缓存从 0 → 736 Token，18 个会话共多命中 13,248 Token，非缓存输入最多 −13.2%。但两轮交叉 A/B 显示总 Token 反而 **+43.3% / +56.8%**：本地 Qwen4-35B-A3B 把用户消息里的路径当成任务指令，在 T3/T5 额外花轮次写记忆文件与反复校验（输出 Token +80%）。把上下文移到任务末尾也无效；双 system 消息方案在 Splash 上不缓存。因此**不提 PR**，与 P1 压缩实验一样作为反证归档。
