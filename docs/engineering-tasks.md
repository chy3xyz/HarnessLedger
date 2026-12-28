# Beyond shell one-liners: a multi-file engineering task pack (T6–T8)

[中文小结](#中文小结) · [main seven-tool baseline](baseline/summary.json) · [tool-schema A/B](codebuddy-tool-ab.md)

## Why

The default T0–T5 suite is deliberately small and shell-friendly. That isolates
*harness overhead × turns*, but favours an agent with a single `bash` tool over
agents carrying `Read` / `Grep` / `Edit` tools. Reviewers reasonably asked whether
dedicated tools earn their token overhead once tasks involve searching and editing
across a larger codebase.

T6–T8 test that without changing T0–T5 or the published main baseline.

## Design

### Fixture overlays (no change to T0–T5)

`runner/bench.py` now supports per-task overlays:

1. Copy `fixtures/repo` into the cell's work directory.
2. If `fixtures/tasks/<TASK>/` exists, copy it on top (`dirs_exist_ok=True`).
3. Run `git init` and commit the combined snapshot as baseline.

Each overlay adds a 13-module `shopkit` package (~350 lines: `models`, `pricing`,
`discounts`, `tax`, `shipping`, `orders`, `reports`, `validators`, `config`,
`audit`, `dispatch`, `cli`, `__init__`) plus `tests/test_shopkit.py` (7 baseline
unit tests that all pass on the unmodified repo). `mathkit` and `tests/test_calc.py`
are untouched.

### Tasks and deterministic checks

| Task | Scenario | Deterministic verifier checks |
|---|---|---|
| **T6** | Rename `compute_shipping_fee` → `shipping_fee` across `shopkit/` and `tests/`, including `__all__` and a `getattr(shipping, "compute_shipping_fee")` lookup | Substring `compute_shipping_fee` absent from every `.py` in `shopkit/` and `tests/`; `shipping_fee` callable and returned by `dispatch.lookup_shipping_func()`; unit tests pass; diff only inside `shopkit/` and `tests/` |
| **T7** | Three coupled bugs on discounted orders: tax charged pre-discount, free-shipping threshold evaluated pre-discount, fixed `SAVE5` coupon exceeding a small subtotal | Exact `quote()` dicts on 5 cases (US % coupon crossing free-shipping threshold, small `SAVE5`, EU express %, VIP 20% × 1.25 capped rule unchanged); unit tests pass; diff only inside `shopkit/` |
| **T8** | Add `"refunded"` status across model constants, state machine, validator codes, report counters and CLI labels | `STATUSES` membership, transition matrix (`paid→refunded` only; `refunded` terminal), `validate_order` acceptance, `by_status["refunded"]` counted & excluded from revenue, `REFUNDED` label in CLI; unit tests pass; diff in `shopkit/` or `tests/` |

`scripts/test_verifiers.py` runs in CI on every push: untouched baselines must FAIL
for T6–T8, reference fixes must PASS, and partial fixes / out-of-scope edits / missed
string-literal renames must FAIL.

### Run setup

```bash
python3 runner/bench.py --run-id eng-tasks --tasks T0,T6,T7,T8 --repeats 3 --timeout 300
BENCH_TASKS=T0,T6,T7,T8 python3 report/analyze.py --run-id eng-tasks
```

- Model: local `Qwen4-35B-A3B`, `reasoning_effort=low`, neutral metering proxy.
- zaif binary: `98cdf65` (PR #12 merged; pre-PR #13). Claude Code `2.1.358`, Codex `0.180.0`.
- 4 tasks × 3 repeats × 7 tools = **84 cells** (12 per tool). T0 is included only as the
  fixed-prefix reference. `tokens_per_passed_task` follows the main convention:
  sum of tokens over all runs of those 3 tasks ÷ number of passed runs of those tasks.
- Raw archives: [`docs/engineering-tasks/summary.json`](engineering-tasks/summary.json),
  [`detail.csv`](engineering-tasks/detail.csv), [`cells.jsonl`](engineering-tasks/cells.jsonl).

## Results

### Overall (12 cells per tool)

83 / 84 cells passed (98.8%). dsh passed 11/12 overall (91.7%, failing one T7 cell);
all other tools passed 12/12.

### T6–T8 engineering cells only (9 runs per tool)

| Agent | T6–T8 pass | Tokens / passed task | vs zaif | Requests med. | Uncached input (sum) | Effective cost α=0.1 | Input / req | Uncached / req | Latency med. |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **zaif** | 9/9 | **14,125** | **1.00×** | **5.0** | 31,459 | 47,808 (1.09×) | 2,718 | 715 | 5.37s |
| pi | 9/9 | 22,540 | 1.60× | 7.0 | **16,323** | **43,707 (1.00×)** | 3,066 | **259** | 5.17s |
| Claude Code | 9/9 | 24,411 | 1.73× | 6.0 | 24,251 | 54,959 (1.26×) | 3,239 | 379 | **3.86s** |
| Codex | 9/9 | 45,202 | 3.20× | 6.0 | 22,315 | 68,961 (1.58×) | 6,628 | 372 | 4.70s |
| opencode | 9/9 | 73,757 | 5.22× | 10.0 | 26,584 | 102,555 (2.35×) | 8,027 | 328 | 7.85s |
| dsh | **8/9** | 191,480 | 13.56× | 15.0 | 67,056 | 229,069 (5.24×) | 10,975 | 486 | 9.50s |
| codebuddy | 9/9 | 228,650 | 16.19× | 9.0 | 60,122 | 280,946 (6.43×) | 26,769 | 791 | 17.12s |

### Per-task medians (median of 3 runs)

| Task | zaif | pi | Claude Code | Codex | opencode | dsh | codebuddy |
|---|---:|---:|---:|---:|---:|---:|---:|
| T6 tokens med. | 14,567 | **9,340** | **9,097** | 29,406 | 38,027 | 154,688 | 193,820 |
| T7 tokens med. | **15,973** | 26,810 | 18,578 | 43,592 | 78,390 | 105,274 | 235,098 |
| T8 tokens med. | **12,585** | 33,344 | 46,751 | 57,357 | 97,474 | 215,804 | 251,907 |

On T6 median requests were: pi **4**, zaif **5**, Claude Code **5**, Codex **5**, opencode 6, codebuddy 7, dsh 15.
On T6 median latency: pi **2.2s**, Claude Code **2.6s**, Codex 3.3s, zaif 5.8s.

The single failure was `dsh` on `T7 #3`: it fixed the shipping threshold and coupon
cap but left tax on the pre-discount subtotal (`tax: 8.0` instead of `7.2` on the
subtotal-100 `SAVE10` case).

## What changed relative to T0–T5

1. **Cache-weighted effective cost leadership flips from zaif to pi.** On T0–T5
   (`seven-tools-v2`), zaif led `eff01` (23,825 vs pi 28,941). On T6–T8, pi leads
   (43,707 vs zaif 47,808) and also has the lowest uncached input (16,323 vs 31,459).
2. **Fewer turns ≠ fewer new tokens.** zaif still makes the fewest requests on T6–T8
   (44 total vs pi's 63 and Claude Code's 64), and its average input per request is
   low (2,718). But its **uncached input per request is 715 — 2.8× pi's 259** (and
   above Claude Code's 379). Interpretation: pi and Claude Code's targeted
   `Read`/`Grep` calls return smaller, cache-friendlier increments per turn, whereas
   zaif's bash-only exploration adds bulkier outputs that fall behind the cached
   prefix. (Mechanism inferred from usage accounting; individual tool-call payloads
   for other agents are not intercepted by the proxy.)
3. **Dedicated tools win on the right task shape.** On T6 (cross-file symbol rename
   including `__all__` and `getattr` string lookup), Claude Code (9,097 median tokens)
   and pi (9,340) use ~35% fewer median tokens than bash-only zaif (14,567), and run
   ~2.5× faster by median latency. On T7 and T8 zaif has the lowest median tokens.
4. **Large fixed prefixes still dominate at scale.** codebuddy and dsh remain
   13–16× zaif in tokens per passed task because their ~23k / ~8.4k prefixes are
   re-sent over 9–15+ turns. Even on longer tasks, tool-schema volume matters.

## Fairness limits

- `shopkit` is ~350 lines — larger than `mathkit` (~70 lines), but still much smaller
  than a production repository. It tests multi-file coordination, not repo-scale navigation.
- Only 3 repeats per task: a 9/9 vs 8/9 difference is suggestive, not statistically decisive.
- Same fixed execution order as other runs; cross-run comparisons remain indicative only.

---

## 中文小结

新增 `shopkit` 多文件任务 T6–T8（通过 `fixtures/tasks/<TASK>/` overlay 叠加，不改动 T0–T5 快照），并用 CI 自测保证验收器不误放/不误杀。84 格中 83 格通过（dsh 在 T7 漏改税基 1 次，其余 6 工具全过）。

与 T0–T5 相比结论发生了有意义的变化：
- **有效成本第一易主**：α=0.1 有效成本 pi 最低（43,707），zaif 次之（47,808），Claude Code 第三（54,959）。
- **zaif 轮数最少但单轮新增上下文更大**：zaif 共 44 次请求（pi 63 次），但每请求非缓存输入 715 Token，是 pi（259）的 2.8 倍。
- **专用工具在匹配场景下确实省钱省时间**：在跨文件重命名 T6 上，Claude Code（中位 9,097）与 pi（9,340）总 Token 比 zaif（14,567）低约 35%，耗时也显著更短。
- codebuddy / dsh 因庞大前缀仍在 Token 总量上高出 13–16 倍。

### 后续验证：限制 bash 输出体积能否追回 pi 的有效成本优势？

不能。针对上述「每轮非缓存输入 715 vs 259」做的两组交叉 A/B（各 24 运行/臂）均被证据否决：把 `tool_output_max_chars` 收紧到 4,000 / 2,500 字符反而使 eff01/run **上升 18.6% / 18.3%**（截断省的是 0.1× 的缓存读，丢掉上下文却换来 1× 的重读新轮）；注入「优先 `grep -n`/`sed -n` 切片」提示总体仅 −4.2% 且两个交叉区组方向相反（+7.0% / −14.5%）。完整数据见 [zaif-context-volume-ab.md](zaif-context-volume-ab.md)。
