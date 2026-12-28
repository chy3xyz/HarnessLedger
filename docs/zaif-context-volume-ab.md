# Why trimming zaif's bash output volume backfired (two crossed A/Bs, no PR shipped)

[中文小结](#中文小结) · [engineering tasks T6–T8](engineering-tasks.md) · [compaction negative result](zaif-p1-ab.md)

## Hypothesis

On [T6–T8](engineering-tasks.md), `pi` beat zaif on cache-weighted effective cost
α=0.1 (43,707 vs 47,808) despite making **more** requests (63 vs 44). The proximate
metric difference was **uncached input per request**: pi 259 vs zaif 715.

A natural hypothesis was that bash-only zaif pulls too much raw file text into the
context, and that constraining exploratory output volume would close the gap. We
tested the two proposed levers before proposing any upstream change to zaif:

1. **Cap bash tool output harder** via zaif's existing `tool_output_max_chars`
   setting (default 40,000 chars), applied identically in the adapter config via
   `ZAIF_TOOL_MAX_CHARS` — no binary change.
2. **Prompt preference for line-range slices** injected via zaif's `instruction`
   config field on the same binary:
   `Explore code with grep -rn and sed -n line-range slices; avoid cat of multiple whole files.`

Both hypotheses were **not supported**, and the first was actively counterproductive.

## Root-cause check before running (where the 715 uncached tokens come from)

From `eng-tasks` usage records on T6–T8:

| Agent | Mean new tokens per turn (`cur_prompt - prev_prompt - prev_completion`) | Mean cache-tail gap (`prev_total - cur_cached`) | Mean uncached tokens / request |
|---|---:|---:|---:|
| zaif | **559** | 100 | 659 |
| pi | **251** | 14 | 265 |

In zaif's `eng-tasks` transcripts (35 non-final assistant turns), mean tool-result
size was **1,920 chars/turn** (median tool result 1,153 chars; mean assistant message
640 chars). Comparing per-request usage for `zaif T6 r1` with `pi T6 r1` showed the
extra uncached input is mostly **larger tool results per turn**, not reasoning
(zaif 15 vs pi 16 reasoning tokens per response). Crucially, those bulky outputs
were multi-file dumps: `cat shopkit/*.py | head -200` (5,137 chars, 175 lines),
`for f in ...; do echo; cat $f; done` (3,392–5,435 chars), etc.

Because `compact_over_tokens` and `compact_at_window_fraction` default to 0, old
tool results are **never elided** on short runs: they enter the cached prefix and
are re-read on later turns at cache price. That distinction drives the economics
below.

## Method

All runs used zaif binary `856496b` (PR #12 + PR #13), local `Qwen4-35B-A3B`
(`reasoning_effort=low`, `temperature=0.2`), the neutral metering proxy, and
`T6,T7,T8` with deterministic verifiers. Model behavior and cache warmth vary
across time, so arms were run in **crossed blocks with reversed order**:

- **Cap experiment**: three arms — `base` (40,000 default), `cap4000` (4,000),
  `cap2500` (2,500). Block A order: `base, cap4000, cap2500`; Block B order
  (reversed): `cap2500, cap4000, base`. Each block did 4 repeats × 3 tasks, so each
  arm has **24 runs** (8 per task).
- **Slice-prompt experiment**: `slice-opt` (`instruction` set to the sentence above)
  vs `base` (`instruction` unset). For model `Qwen4-35B-A3B`, `tool_profile: auto`
  resolves to `minimal` (`prompt.zig:resolveProfile`), whose default `guidance` is
  the empty string — so `instruction` is a **pure addition** to the system prompt,
  replacing nothing. Crossed blocks (Block A: opt then base; Block B: base then opt),
  **24 runs per arm**.
- Regressions on T0–T5 (3 repeats × 6 tasks = 18 cells) were run for `cap2500` and
  for the slice instruction to check pass-rate safety.

Raw evidence: [`context-volume-ab/cells.jsonl`](context-volume-ab/cells.jsonl)
(156 cell records with per-cell token/eff01/request/truncation counts),
[`summary.jsonl`](context-volume-ab/summary.jsonl), and
[`report.json`](context-volume-ab/report.json).

## Results

### 1. Capping bash output (T6–T8, 24 runs per arm)

| Arm | Pass | Tokens / run | eff01 / run (α=0.1) | vs base | Uncached total | Output / run | Requests mean / med | Truncation hits | Median latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **base (40,000)** | **24/24** | **15,901** | **5,654** | 1.00× | **85,487** | 954 | **5.17** / 5.0 | 0 / 126 tool msgs | 7.04s |
| cap4000 | 24/24 | 19,317 (+21.5%) | 6,711 | **+18.6% worse** | 102,222 | 1,051 | 5.75 / 5.0 | 13 / 142 | 6.70s |
| cap2500 | 24/24 | 20,454 (+28.6%) | 6,691 | **+18.3% worse** | 96,998 | 1,120 | 6.25 / 6.0 | 29 / 148 | 7.09s |

Both crossed blocks agree in direction:

| Block | base eff01 / run (req/run) | cap4000 eff01 / run (req/run) | cap2500 eff01 / run (req/run) |
|---|---:|---:|---:|
| A | **6,006** (5.42) | 6,960 (6.00) | 7,327 (6.42) |
| B | **5,302** (4.92) | 6,461 (5.50) | 6,055 (6.08) |

The single biggest regression was on T6 (the cross-file rename): `cap4000` nearly
doubled T6 eff01/run from 3,717 to 6,075 (and requests/run from 4.25 to 5.88).

T0–T5 regression with `cap2500`: **18/18 passed** (1 of 40 tool messages exceeded
2,500 chars and was clipped). Pass rate is safe; cost is worse on the tasks where
truncation actually bites.

### 2. Slice-reading system-prompt instruction (T6–T8, 24 runs per arm)

| Arm | Pass | Tokens / run | eff01 / run (α=0.1) | Uncached / req | Requests mean / med | Median latency |
|---|---:|---:|---:|---:|---:|---:|
| base | 24/24 | 16,613 | 5,964 | 716 | 5.29 / **5.0** | **6.13s** |
| slice-opt | 24/24 | 15,861 | 5,712 (−4.2%) | 684 | 5.33 / **6.0** | 6.85s |

Direction is **not consistent across blocks**:

| Block | base eff01 / run (req/run) | slice-opt eff01 / run (req/run) |
|---|---:|---:|
| A | **5,709** (5.17) | 6,108 (5.58) — **+7.0% worse** |
| B | 6,219 (5.42) | **5,316** (5.08) — **−14.5% better** |

Behaviorally, the instruction nudged in the intended direction but weakly: `cat` of
multiple `.py` files dropped from 1.71 to 1.38 per run, `sed -n` rose from 0.21 to
0.42 per run, and total tool-result text dropped from 8,500 to 7,307 chars/run.
T0–T5 regression with the instruction also passed **18/18** (cross-run eff01 on
T0–T5 is not compared here because T0–T5 has no paired same-window base arm and
drift across runs is large — see README fairness note).

## Why capping backfired (and what this says about pi's 259 uncached/req)

1. **Cached context is cheap; fresh turns are expensive.** Clipping a 3,000–5,400
   char dump to 2,500 chars removes roughly 300–800 input tokens **once**. If the
   tool result stays in the request prefix, it is subsequently served from cache
   at α=0.1. By contrast, when the clip removes the line the model needed, the model
   spends a whole extra turn to re-fetch it — a new assistant response (~170–200
   output tokens, weighted at 1×) plus a new tool result that arrives **uncached**
   (weighted at 1×). In our data, `cap2500` paid ~500 more output tokens per run and
   ~17 more requests across 24 runs, which swamped the one-time tool-text savings.
2. **Clipping mid-dump destroys structure.** A middle-truncated `cat shopkit/*.py`
   loses the boundary of which file went with which lines, encouraging the model to
   re-read individual files to re-establish context.
3. **pi's edge is small increments + cache-tail discipline, not fewer turns.**
   In `eng-tasks` on T6–T8, pi led on uncached input **sum** (16,323 vs zaif 31,459 —
   i.e. 1,814 vs 3,495 uncached per passed run) *despite* making 43% more requests
   (63 vs 44), because its mean new input per turn was less than half of zaif's
   (251 vs 559 tokens) and its cache-tail gap averaged only 14 tokens vs zaif's 100.
   zaif's advantage remains **total tokens per passed task** (14,125 vs pi's 22,540,
   counting cached prefix reads at 1×) and fewer turns; pi's advantage is on
   cache-weighted eff01 (43,707 vs 47,808). Neither side of that trade-off is
   improved by throwing away tool text and paying extra re-fetch turns.
4. **Implication for harness design**: for bash-only agents on medium repos, leaving
   the 40 KB safety cap alone and not mutating/eliding already-sent tool outputs in
   the request payload is the right default. Both mutating old tool messages
   (invalidates prefix cache from that point onward) and hard-capping new tool
   outputs (induces re-fetch turns) attack the wrong side of the trade-off.

## What we shipped instead

We deliberately **did not open upstream cost PRs** for either lever. During the
audit of `src/bash_tool.zig` we did find and fix an unrelated, deterministic
correctness bug: byte-exact head/tail truncation could split multi-byte UTF-8
characters and emit invalid UTF-8 into request JSON
([zaif PR #14](https://github.com/chy3xyz/zaif/pull/14), **merged** into `main` as `e459973`).

## Reproduce

`adapters/zaif_adapter.py` supports two optional env overrides used only for
experiments (defaults unchanged when unset):

- `ZAIF_TOOL_MAX_CHARS` → sets `tool_output_max_chars` in session `config.json`.
- `ZAIF_INSTRUCTION` → sets `instruction` in session `config.json`.

```bash
ZAIF_TOOL_MAX_CHARS=2500 python3 runner/bench.py --run-id oc-cap2k5 --tools zaif --tasks T6,T7,T8 --repeats 4 --timeout 300
ZAIF_INSTRUCTION="Explore code with grep -rn and sed -n line-range slices; avoid cat of multiple whole files." \
  python3 runner/bench.py --run-id sp-opt --tools zaif --tasks T6,T7,T8 --repeats 4 --timeout 300
```

### Limits

- 24 runs per arm (8 per task) on one local 35B model; per-task medians and means
  still carry variance. For `cap` arms, the direction is unambiguous because both
  blocks and total requests all point the same way; for `slice-opt` it is ambiguous,
  which is why we rejected it.
- Fixed `shopkit` size (~220 lines across 13 `.py` files plus a 46-line test file,
  max single file 1,656 chars). On a much larger repository where single-file reads
  regularly exceed 10 KB, a 40 KB cap would behave differently — our claim is about
  lowering the cap *below* ~4 KB on multi-file dumps, not about the 40 KB ceiling itself.

---

## 中文小结

为验证「zaif 每轮非缓存输入高（715 vs pi 259）是因为 bash 输出太胖」而做了两组交叉 A/B（同一 `856496b` 二进制、本地 Qwen4-35B-A3B，均各 24 个运行/臂 + T0–T5 回归）：

1. **收紧 `tool_output_max_chars`（4,000 或 2,500 字符 vs 默认 40,000）——明确负收益，已否决**：通过率三组均 24/24，但每运行有效成本 α=0.1 反而**上升 18.6% / 18.3%**（5,654 → 6,711 / 6,691），正序/反序两个区组方向一致，请求均值 5.17 → 5.75 / 6.25。原因是：截断省下的只是会进缓存（0.1× 权重）的旧回执，而裁掉模型需要的行后迫使模型多发起一整轮重读（1× 未缓存输入 + 1× 输出），还破坏了多文件拼接的结构。
2. **提示词优先 `grep -rn` / `sed -n` 切片——效应方向不一致，已否决**：总体 eff01/run 仅 −4.2%，但 A 区组反而 +7.0% 变差、B 区组 −14.5% 变好，请求轮数中位数还从 5 变成 6。行为上多文件 `cat` 仅从 1.71 次/运行降到 1.38 次/运行。T0–T5 回归两组也均 18/18 通过，只说明不误伤通过率，不代表省钱。

核心结论：**对带前缀缓存的 bash-only agent，缓存里的上下文很便宜、额外发起的重读轮很贵**；主动折叠/修改历史工具消息会破坏前缀缓存，硬裁新工具输出会引发重取轮，二者都不该作为默认策略强推。顺带在代码审查中发现 `bash_tool.zig` 按字节硬切可能切断多字节 UTF-8 字符的独立正确性缺陷，已提 [PR #14](https://github.com/chy3xyz/zaif/pull/14)（与降本无关，ASCII 切分行为完全不变）。
