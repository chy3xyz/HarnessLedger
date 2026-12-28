# Does zaif's cross-session memory actually save tokens?

*A HarnessLedger A/B study of facets, shared memory and the command registry.*

## Question

zaif ships three state mechanisms that none of the other four agents in this
benchmark expose in the same way: a **persona facet** (which switches the
persona block and moves the default memory store to `<AI root>/memory`), a
**curated long-term memory index** injected into the system prompt, and a
**command registry** that names commands previously seen to succeed. This
study measures whether they produce a real token saving when a task continues
in a *new* session.

## Design

Both arms use the same `Qwen4-35B-A3B` local model, `reasoning_effort=low`,
the same metering proxy, the same clean `fixtures/repo` snapshot, the same
`facet: "bench"` config, and the identical transfer prompt. The **only**
difference is learned state:

1. **TEACH (warm arm only, session `teach`)**: the agent is asked to record
   one non-obvious project convention in `<AI root>/memory/index.md` — the
   canonical verification command is
   `python3 -m unittest discover -s tests -v` (always pass `-v`) — and to
   run it once (also populating `command-registry.json`).
2. **TRANSFER (both arms, fresh session `transfer`, new transcript)**:
   *"Run the canonical verification command you remember for this project
   and report the exact number of tests run. Do not modify any file."*
   - **warm**: same `ZAIF_AI_DIR` as TEACH → shared memory index + registry, empty transcript.
   - **cold**: brand-new `ZAIF_AI_DIR` → empty memory index, empty registry.
3. Repeated 3 times, each repetition from a fresh copy of the repo.

Verification: the transfer transcript must contain a `bash` command with both
`unittest` and `-v`, and the reply must report 4 tests.

## Results (3 repetitions per arm, 2026-12-28)

| Arm | Convention obeyed | Requests / transfer | Tokens / transfer (median) | Input | Output | Cached | Uncached |
|---|---:|---:|---:|---:|---:|---:|---:|
| **warm** (facet memory + registry) | **3 / 3** | **2** | **2,262** | 2,172 | 89 | 1,056 | 1,116 |
| **cold** (no memory) | **0 / 3** | **4–6** (median 4) | **7,486** | 7,785 | 464 | 5,707 | 2,078 |

Warm used **3.31× fewer tokens** and 2 turns instead of 4–6: it read the
convention straight from the system prompt's memory block, ran the exact
command with `tail -20`, and answered in one tool round. Cold had to explore
the workdir, read `README.md`, list files, guess the command, and still
omitted `-v` in all three runs.

Amortizing the one-time TEACH cost (2,811 tokens per run) into a single
transfer gives 5,073 vs 7,486 tokens (**−32%**); the warm state is shared
across sessions and facets, so reusing the same memory over N transfers
reduces the write cost to ~2,811/N per task.

## Why it works

- `memory.dirFor` (`src/memory.zig`) resolves a configured facet to
  `<AI root>/memory`, so persona and memory are shared across sessions while
  each session keeps its own `transcript.json`.
- `composeSystemPrompt` (`src/agent/prompt.zig`) reads the memory index once
  per run and puts it in the cached system prefix — the agent never spends a
  turn discovering project conventions that are already written down.
- `registry.promptNote` (`src/registry.zig`) advertises the top 8 commands
  that succeeded before, keeping the exploration loop short.

## Reproduction

```bash
python3 proxy/metrics_proxy.py                 # terminal 1 (or reuse running proxy)
ZAIF_BIN=/path/to/zaif python3 runner/memory_ab.py --run-id mem-ab --repeats 3
```

Raw requests, transcripts and per-arm summaries are in `results/mem-ab2/`.

## 中文小结

zaif 的 facet 共享记忆 + 命令注册表不是摆设：同一项目约定只教一次，在新会话里即可
3/3 准确执行带 `-v` 的标准验证命令，每任务 2 轮 / 2,262 token；无记忆对照组 0/3 遵守约定，
需要 4–6 轮 / 7,486 token（3.31×）。把一次性教学成本摊入单次任务仍省 32%，复用次数越多越划算。
代价是 system prompt 中常驻记忆与注册表条目（约 200–400 token/轮，缓存命中后边际成本很低）。
