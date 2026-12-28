# HarnessLedger · 中文文档

[English](README.md) | **中文**

**你的编码智能体，可能把 26.7 倍的 Token 花在了自己的框架上，而不是你的任务上。**

HarnessLedger 是一个可复现、口径中立的 AI 编码智能体 Token 效率基准：在**同一本地模型、同一任务、同一自动验收**下对照 zaif、pi、opencode、dsh、codebuddy、Claude Code CLI、Codex CLI 七款工具。所有请求统一经由一个本地计量代理转发，以服务商返回的 `usage` 为唯一记账口径，不依赖各工具自报的 `/cost` 或会话日志。

![结果对比](docs/results.svg)

> **一句话结论** — 6 个任务 × 3 次重复（126 次运行、100% 通过），总消耗相差 **26.66×**。差异几乎全部来自 **框架输入开销 × 请求轮数**：zaif 首轮只有 808 输入 Token、1 个工具；codebuddy 是 22,986、23 个工具。合并 [zaif PR #12](https://github.com/chy3xyz/zaif/pull/12) 后，zaif 同时拿到**总 Token（4,112）与缓存折算有效成本（α=0.1：23,825）双第一**，pi 的非缓存输入最低（8,806）。Claude Code 与 Codex 通过协议桥接入同一计量口径（见 [协议桥说明](docs/protocol-bridges.md)）。

---

## 核心结果

| 工具 | Token/通过任务 | 相对 zaif | T0 固定输入 | T0 工具数 | 缓存命中 | **非缓存输入** | **有效成本 α=0.1** | 耗时中位数 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **zaif** | **4,112** | **1.00×** | **808** | **1** | 81.0% | 13,092 | **23,825** | 2.84s |
| Claude Code | 7,552 | 1.84× | 1,174 | 3 | 87.2% | 16,455 | 35,453 | 2.73s |
| pi | 8,390 | 2.04× | 1,485 | 4 | 93.9% | **8,806** | 28,941 | 2.57s |
| Codex | 17,745 | 4.32× | 4,970 | 3 | 94.5% | 17,408 | 51,404 | 2.46s |
| opencode | 30,939 | 7.52× | 6,928 | 6 | 95.2% | 26,433 | 85,848 | 3.41s |
| dsh | 59,444 | 14.45× | 8,448 | 13 | 93.7% | 66,872 | 176,908 | 5.38s |
| codebuddy | 109,648 | 26.66× | 22,986 | 23 | 94.7% | 103,276 | 300,649 | 11.20s |

*测量环境：本地 `Qwen4-35B-A3B`（`reasoning_effort=low`），6 任务 × 3 重复，574 次计量请求（zaif `98cdf65`（PR #12）、Claude Code `2.1.358`、Codex `0.180.0`）。耗时受当轮主机负载影响，跨轮不可直接比较。原始数据见 [`docs/baseline/summary.json`](docs/baseline/summary.json) 与 [`detail.csv`](docs/baseline/detail.csv)；历史归档见 [`docs/baseline-pre-pr12/`](docs/baseline-pre-pr12/)（上一轮七工具基线）与 [`docs/baseline-initial/`](docs/baseline-initial/)（优化前 5 工具基线）。*

### 三个值得关注的发现

1. **框架开销是「每轮复付」的税，不是一次性成本。** System prompt 与工具 schema 每轮重发；23k 的输入前缀 × 5 轮 ≈ 115k 输入 Token，模型还没写代码就已经花掉了。Codex 是最直观的例子：输出 Token 全场最少（4,217），但默认 developer 提示使其 T0 固定输入高达 4,970。
2. **高缓存命中下要看有效成本，而非全额 Token。** 缓存命中率 81.0%–95.2%。非缓存输入 pi 最低（8,806），zaif 次之（13,092，较 PR #12 前的 27,944 大幅下降）。按 `有效成本 = 非缓存输入 + 0.1×缓存命中 + 输出`（示意系数）折算后，zaif 第一（23,825）、pi 为其 1.21×（28,941），codebuddy 从全额口径的 26.66× 降为相对最优有效成本的 **12.62×**。这一结果与 PR #12 前后交叉 A/B（有效成本 −20%～−31%，[研究](docs/zaif-cost-ab.md)）方向一致。
3. **要做同轮横向比较，不要跨轮比绝对值。** 上一轮七工具到本轮之间，codebuddy 无代码改动也从 105,490 变到 109,648（非缓存 66,269 → 103,276）；zaif 的 4,408 → 4,112 同时包含 PR #12 改动与路径方差。确定性指标上 zaif 冗余 `cd /abs` 仍为 0；T3 中出现的 `\b` 写法 `sed -i` 被同一命令内的 `grep` 当场检出未生效，模型下一轮自行改用普通替换/ Python 修复，18/18 通过。

### 排名在多文件工程任务上还成立吗？

在可选任务包 T6–T8 上（每工具 9 次，[完整研究与原始数据](docs/engineering-tasks.md)），答案是**部分变化**：

| 工具 | T6–T8 通过率 | Token/通过任务 | 有效成本 α=0.1 | 每请求非缓存输入 |
|---|---:|---:|---:|---:|
| zaif | 9/9 | **14,125** | 47,808（pi 的 1.09×） | 715 |
| pi | 9/9 | 22,540 | **43,707（最低）** | **259** |
| Claude Code | 9/9 | 24,411 | 54,959 | 379 |
| Codex | 9/9 | 45,202 | 68,961 | 372 |
| opencode | 9/9 | 73,757 | 102,555 | 328 |
| dsh | **8/9** | 191,480 | 229,069 | 486 |
| codebuddy | 9/9 | 228,650 | 280,946 | 791 |

- 缓存折算有效成本第一变为 **pi**（43,707 vs zaif 47,808）：pi 虽轮数更多（63 vs zaif 44 次请求），但每请求新增非缓存输入仅 259（zaif 715）。
- 在跨文件重命名 T6 上，Claude Code（中位 9,097）与 pi（9,340）比纯 bash 的 zaif（14,567）少用约 35% Token 且更快——工具匹配任务形态时专用工具确实有收益。大前缀工具（codebuddy、dsh）总 Token 仍为 zaif 的 13–16 倍。
---

## 为什么做这个基准

大多数榜单比的是**模型能力**或**最终代码正确性**。HarnessLedger 隔离的是另一个变量：**为了拿到同样的通过结果，智能体的脚手架本身要花多少 Token**。

| 设计 | 意义 |
|---|---|
| **中立计量代理** | 不信任各工具自报统计，逐请求原样记录 upstream `usage` 到 JSONL |
| **同一模型 / prompt / 快照** | 统一 OpenAI-compatible 端点，相同任务文本，每轮从干净 git 副本启动 |
| **自动验收，不靠主观打分** | 单元测试 + diff 范围 + 关键词断言；全部运行 100% 通过，只在通过样本间比较 Token |
| **辅助请求照实计入** | 标题生成等后台请求计入真实消耗，不静默丢弃 |
| **缓存感知指标** | 同时报告 `prompt_tokens` 与 `uncached_input`，避免缓存前缀扭曲结论 |
| **隔离运行态** | 每个工具独立 HOME / state / 配置，禁用 MCP、技能、插件与自动记忆 |
| **原生协议桥** | Claude Code 的 Anthropic Messages 与 Codex 的 OpenAI Responses 转译为同一上游调用，见 [协议桥说明](docs/protocol-bridges.md) |

```mermaid
flowchart LR
    R[Runner<br/>重置 git 快照] --> A[工具适配器<br/>zaif / pi / opencode / dsh / codebuddy / claude-code / codex]
    A --> P[计量代理<br/>127.0.0.1:8787<br/>openai-chat + Messages/Responses 桥]
    P --> U[上游 OpenAI 兼容模型<br/>127.0.0.1:8080]
    P --> J[(usage.jsonl<br/>upstream usage)]
    R --> V[verify.py<br/>测试 + diff 范围]
    J --> AN[analyze.py]
    V --> AN
    AN --> O[HTML / CSV / JSON 报告]
```

---

## 快速开始

需要 Python 3.10+、支持工具调用的 OpenAI 兼容本地模型端点，以及待对比的智能体 CLI。

```bash
git clone https://github.com/chy3xyz/HarnessLedger.git
cd HarnessLedger

# 1. 检查工具、上游模型与代理连通性
python3 scripts/doctor.py

# 2. 启动计量代理（终端 1）
python3 proxy/metrics_proxy.py

# 3. 运行基准（终端 2）
python3 runner/bench.py --run-id local --repeats 3

# 4. 生成报告
python3 report/analyze.py --run-id local
# -> report/local/report.html, detail.csv, summary.json
```

### 安装待测工具

| 工具 | 安装 | 校验 |
|---|---|---|
| zaif | `curl -fsSL https://raw.githubusercontent.com/chy3xyz/zaif/main/install.sh \| sh -s -- --dir ./bin` | `./bin/zaif --version` |
| pi | 参照 pi 项目安装说明 | `pi --version` |
| opencode | `npm install -g opencode-ai` | `opencode --version` |
| dsh | 参照 DeepSeek Harness 安装说明 | `dsh --version` |
| codebuddy | `npm install -g @tencent-ai/codebuddy-code` | `codebuddy --version` |
| Claude Code | `npm install -g @anthropic-ai/claude-code` | `claude --version` |
| Codex | `npm install -g @openai/codex` | `codex --version` |

只装要测的即可：`--tools zaif,pi` 只跑这两个；zaif 也可用 `ZAIF_BIN=/path/to/zaif` 指定。Claude Code 使用 `--bare`、Codex 使用 `--no-subagents`，以对齐统一的「禁 MCP / 技能 / 自动记忆」口径，边界见 [协议桥说明](docs/protocol-bridges.md)。

### 环境变量

| 变量 | 默认值 | 作用 |
|---|---|---|
| `BENCH_MODEL` | `Qwen4-35B-A3B` | 强制所有请求使用同一模型，保证公平 |
| `BENCH_FORCE_MODEL` | `1` | 设为 `0` 则允许各工具用自己的模型 |
| `BENCH_UPSTREAM_HOST` / `PORT` | `127.0.0.1` / `8080` | 上游 OpenAI 兼容端点 |
| `BENCH_UPSTREAM_KEY` | 空 | 上游 Bearer Token |
| `BENCH_REASONING_EFFORT` | `low` | 默认推理强度，设空则关闭 |
| `BENCH_PROXY_PORT` | `8787` | 计量代理监听端口 |
| `BENCH_PROXY` | `http://127.0.0.1:8787/v1` | 适配器连接的代理地址 |
| `BENCH_CONTEXT_WINDOW` / `BENCH_MAX_OUTPUT` | `131072` / `8192` | 声明的上下文与输出上限 |

---

## 任务集

| 编号 | 类型 | 内容 | 自动验收 |
|---|---|---|---|
| T0 | 基线 | 只回复 `OK`，不调用工具 | 输出含 `OK`、无文件改动；隔离固定开销 |
| T1 | 只读检索 | 定位函数并说明调用链 | 标准答案关键词集合 |
| T2 | 精确改动 | 指定文件加参数校验 | 单元测试 + diff 白名单 |
| T3 | 跨文件重构 | 重命名常量并同步所有引用 | 单元测试 + 禁止越界改动 |
| T4 | 排障 | 修复预置 bug | 隐藏回归测试 |
| T5 | 新功能 | 按 spec 新增 CLI 子命令 | 行为测试 + 文件白名单 |
| T6（可选） | 多文件重命名 | 重命名含 `__all__` 与 `getattr` 字符串引用 | 隐藏行为 + 零残留字符串 + diff 范围 |
| T7（可选） | 跨模块排障 | 修复税基、免邮门槛与优惠券上限三处耦合 bug | 5 组精确报价断言 + 仅改 `shopkit/` |
| T8（可选） | 跨文件新特性 | 在 5 个模块中新增 `refunded` 状态 | 状态迁移、营收排除、标签与单测 |

基准仓库 `fixtures/repo` 是一个自带 `unittest` 的极简 Python 包。每个用例开始前都会复制到干净目录并初始化新 git 仓库，杜绝状态泄漏。默认运行只跑 **T0–T5**。

T6–T8 通过 `fixtures/tasks/<TASK>/` **overlay 叠加**一个 13 模块的 `shopkit` 包（不改 T0–T5 快照）。运行方式：

```bash
python3 runner/bench.py --run-id eng --tasks T0,T6,T7,T8 --repeats 3
BENCH_TASKS=T0,T6,T7,T8 python3 report/analyze.py --run-id eng
```

---

## 指标口径

| 指标 | 计算式 | 含义 |
|---|---|---|
| `baseline_input` | T0 的 `prompt_tokens` | system prompt + 工具定义的固定成本 |
| `tokens_per_passed_task` | 总 `(input + output)` ÷ 通过数 | 核心效率指标 |
| `uncached_input` | `Σ(prompt_tokens − cached_tokens)` | 每轮真正新增的上下文计算量 |
| `cache_hit_rate` | `cached_tokens ÷ prompt_tokens` | 前缀稳定性 |
| `output_ratio` | `output_tokens ÷ total_tokens` | 花在生成上的预算占比 |
| `median_requests` | 单任务模型请求数 | 轮次效率 / 循环开销 |

---

## 复现已发布结果

```bash
export BENCH_MODEL=Qwen4-35B-A3B
export BENCH_REASONING_EFFORT=low
python3 proxy/metrics_proxy.py
python3 runner/bench.py --run-id seven-tools --repeats 3 --timeout 240
python3 report/analyze.py --run-id seven-tools
```

126 次运行全部通过（本轮 zaif 为 PR #12 合并后的 `98cdf65`）。`docs/baseline/` 保存了该次运行的归档数据；上一轮七工具基线保存在 `docs/baseline-pre-pr12/`。

---

## 扩展方式

- **新增工具**：在 `adapters/` 下新建 `<name>_adapter.py`，复用 `common.py` 的 `parse_args / base_env / execute / prompt_of`，把隔离配置写到 `args.state`，再在 `runner/bench.py` 与 `report/analyze.py` 的 `TOOLS` 中注册。详见 [CONTRIBUTING.md](CONTRIBUTING.md)。
- **新增任务**：放 `tasks/Tn.txt`，在 `tasks/verify.py` 加确定性检查器，并用 `--tasks Tn` 运行（默认清单为 `bench.py` 中的 `TASKS`）。大仓库任务可放 `fixtures/tasks/Tn/` overlay；新增验收需在 `scripts/test_verifiers.py` 补参考解正例与失败反例（CI 每次推送都会跑）。

---

## 目录结构

```text
HarnessLedger/
├── proxy/metrics_proxy.py      # 中立计量代理 + 协议路由
├── proxy/protocol_bridge.py    # Anthropic Messages / OpenAI Responses 协议桥
├── adapters/                   # 各工具隔离启动器与公共辅助
├── runner/bench.py             # 重置快照 → 执行 → 验收 → 记录
├── tasks/                      # T0..T5 任务与 verify.py
├── fixtures/repo/              # 带单元测试的极简基准仓库
├── configs/                    # 可移植的工具配置模板
├── report/analyze.py           # 汇总生成 HTML/CSV/JSON
├── docs/                       # 基线结果与图表
├── scripts/doctor.py           # 环境自检
└── results/ state/ bin/        # 运行产物（已 gitignore）
```

---

## 诚实的边界

- **单一模型、单一任务集**：刻画的是本地 35B-A3B 模型在短编码任务上的框架开销；换模型与业务负载请自行复跑。
- **缓存会掩盖总量差异**：务必同时看「非缓存输入」与「有效成本 α=0.1」；α 为示意折扣，不代表本地模型实际计费。
- **工具集故意不对等**：zaif 仅 1 个工具，codebuddy 有 23 个；本基准衡量的是 shell 友好任务上的脚手架开销，而非通用工程能力。可用 `--tool-policy` 隔离工具定义体积（[A/B 拆解](docs/codebuddy-tool-ab.md)）。
- **工具版本会漂移**：发布结果时请记录 CLI 版本与模型 revision。
- **默认无沙箱**：任务在一次性副本目录中执行，不要指向生产代码。

## 路线图

- [x] 长会话上下文衰减与压缩行为 — [反证](docs/zaif-p1-ab.md)
- [x] 跨会话记忆复用（zaif persona / memory / life.log）— [3.31× 节省](docs/zaif-memory-ab.md)
- [ ] 原生配置对照（各工具默认模型与真实费用）
- [x] Anthropic Messages / OpenAI Responses 客户端支持 — [协议桥说明](docs/protocol-bridges.md)
- [ ] 更多工具与多语言任务

## 实战案例

- [多文件工程任务 T6–T8：专用工具何时回本？](docs/engineering-tasks.md) — 13 模块 `shopkit` overlay；有效成本第一变为 pi，跨文件重命名 T6 上 Claude Code/pi 比 zaif 省约 35% Token，dsh 通过率降至 8/9。
- [从提示词建议到工具侧确定性回执：BSD `sed` 提示](docs/zaif-sed-hint-ab.md) — [PR #13](https://github.com/chy3xyz/zaif/pull/13)（已合并）仅在 macOS `sed`+`\b` 时在工具结果中追加提示：19/19 触发，T3 bash 次数 −13.4%、有效成本 −24.9%，通过率维持 19/19。
- [为什么收紧 zaif 的 bash 输出体积反而更贵（负结果 A/B）](docs/zaif-context-volume-ab.md) — 将 `tool_output_max_chars` 降到 4,000 / 2,500 字符使有效成本 α=0.1 反升 **18.6% / 18.3%**（缓存读便宜、重读轮贵）；切片阅读提示两个区组方向不一致，两条降本路线均未提 PR。
- [codebuddy 为何高达 23.9×：工具定义与记忆注入 A/B 拆解](docs/codebuddy-tool-ab.md) — 23 个工具 schema 占固定开销 16,528 / 22,719 Token（72.8%）；裁到 4 个工具总消耗 −58.7% 且 18/18 通过，剥离含路径的记忆提醒后非缓存输入 −71.2%。
- [纳入 Claude Code 与 Codex CLI：协议桥与公平性边界](docs/protocol-bridges.md) — 两种原生协议如何转译到同一上游记账口径，且不模拟智能体行为。
- [用 HarnessLedger 优化 zaif](docs/zaif-ab.md) — 将每轮遥测行移出 transcript 后，每通过任务 Token 下降 **21.9%**（[zaif PR #7](https://github.com/chy3xyz/zaif/pull/7)）。
- [为什么我们没有改 zaif 的默认压缩策略](docs/zaif-p1-ab.md) — 长会话与 40KB 大输出压力测试显示压缩阈值根本未触发；附可复跑的 `runner/long_session.py`。
- [zaif 的跨会话记忆真的省 Token 吗？](docs/zaif-memory-ab.md) — facet 共享记忆 + 命令注册表让新会话迁移任务从 7,486 降到 2,262 Token（**3.31×**），约定遵守率从 0/3 提升到 3/3。
- [zaif 的 prompt caching：一个已合并，一个被否决](docs/zaif-cache-ab.md) — [PR #9](https://github.com/chy3xyz/zaif/pull/9) 启用 Anthropic `cache_control`；把会话路径移入**用户消息**使系统提示跨会话不变，首轮多命中 13,248 Token，却因模型行为漂移使总 Token 上升 **43%–57%**，因此不提交。
- [zaif 有效成本降 20%：路径改走环境变量](docs/zaif-cost-ab.md) — [PR #12](https://github.com/chy3xyz/zaif/pull/12) 改用 bash 环境变量 `ZAIF_TRANSCRIPT` / `ZAIF_MEMORY_DIR`，并冻结注册表计数与 bash 退出标记；10 组交叉 A/B 共 180 次运行全通过，有效成本 α=0.1 降 **20.1%**（最终 ABA 降 30.6%）。
- [让 zaif 的 shell 契约明确化](docs/zaif-cwd-ab.md) — [PR #10](https://github.com/chy3xyz/zaif/pull/10) 消除了 100% 冗余 `cd /abs/workdir` 前缀（77/118 → 0/118）；交叉 A/B 显示 −31.2%，但独立全量复测表明确定性收益更小，其余是模型方差。
- [消除 BSD `sed` 静默失败](docs/zaif-edit-ab.md) — [PR #11](https://github.com/chy3xyz/zaif/pull/11) 增加一句可移植性提示；`sed -i` 归零，独立 90/90 复测中 zaif 下降 **17.4%**（8,502 → 7,023 Token/通过任务）。

## 贡献与许可

欢迎 Issue 与 PR，尤其欢迎新工具适配器、任务检查器与不同本地模型的复现报告。见 [CONTRIBUTING.md](CONTRIBUTING.md)。

[MIT](LICENSE) © 2026 chy3xyz
