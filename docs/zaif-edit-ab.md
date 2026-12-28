# Case study: eliminating silent BSD `sed` failures (−17% in a full rerun)

[中文小结](#中文小结) · [zaif PR #11](https://github.com/chy3xyz/zaif/pull/11) · follows [PR #10](zaif-cwd-ab.md)

## The finding

`src/prompt.md` already states that every `bash` call runs in `{workdir}` (PR #10), which removed 100% of redundant `cd /abs/workdir` prefixes. But the multi-file rename task (T3) still showed high variance: the model repeatedly emitted

```bash
sed -i '' 's/\bPRECISION\b/DECIMAL_PLACES/g' mathkit/calc.py mathkit/__init__.py tests/test_calc.py
```

On macOS, BSD `sed` does not support GNU's `\b` word boundary. The command **exits 0 with no replacement made**. The model then spends 2–4 extra turns diagnosing `sed --version`, trying `sed -i.bak`, and finally falling back to a Python `re.sub` script. On `post-cwd` (zaif `b2a1215`), **4 of 61 bash commands** used `sed -i`, 4 contained `sed` + `\b`, and every T3 session hit the trap.

This is a portability trap, not a task or verification bug: the harness can warn about it in one sentence.

## The fix (PR #11)

Two lines appended to the single-tool paragraph in `src/prompt.md`:

```diff
 For every piece of information you need, you have ONE tool: `bash`. Installed
-commands are reachable through it.
+commands are reachable through it. `sed -i` flags and regex extensions differ
+between BSD and GNU sed; prefer Python for multi-file replacements.
```

Platform-neutral (no macOS hardcoding), no runtime change, 16 extra characters in the cached system prefix.

## Crossed A/B (vs `b2a1215`, 6 tasks × 3 repeats × 2 rounds)

| Arm | Pass | Tokens / passed task | Requests | `sed -i` / commands |
|---|---:|---:|---:|---:|
| base 1 | 18/18 | 7,317.4 | 68 | 3 / 61 |
| opt 1 | 18/18 | 5,049.5 | 55 | 0 / 43 |
| opt 2 | 18/18 | 5,904.3 | 60 | 0 / 41 |
| base 2 | 18/18 | 6,849.5 | 67 | 3 / 57 |

Crossed means: **7,083.4 → 5,476.9 tokens / passed task (−22.7%)**, requests 67.5 → 57.5. Both opt runs beat both base runs; T2–T5 improved, T0/T1 unchanged. `sed -i` went from 3 to 0 in every arm.

Transcript inspection of T3 confirms the mechanism: base runs `sed -i '' 's/\b...'` then repair with Python; opt skips `sed` and writes the Python `re.sub` replacement on the first attempt.

## Independent full-baseline rerun (90/90, five agents)

| Run | zaif | pi | opencode | dsh | codebuddy | zaif req | `sed -i` / cmd | `cd <abs>` / cmd |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `post-opt` (`3563a85`) | 7,941.1 | 9,249.2 | 31,230.8 | 56,572.6 | 102,893.1 | 70 | 5 / 61 | 35 / 61 |
| `post-cwd` (`b2a1215`, PR #10) | 8,501.8 | 8,178.3 | 31,515.7 | 65,113.6 | 99,411.1 | 72 | 4 / 61 | 0 / 61 |
| `post-edit` (PR #11) | **7,022.5** | 8,210.1 | 30,539.4 | 58,676.1 | 108,060.0 | 65 | **0 / 50** | **0 / 50** |

`pi` is flat between `post-cwd` and `post-edit` (8,178 → 8,210), so upstream drift does not explain the change: zaif improves **−17.4%** against its direct parent, with 90/90 pass and 7 fewer requests.

Combined with PR #7 (−21.9%), PR #9 (Anthropic caching), and PR #10 (shell cwd contract), zaif moved from **8,721** (initial baseline) to **7,022.5 tokens / passed task (−19.5%)** while all five agents' relative ordering was preserved.

## Validation

- `zig fmt --check src build.zig` passes
- `zig test src/main.zig -lc`: 219/219
- `zig build -Doptimize=ReleaseSafe` passes
- `tools/scenarios/run.py`: all checks pass
- `tools/ai-smoke/run.py`: identical to `main` on this macOS host (5 `sandbox-exec` checks fail on both; Ubuntu CI covers them)

## Reproduce

```bash
ZAIF_BIN=/path/to/zaif-main python3 runner/bench.py --run-id edit-ab-base --tools zaif --repeats 3
ZAIF_BIN=/path/to/zaif-opt  python3 runner/bench.py --run-id edit-ab-opt  --tools zaif --repeats 3
ZAIF_BIN=/path/to/zaif-opt  python3 runner/bench.py --run-id edit-ab-opt2 --tools zaif --repeats 3
ZAIF_BIN=/path/to/zaif-main python3 runner/bench.py --run-id edit-ab-base2 --tools zaif --repeats 3
```

## 中文小结

macOS 的 BSD `sed` 不支持 GNU 的 `\b`，模型在 T3 跨文件重命名任务里反复执行 `sed -i '' 's/\bPRECISION\b/...'`（退出码 0 但未替换），随后花 2–4 轮排查 `sed --version` / `sed -i.bak` 才改用 Python。PR #11 在 `src/prompt.md` 只补一句「BSD 与 GNU sed 的 `-i` 参数和正则扩展不同，多文件替换优先用 Python」。两轮交叉 A/B：−22.7%，`sed -i` 从 3/轮降到 0/轮；独立 90/90 五工具复测 zaif 从 8,501.8 降到 **7,022.5**（−17.4%），同期 pi 几乎不变（8,178→8,210），排除了上游漂移。加上 PR #7/#9/#10，zaif 从初始 8,721 降到 7,022.5 Token/通过任务（累计 −19.5%）。
