# Case study: why we did NOT change zaif's default compaction

*Follow-up to [zaif PR #7](https://github.com/chy3xyz/zaif/pull/7) and [the first A/B study](zaif-ab.md).*

After PR #7 removed per-turn meter lines from the transcript (-21.9% tokens per passed task over 72 runs), we asked whether zaif's next easy win was its permissive default limits in `src/config.zig`:

| Setting | Current default | Candidate P1 |
|---|---|---|
| `tool_output_max_chars` | `40_000` | `12_000` |
| `compact_at_window_fraction` | `0` (never) | `0.5` |
| `compact_over_tokens` | `0` (never) | `0` |

Short tasks (T0–T5) never produce tool outputs above 3 KB, so they cannot evaluate P1. We therefore added a **long-session stress benchmark** to HarnessLedger (`runner/long_session.py`): six sequential stages in one continuous zaif session and one workdir, with `context_window=16000` so the 0.5 threshold becomes 8K tokens and compaction is actually reachable.

## Results

| Scenario | Arm | Sessions | Pass | Tokens / session | Requests | `chars elided` |
|---|---|---:|---:|---:|---:|---:|
| Long session (6 stages) | baseline | 6 | 6/6 | 58,615 | 124 | 0 |
| Long session (6 stages) | P1 | 6 | 6/6 | 60,976 (+4.0%) | 129 | 0 |
| Big-output (40 KB `data/big.log`, 3 sessions/arm) | baseline | 3 | 3/3 | 41,106 | 47 | 0 |
| Big-output (40 KB `data/big.log`, 3 sessions/arm) | P1 | 3 | 3/3 | 40,916 (-0.5%) | 47 | 0 |

**Compaction never fired in either arm.** In the long-session case the largest context observed was 4,400 tokens, below the 8K trigger. In the big-output case the model piped `cat -n data/big.log | tee inventory.txt` through `wc -l` / `head -3` / `tail -3` instead of printing 40 KB into the tool result, so no tool output ever exceeded 1,024 chars. The +/-4% differences are run-to-run sampling noise, not a treatment effect.

## Conclusion

`compact_at_window_fraction = 0` and `tool_output_max_chars = 40_000` are **deliberate pressure valves, not misconfigurations**. The model already avoids large tool results on its own, and eliding old output carries a real risk of making the model re-run commands to recover the middle. We did **not** open a PR for P1.

This is a useful negative result for benchmark design: a proposed harness optimization must first be shown to *trigger* on the workload before its A/B numbers mean anything. HarnessLedger now ships the long-session runner so others can check compaction under their own models and prompts.

## Reproduce

```bash
python3 proxy/metrics_proxy.py &
python3 runner/long_session.py --run-id ls-base --zaif-bin /path/to/zaif \
  --repeats 3 --config-json '{"context_window":16000}'
python3 runner/long_session.py --run-id ls-p1 --zaif-bin /path/to/zaif-p1 \
  --repeats 3 --big-log --config-json '{"context_window":16000,"tool_output_max_chars":12000,"compact_at_window_fraction":0.5}'
```

## 中文小结

P1（默认把工具输出截断到 12K、上下文过半自动压缩）在长会话与大输出压力下**均未触发压缩**：模型会自己用 `wc -l` / `head` / `tail` 避免把 40KB 塞进工具输出，上下文峰值 4,400 tokens 低于 8K 阈值。两臂差异在 ±4% 噪声内，因此不给 zaif 提 P1 PR。zaif 默认「不主动压缩」是合理设计，而非疏漏。PR #8 则修复了 PR #7 合并后离线 smoke 测试的断言不同步问题。
