# Case study: making zaif's shell contract explicit (−31% tokens)

[中文小结](#中文小结) · [zaif PR #10](https://github.com/chy3xyz/zaif/pull/10)

## The finding

`bash_tool.run` in `src/bash_tool.zig` already spawns `bash -lc` with `.cwd = workdir`. Every call starts in the working directory — `cd <workdir> && ...` is unnecessary by construction.

The system prompt, however, said only:

> Your shell starts in `{workdir}`. Run your commands there and keep your changes inside it unless asked otherwise.

On the 90-run `post-opt` baseline (18 zaif sessions, 118 bash calls), **77 commands (65%)** began with `cd /abs/path/to/work/... &&`, averaging **288 extra characters per command** (~70–90 tokens). Because those prefixes enter the transcript and are re-sent on every subsequent turn, the cost compounds with task length. On the multi-file rename task (T3), the model also spent turns checking `pwd` / `git status` before editing.

This is a prompt-contract mismatch, not a model-capability problem: nothing in the harness required the `cd`.

## The fix (PR #10)

Two lines in `src/prompt.md`:

```diff
-Your shell starts in `{workdir}`. Run your commands there and keep your
-changes inside it unless asked otherwise.
+Every `bash` call already runs in `{workdir}`; use relative paths directly and
+do not `cd` into it. Keep your changes inside it unless asked otherwise.
```

No runtime changes, no new config, no provider-specific behavior. The wording now states what `bash_tool.run` actually does.

## Crossed A/B (6 tasks × 3 repeats × 2 rounds, local `Qwen4-35B-A3B`)

| Arm | Pass | Tokens / passed task | Requests | Output | `cd <abs>` / commands |
|---|---:|---:|---:|---:|---:|
| base 1 (`3563a85`) | 18/18 | 8,220.9 | 68 | 10,726 | 40 / 61 |
| opt 1 (`567d785`) | 18/18 | 5,674.7 | 60 | 6,427 | 0 / 43 |
| opt 2 (`567d785`) | 18/18 | 5,040.6 | 56 | 5,403 | 0 / 41 |
| base 2 (`3563a85`) | 18/18 | 7,348.7 | 66 | 8,345 | 37 / 57 |

Crossed means (base vs opt):

| Metric | Base | Opt | Delta |
|---|---:|---:|---:|
| Tokens / passed task | 7,784.8 | **5,357.6** | **−31.2%** |
| Uncached input | 35,040 | 30,554 | −12.8% |
| Output tokens | 9,536 | 5,915 | −38.0% |
| Requests (18 tasks) | 67 | 58 | −13.4% |
| `cd <abs>` commands | 77 / 118 | **0 / 84** | −100% |

Both opt runs beat both base runs; 18/18 pass in every arm. The gain is concentrated in T3 (cross-file rename): **23.5 → 14.0 requests**, 69,352 → 26,568 tokens across 3 tasks. T0/T1 are unchanged (one-shot tasks), T2/T5 are within run-to-run noise.

Transcript inspection confirms the improvement is legitimate, not a verification loophole: the optimized T3 run still explores the repo, reads the three files, attempts a replacement, corrects it with Python, and verifies tests — simply with relative paths and without redundant `cd` / `pwd` / `git status` turns.

### Honesty check: independent full-baseline rerun

A separate 90/90 five-agent benchmark (`post-cwd`, run ~30 minutes after the A/B) does **not** reproduce the full −31.2%:

| Run | zaif | pi | opencode | dsh | codebuddy |
|---|---:|---:|---:|---:|---:|
| `post-opt` (main `3563a85`) | 7,941.1 | 9,249.2 | 31,230.8 | 56,572.6 | 102,893.1 |
| `post-cwd` (PR #10) | 8,501.8 | 8,178.3 | 31,515.7 | 65,113.6 | 99,411.1 |

All five agents drifted by 5–15% between the two runs, so the crossed A/B's large delta includes substantial model behavioural variance. What is deterministic in **both** runs: `cd <abs>` commands went **35/61 → 0/61** in the full baseline (and 77/118 → 0/118 in the A/B), while the prompt grew by 16 characters.

Transcript inspection of `post-cwd` T3 shows the real remaining waste: the model issues `sed -i '' 's/\bPRECISION\b/DECIMAL_PLACES/g'`, which fails on macOS BSD `sed` (no `\b`), then spends 2–4 turns diagnosing `sed --version`, trying `sed -i.bak`, and finally falling back to Python. That failure occurs with or without the `cd` fix and dominates T3's variance — addressed separately in [`docs/zaif-edit-ab.md`](zaif-edit-ab.md).

Conclusion: the PR is a correct, zero-risk alignment of the prompt with `bash_tool.run`'s actual `.cwd = workdir` contract, but **−31.2% should be read as an upper bound from one crossed A/B, not a guaranteed deterministic saving**.

## Validation

- `zig fmt --check src build.zig` passes
- `zig test src/main.zig -lc`: 219/219
- `zig build -Doptimize=ReleaseSafe` passes
- `tools/scenarios/run.py`: all checks pass
- `tools/ai-smoke/run.py`: identical to `main` on this macOS host (5 `sandbox-exec` checks fail on both due to the host's sandbox restrictions; Ubuntu CI covers them)

## Reproduce

```bash
ZAIF_BIN=/path/to/zaif-main python3 runner/bench.py --run-id cwd-ab-base --tools zaif --repeats 3
ZAIF_BIN=/path/to/zaif-opt  python3 runner/bench.py --run-id cwd-ab-opt  --tools zaif --repeats 3
ZAIF_BIN=/path/to/zaif-opt  python3 runner/bench.py --run-id cwd-ab-opt2 --tools zaif --repeats 3
ZAIF_BIN=/path/to/zaif-main python3 runner/bench.py --run-id cwd-ab-base2 --tools zaif --repeats 3
```

## 中文小结

`bash_tool.run` 每次调用都已经把 `.cwd` 设为 `workdir`，但 `src/prompt.md` 只写了「Your shell starts in `{workdir}`」，导致模型在 118 条命令里给 77 条加上 `cd /abs/work/... &&`（平均多 288 字符），且这些前缀随 transcript 每轮重发。PR #10 只改两行提示，明确「每次 bash 调用已在 workdir，直接用相对路径，不要 cd」。两轮交叉 A/B：Token/通过任务从 7,784.8 降到 5,357.6（**−31.2%**），18/18 全通过，`cd <abs>` 从 77/118 降到 0/84，输出 Token −38%，轮数 67 → 58。但独立 90/90 五工具复测中 zaif 为 8,501.8（对比 7,941.1），其余四个工具也同步漂移 5–15%，说明 −31.2% 混入了模型行为方差，应视为 A/B 上界而非确定性收益。两次复测中确定成立的是 `cd <abs>` 归零（全量 35/61 → 0/61）。T3 剩余浪费来自 macOS BSD `sed` 不支持 `\b` 导致的 2–4 轮修复，见 [`docs/zaif-edit-ab.md`](zaif-edit-ab.md)。
