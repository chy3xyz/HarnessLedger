# Adding Claude Code and Codex CLI: protocol bridges and fairness bounds

[中文小结](#中文小结) · [proxy/protocol_bridge.py](../proxy/protocol_bridge.py) · [proxy/metrics_proxy.py](../proxy/metrics_proxy.py)

## Why a bridge was needed

The first five agents all speak OpenAI Chat Completions to `127.0.0.1:8787/v1`. Two major CLIs do not:

| CLI | Native protocol | Endpoint | Streaming |
|---|---|---|---|
| Claude Code `2.1.358` | Anthropic Messages | `/v1/messages?beta=true` | SSE (`message_start`, `content_block_*`, `message_delta`) |
| Codex CLI `0.180.0` | OpenAI Responses (`wire_api = "responses"` is mandatory; `chat` was removed) | `/v1/responses` | SSE (`response.*`) |
| Local upstream | OpenAI Chat Completions | `/v1/chat/completions` | SSE or JSON |

`proxy/protocol_bridge.py` adds two stateless translators inside the neutral metering proxy. Both convert the client's native request into the **exact same chat-completions shape** as the other five agents, and convert the upstream reply back into the client's native format (including synthesized SSE for tool calls). Nothing is mocked: every task genuinely runs inside Claude Code / Codex CLI with their own tool loops and system prompts.

## What is translated, and what is not

| Direction | Mapping |
|---|---|
| Anthropic `system` blocks / `tools[].input_schema` | concatenated `system` message / OpenAI `function` schemas |
| Anthropic `tool_use` / `tool_result` blocks | OpenAI `assistant.tool_calls` / `role: "tool"` messages |
| Responses `input` (`message`, `function_call`, `function_call_output`) | OpenAI `messages` (`developer` → `system`), `tool_calls`, `tool` messages |
| Responses `tools[].function` | OpenAI `function` tools |
| Native `usage` returned to client | derived from upstream `prompt_tokens` / `completion_tokens` / `cached_tokens` |
| Anthropic-only / Responses-only control fields (`thinking`, `context_management`, `metadata`, `reasoning`, `include`, `prompt_cache_key`, `client_metadata`) | dropped before forwarding; `model` and `reasoning_effort=low` are enforced by the proxy for all seven tools |

The upstream is called **non-streaming** by the bridge so the full `usage` block is always present, and the native SSE stream is synthesized from that single verified response. The JSONL record written to `usage.jsonl` contains the upstream `usage` verbatim plus a new `protocol` field (`openai-chat`, `anthropic-messages`, `openai-responses`). Reports therefore compare the same quantity for all seven tools: **tokens actually consumed by the local model**, not vendor-reported costs.

## Configuration used for the two new tools

Control variables follow the existing policy (isolated HOME/config, MCP/skills/plugins/auto-memory disabled, clean git snapshot, identical task prompt).

| Tool | Adapter | Flags / config |
|---|---|---|
| `claude-code` | `adapters/claude_code_adapter.py` | `--bare` (skips hooks, LSP, plugin sync, attribution, auto-memory, background prefetches, keychain reads, CLAUDE.md auto-discovery), `--print`, `--effort low`, `--permission-mode bypassPermissions`, `--strict-mcp-config` with an empty MCP file, `--no-session-persistence`; `CLAUDE_CONFIG_DIR` isolated |
| `codex` | `adapters/codex_adapter.py` | `codex exec --ephemeral --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox --no-subagents --effort low`; isolated `CODEX_HOME` with `config.toml` pointing `model_providers.bench` at the proxy via `wire_api = "responses"` |

### Fairness bounds to keep in mind

1. **`--bare` makes Claude Code's baseline unusually small.** It removes hooks, auto-memory, CLAUDE.md discovery and plugin sync, so its T0 fixed input is a lower bound for a default Claude Code install. It is the right setting for isolating harness scaffolding cost under the same no-MCP / no-skills / no-memory rule used for the other six tools, but it is not a measurement of an out-of-the-box Claude Code setup.
2. **Codex keeps its full default developer prompt.** Codex's T0 input is dominated by its built-in developer instructions (~17.9k characters), which is a real part of its harness overhead.
3. **Translation preserves the model-visible tokens.** System text, tool descriptions, conversation history and tool outputs are passed through unchanged; only wire-format framing and non-model control fields are rewritten. Any difference in token count therefore comes from the CLI's own prompt/tool design and turn count, not from the bridge.

### Reproduce

```bash
npm install -g @anthropic-ai/claude-code@2.1.358 @openai/codex@0.180.0
python3 scripts/doctor.py
python3 proxy/metrics_proxy.py                       # terminal 1
python3 runner/bench.py --run-id seven-tools --repeats 3   # terminal 2
python3 report/analyze.py --run-id seven-tools
```

## 中文小结

Claude Code 走 Anthropic Messages API，Codex 0.180 强制走 OpenAI Responses API，而本地模型只提供 OpenAI Chat Completions。我们在中立计量代理中新增两个无状态协议桥（`proxy/protocol_bridge.py`），把两者转成与其余五个工具完全一致的 chat-completions 请求，并把响应（含工具调用的 SSE）转回原生格式；`usage.jsonl` 统一记录上游真实 `usage`，并新增 `protocol` 字段。公平性边界：Claude Code 使用 `--bare` 以对齐「禁用 MCP/skills/plugins/auto-memory」的统一口径，因此其 T0 固定输入可视为默认配置下的下界；Codex 保留完整默认 developer 提示。两者均经 6 任务 × 3 重复的无状态快照验证。
