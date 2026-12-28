# Case study: lowering zaif's effective cost without changing its behavior

[中文小结](#中文小结) · [zaif PR #12 (merged at `98cdf65`)](https://github.com/chy3xyz/zaif/pull/12) · [earlier cache experiment](zaif-cache-ab.md)

Earlier work showed that `zaif` already has the fewest turns and the fewest output
tokens in the seven-tool baseline, so the remaining cost gap against `pi` is
**cold first-turn input** (68.6% of zaif's uncached input came from the first
request of each of the 18 runs). This case study documents four candidate
changes, crossed A/B tests, and why only three were shipped.

## Root cause

`zaif` interpolated four session-specific values into the system prompt:

| Source | File | Why it breaks prefix reuse |
|---|---|---|
| `{workdir}` | `src/prompt.md` | one fresh fixture directory per benchmark cell |
| `{transcript_path}` | `src/prompt.md` | contains the session name |
| `Directory: {memory_dir}` | `src/memory.zig` | defaults to `<session dir>/memory` |
| `ok / uses` counts | `src/registry.zig` | increment after every bash call |

An [earlier experiment](zaif-cache-ab.md) moved all four into the **user
message**, which made the prompt cacheable but caused a +43%/+56.8% regression
on Qwen4-35B-A3B: paths in the user message were read as task instructions,
adding ~80% output tokens on T3/T5. The lesson was to keep the user message
clean and never put paths there.

## Changes tested

| ID | Change | Nature |
|---|---|---|
| **P0-1** | `registry.renderPrompt` prints command names only; `ok / uses` stay in the registry file and `zaif commands` | deterministic, zero behavior risk |
| **P1-2** | bash result marker `[exit N, 0.1s]` → `[exit N]`, matching the tool description in `src/provider.zig` and the repeat guard in `compact.zig` | deterministic, zero behavior risk |
| **P1-1** | shorten the transcript self-description in `src/prompt.md` from 5 lines to 2 | prompt edit, needs A/B |
| **P0-2** | remove `{workdir}`, `{transcript_path}` and `Directory: {memory_dir}` from the system prompt; inject `ZAIF_TRANSCRIPT` and `ZAIF_MEMORY_DIR` into bash's environment instead | prompt layout edit, needs A/B |

P0-2 is the untested alternative channel suggested by the earlier failure:
the user message stays completely clean (only the task), while the model can
still read `$ZAIF_TRANSCRIPT` and `$ZAIF_MEMORY_DIR` from bash.

## Method

6 tasks (T0–T5) × 3 repeats = 18 runs per arm, each from the same fixture
snapshot with an independent `git init`; upstream model forced to
`Qwen4-35B-A3B` with `reasoning_effort=low` through the neutral metering proxy.
Primary metric is `effective_cost_01 = uncached + 0.1×cached + output`;
guardrails are pass rate, requests, output tokens, bash calls, absolute `cd`,
`sed -i`, and the `[exit N]` marker format. Arms were run in crossed ABBA /
ABABBA order to dilute upstream prefix-cache warm-up and local-model variance.

## Results

| Arm | Runs | eff01 (α=0.1) | Tokens / passed task | Uncached input | Output | Requests | Pass |
|---|---:|---:|---:|---:|---:|---:|---:|
| `main` (`7e55f00`) ×2 | 36 | **36,999** | 4,470 | 27,362 | 4,808 | 52.5 | 36/36 |
| P0-1 + P1-2 ×3 | 54 | 36,949 | 4,443 | 27,260 | 4,909 | 53.0 | 54/54 |
| + P1-1 ×2 | 36 | 36,887 | 4,452 | 27,068 | 5,012 | 53.5 | 36/36 |
| **+ P0-2 ×2** | 36 | **29,569 (−20.1%)** | **4,132** | **19,509 (−28.7%)** | 5,080 | 53.5 | 36/36 |

First-turn uncached input dropped from **19,320 / 19,322** to **11,180 / 9,489**
(−46.5%); T0 fixed input dropped from **997 → 808** tokens (−19.0%); cache hit
rate rose from 63.5%–64.1% to 69.2%–74.2%. P0-2's two runs were also more
stable (29,457 / 29,680, ±0.4%) than the unchanged binary's own spread
(35,674–47,060 across three runs), so the improvement is well outside model
variance.

**P1-1 was rejected**: 36,887 vs 36,949 is inside the noise band, and trimming
the transcript identity text is not worth any product-semantics risk.

**P0-1 + P1-2 deterministic evidence**: `system_chars` no longer drifts from
the `ok / uses` counters (max 2,414 vs 2,513 on `main`), and all 34–37 bash
results carry `[exit N]` with no duration wobble, while `cd /abs` stays at 0
and pass rate stays 18/18. One unpatched run (`zaif-opt2`) produced 50 bash
calls, 3 `sed -i` and 7,228 output tokens with *unchanged code* — a useful
reminder that absolute token numbers on this local model vary widely and only
crossed arms are comparable.

### Final combined ABA verification

The shipped branch (P0-1 + P1-2 + P0-2) was verified in a final ABA round
against `main`:

| Run | eff01 (α=0.1) | Tokens / passed task | Uncached input | First-turn uncached | T0 input | Cache hit | Pass |
|---|---:|---:|---:|---:|---:|---:|---:|
| `final1` (shipped) | **25,120** | 3,880 | 15,235 | 7,240 | 808 | 76.5% | 18/18 |
| `final-base` (`main`) | 39,343 | 4,899 | 28,686 | 19,322 | 997 | 65.4% | 18/18 |
| `final2` (shipped) | 29,511 | 4,259 | 18,917 | 8,966 | 808 | 73.5% | 18/18 |

Mean shipped eff01 = **27,316** vs base 39,343 (−30.6%, within-run variance
included). Output tokens (4,915 / 5,356 vs 5,230) and requests (53 / 55 vs
56) stayed flat. T3 occasionally used BSD-incompatible `sed -i` (3 times per
run) and then recovered with a follow-up edit; T3 still passed all 3 repeats
in every arm, so this is model variance rather than a regression of the prompt
change.

### Why P0-2 works where the earlier experiment failed

- Paths are **removed from the system prompt**, not relocated into the user
  message; the user message still contains only the task.
- `ZAIF_TRANSCRIPT` and `ZAIF_MEMORY_DIR` are injected into bash's inherited
  environment in `src/agent/run.zig`, so transcript curation and memory notes
  remain reachable with `cat "$ZAIF_TRANSCRIPT"` / `$ZAIF_MEMORY_DIR`.
- Output tokens rose only ~5.7% (inside the ±20%–30% local-model variance),
  versus +79.8% in the rejected experiment; pass rate stayed 100%.

### Remaining cache drift

With P0-2, `system_chars` starts at a constant 1,960 and jumps to 2,173 at
T2#2 when `registry.promptNote` adds newly seen command names. First-turn cache
hits are therefore strongest until the registry grows. Freezing the registry
note too would make the prefix fully static, but it would remove a real
product feature ("commands that have paid off before") for a benchmark-only
gain, so we deliberately keep it. In a stable working directory the top-eight
command list converges and cache reuse persists.

## Verification

`zig fmt --check src/`, `zig build -Doptimize=ReleaseSafe`,
`zig test src/main.zig -lc` (219/219), `tools/scenarios/run.py` (all green),
`tools/ai-smoke/run.py` (the same 5 macOS `sandbox-exec` checks fail on `main`
and on this branch; Ubuntu CI covers them). Smoke assertions were updated to
require a path-free system prompt and to check `$ZAIF_TRANSCRIPT` /
`$ZAIF_MEMORY_DIR` inside bash.

## Reproduce

```bash
# Build base and patched binaries
git -C /path/to/zaif worktree add /tmp/zaif-base main
(cd /tmp/zaif-base && zig build -Doptimize=ReleaseSafe)
cp /tmp/zaif-base/zig-out/bin/zaif /tmp/zaif-base-bin
cp /path/to/zaif/zig-out/bin/zaif /tmp/zaif-patched-bin

# Crossed A/B
for spec in "z-cost-base:/tmp/zaif-base-bin" "z-cost-opt:/tmp/zaif-patched-bin" \
            "z-cost-opt2:/tmp/zaif-patched-bin" "z-cost-base2:/tmp/zaif-base-bin"; do
  rid="${spec%%:*}"; bin="${spec#*:}"
  ZAIF_BIN="$bin" python3 runner/bench.py --run-id "$rid" --tools zaif --repeats 3
  python3 report/analyze.py --run-id "$rid"
done
```

## 中文小结

zaif 的轮数与输出已是全场最低，继续降本的关键在每格首轮冷缓存。

- **P0-1**：命令注册表提示只列命令名，不再附带 `ok / uses` 动态计数；计数仍保留在 `zaif commands`。
- **P1-2**：bash 结束标记从 `[exit N, 0.1s]` 改为 `[exit N]`，去掉不可复现的耗时，与工具描述一致。
- **P1-1**（未采纳）：精简 transcript 自述段，有效成本无显著变化，收益在方差内。
- **P0-2**（采纳）：`{workdir}`、`{transcript_path}`、`Directory: {memory_dir}` 不再进入 system prompt，改由 bash 环境变量 `ZAIF_TRANSCRIPT` / `ZAIF_MEMORY_DIR` 提供；用户消息保持干净，避免重演此前「路径进用户消息导致 +43%/+56.8%」的覆辙。

交叉 A/B 共 10 组 180 次运行全部通过：P0-2 把有效成本 α=0.1 从 36,999 降到 29,569（**−20.1%**），首轮未缓存输入 −46.5%，T0 固定输入 997 → 808，输出与轮数无退化。剩余缓存漂移来自命令注册表的新增命令名；为了保留产品语义没有进一步移除。


---

## Post-merge seven-tool validation (`seven-tools-v2`)

After PR #12 merged into zaif `main` (`98cdf65`), we rebuilt a clean ReleaseSafe binary and reran the full seven-tool benchmark (6 tasks × 3 repeats = 126 cells, run ID `seven-tools-v2`). The previous `docs/baseline/` was archived to `docs/baseline-pre-pr12/`.

| Metric (zaif) | Previous `seven-tools` (pre-PR #12) | New `seven-tools-v2` (`98cdf65`) | Change (cross-run, indicative) |
|---|---:|---:|---:|
| Pass rate | 18/18 | **18/18** | — |
| T0 input tokens | 989 | **808** | −18.3% |
| Tokens / passed task | 4,408 | **4,112** | −6.7% |
| Uncached input (18 tasks) | 27,944 | **13,092** | −53.1% |
| Cache hit rate | 62.5% | **81.0%** | +18.5 pp |
| Effective cost α=0.1 | 37,415 (1.17× pi) | **23,825 (rank #1, pi = 1.21× zaif)** | −36.3% |
| Requests | 52 | 55 | +3 (path variance) |
| Output tokens | 4,812 | 5,155 | +7.1% |

Within the same `seven-tools-v2` run, `zaif` now ranks **#1 on both** raw tokens per passed task (4,112) and cache-weighted effective cost α=0.1 (23,825; `pi` 28,941, `Claude Code` 35,453). `pi` still has the lowest uncached input (8,806). Total spread `codebuddy / zaif` is 26.66× raw (109,648 vs 4,112) and 12.62× effective (`codebuddy` 300,649 vs `zaif` 23,825).

Behavioural checks on `zaif` in `seven-tools-v2`:
- Redundant `cd /abs/...` commands: **0** (PR #10 behaviour retained).
- `sed -i` appeared 4 times (3 initial T3 attempts with BSD-incompatible `\b`). Each initial attempt chained `grep` in the same command, which immediately showed `PRECISION` was still present and short-circuited `&& pytest`; the model switched to plain `s/PRECISION/.../` on the next turn. T3 passed 3/3 — the hint plus verification feedback converted a silent failure into a self-correcting turn rather than an unrecoverable error. The earlier `post-edit` run had 0 `sed -i` attempts, so prompt-hint adherence itself still has model variance.
- Cross-session `system_chars` variation comes from the shared `ZAIF_AI_DIR` accumulating registry entries and memory files *between* sessions; within a single `-p` session `task.zig` holds `system_prompt` fixed.

Reproduce:

```bash
cd /Users/nx3/ws_xfinal/zaif && git checkout 98cdf65 && zig build -Doptimize=ReleaseSafe
cd /path/to/HarnessLedger
ZAIF_BIN=/Users/nx3/ws_xfinal/zaif/zig-out/bin/zaif python3 runner/bench.py --run-id seven-tools-v2 --repeats 3 --timeout 300
python3 report/analyze.py --run-id seven-tools-v2
```
