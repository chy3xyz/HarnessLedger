# Moving the BSD `sed` fix from prompt advice to a tool-side hint (zaif PR #13)

[中文小结](#中文小结) · [zaif PR #13](https://github.com/chy3xyz/zaif/pull/13) (**merged** into `main` as `856496b`) · [previous cost A/B](zaif-cost-ab.md)

## Problem

PR #11 added a prompt preference ("prefer Python for multi-file replacements" on BSD/GNU differences), and on the `post-edit` rerun `sed -i` dropped to 0. But in the later `seven-tools-v2` baseline, **3 of 3** T3 runs still attempted `sed -i 's/\bPRECISION\b/DECIMAL_PLACES/g'` on macOS. BSD `sed` does not interpret `\b` as a word boundary, exits 0 without replacing, and those runs only recovered because a chained `grep` caught the leftover string.

Prompt advice is probabilistic. A tool-side observation is deterministic.

## Change

In `src/bash_tool.zig`, when the command contains both `sed` and `\b` **and** `builtin.os.tag == .macos`, zaif appends one line before the final exit marker:

```text
[hint] BSD sed does not treat \b as a word boundary and may exit 0 without changing files; use Python or plain text replacement.
[exit 0]
```

Design properties:

- **Zero cost for normal commands**: neither system prompt nor non-matching tool results grow.
- **macOS only**: GNU `sed` on Linux handles `\b` correctly; CI on Ubuntu is unaffected and unit tests pass `is_macos` explicitly to test both branches.
- **`[exit N]` stays last**: `compact.zig:stableOutput` strips the trailing exit line as before.
- **Non-blocking**: the command runs normally; the model gets an explicit diagnosis instead of a silent exit-0 no-op.

## Method

Crossed A/B on macOS against local `Qwen4-35B-A3B` (`reasoning_effort=low`) through the metering proxy. Both binaries were built from the same tree with only `bash_tool.zig` differing:

- Full 6-task regression: `sed-reg-base` (`main` `98cdf65`) and `sed-reg-opt` (branch) × 3 repeats = 18 cells each.
- Focused T3 ABBA: `optA` (8), `baseA` (8), `baseB` (8), `optB` (8) = 16 runs per variant.
- Combined T3 sample: **19 base runs vs 19 opt runs**, all **19/19 passing** (full regression 18/18 on both).

## Results

| T3 metric (mean per run unless noted) | base (19 runs) | opt (19 runs) | Change |
|---|---:|---:|---:|
| Pass rate | 19/19 | 19/19 | 0 |
| Runs emitting tool hint | 0/19 | **19/19** | deterministic |
| Runs attempting `sed` + `\b` | 18/19 | 19/19 | prompt did not stop attempt |
| Requests per run (mean / median) | 4.16 / 4 | 4.00 / 4 | −3.8% mean, median flat |
| Bash calls per run | 3.95 | **3.42** | **−13.4%** |
| Input tokens per run | 6,372 | **5,676** | **−10.9%** |
| Output tokens per run | 469 | **390** | **−16.8%** |
| Effective cost α=0.1 per run | 2,487 | **1,868** | **−24.9%** |

Per-arm T3 effective cost α=0.1:

| Arm | base | opt | Δ |
|---|---:|---:|---:|
| Full-regression block | 2,445 | 2,354 | −3.7% |
| Focused pair A | 2,295 | 1,867 | −18.7% |
| Focused pair B | 2,694 | 1,688 | −37.4% |

Full 6-task regression: `sed-reg-base` 18/18 pass, 52 requests, 3,829 tokens/passed, eff01 25,579; `sed-reg-opt` 18/18 pass, 53 requests, 3,966 tokens/passed, eff01 23,698.

## Interpretation and limits

- **What improved**: recovery cost after a wrong `sed` attempt — fewer follow-up bash commands and consistently lower T3 effective cost in all three crossed pairs, with 100% pass rate and zero impact on non-sed tasks.
- **What did not change**: the model still *attempts* `sed` with `\b` first (~95–100% of T3 runs), and median requests stayed at 4 in both groups.
- The −24.9% T3 effective-cost figure comes from small samples (19/arm) on a local model; direction is consistent across pairs, exact magnitude is not a guarantee.

## Reproduce

```bash
cd /path/to/HarnessLedger
ZAIF_BIN=/path/to/base/zaif python3 runner/bench.py --run-id sed-reg-base --tools zaif --repeats 3 --timeout 300
ZAIF_BIN=/path/to/opt/zaif  python3 runner/bench.py --run-id sed-reg-opt  --tools zaif --repeats 3 --timeout 300
ZAIF_BIN=/path/to/opt/zaif  python3 runner/bench.py --run-id sed-t3-optA --tools zaif --tasks T3 --repeats 8 --timeout 300
ZAIF_BIN=/path/to/base/zaif python3 runner/bench.py --run-id sed-t3-baseA --tools zaif --tasks T3 --repeats 8 --timeout 300
ZAIF_BIN=/path/to/base/zaif python3 runner/bench.py --run-id sed-t3-baseB --tools zaif --tasks T3 --repeats 8 --timeout 300
ZAIF_BIN=/path/to/opt/zaif  python3 runner/bench.py --run-id sed-t3-optB --tools zaif --tasks T3 --repeats 8 --timeout 300
```

---

## 中文小结

把「macOS 下 `sed` 别用 `\b`」从系统提示偏好改为 **bash 工具侧确定性回执提示**：只在 macOS 且命令同时含 `sed` 与 `\b` 时，在 `[exit N]` 之前追加一行提示。19 组 opt 运行 100% 触发提示；T3 通过率两组均 19/19，平均 bash 次数 −13.4%，T3 有效成本 α=0.1 均值 −24.9%（三对实验臂方向一致），但模型首次仍倾向尝试 `sed`，且轮数中位数不变（4）。PR 见 [#13](https://github.com/chy3xyz/zaif/pull/13)。
