# Case study: optimizing zaif with HarnessLedger

[中文小结](#中文小结) · [zaif PR #7](https://github.com/chy3xyz/zaif/pull/7)

## The finding

`zaif` 0.8.0 appended a changing `[harness] turn N | context ... | total in ... (cached ...) out ... | min elapsed` line to `transcript.json` as a `role: "user"` message after every turn. Because every field changes each turn, those telemetry messages accumulate in the prompt prefix and break the normal `tool → assistant` message sequence.

Sending that line to `stderr` instead of the transcript — a 2-file, +2/−5 line change — produced the following A/B result.

## A/B results

Method: `Qwen4-35B-A3B`, `reasoning_effort=low`, 6 tasks (T0–T5) × 3 repeats × 2 rounds (execution order swapped between rounds) = **36 runs per arm**, neutral metering proxy, fresh git snapshot per run.

| Arm | Pass | Tokens / passed task | Uncached input | Requests | T0 fixed input |
|---|---:|---:|---:|---:|---:|
| baseline (`main`) | 36/36 | 8,531.3 | 79,039 | 135 | 988 |
| **patched (PR #7)** | 36/36 | **6,667.0 (−21.9%)** | **67,137 (−15.1%)** | **126 (−6.7%)** | **971** |

An exploratory variant that also added portable multi-file editing guidance to the system prompt scored 6,647.8 (−22.1%), i.e. no meaningful extra gain, while altering model behaviour on T5. The PR therefore keeps only the minimal telemetry change.

## Reproduce

```bash
# Build baseline and patched binaries from chy3xyz/zaif
ZAIF_BIN=/path/to/zaif-base python3 runner/bench.py --run-id zaif-ab-base --tools zaif --repeats 3
ZAIF_BIN=/path/to/zaif-patched python3 runner/bench.py --run-id zaif-ab-patch --tools zaif --repeats 3
python3 report/analyze.py --run-id zaif-ab-base
python3 report/analyze.py --run-id zaif-ab-patch
```

## 中文小结

zaif 0.8.0 每轮把 `[harness] turn N ...` 遥测行作为 `user` 消息写进 transcript，字段每轮变化，既累积无用的输入 Token，又扰动前缀与工具消息序列。改为只输出到 stderr 后（2 文件、+2/−5 行），同口径两轮交叉 A/B（各 36 次、全部通过）显示：每通过任务 Token **8,531 → 6,667（−21.9%）**，非缓存输入 −15.1%，请求数 −6.7%，stdout / `life.log` / `meta.json` 遥测均保留。详见 [zaif PR #7](https://github.com/chy3xyz/zaif/pull/7)。
