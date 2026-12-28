#!/usr/bin/env python3
"""Protocol bridges for the HarnessLedger metering proxy.

Claude Code speaks Anthropic Messages (`/v1/messages`) and Codex CLI speaks
OpenAI Responses (`/v1/responses`). The local upstream is OpenAI Chat
Completions only. These bridges translate both protocols into the exact same
chat-completions request shape used by the other agents, so token accounting
stays upstream-measured and comparable across all tools.

Responses are translated back into the client's native format (including
streaming SSE for tool calls) while preserving upstream usage verbatim.
"""

import json
import time
import uuid


def _text_of(content):
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, dict):
                t = b.get("text") or b.get("content")
                if isinstance(t, str):
                    parts.append(t)
                elif isinstance(t, list):
                    parts.append(_text_of(t))
        return "\n".join(p for p in parts if p)
    return str(content)


# ---------------------------------------------------------------------------
# Anthropic Messages <-> OpenAI Chat Completions
# ---------------------------------------------------------------------------

def anthropic_to_chat(body):
    out = {"model": body.get("model"), "messages": []}
    sys_text = _text_of(body.get("system"))
    if sys_text:
        out["messages"].append({"role": "system", "content": sys_text})

    for m in body.get("messages") or []:
        role = m.get("role", "user")
        content = m.get("content")
        if isinstance(content, str):
            out["messages"].append({"role": role, "content": content})
            continue
        blocks = content if isinstance(content, list) else []
        if role == "user":
            # tool_result blocks must become individual OpenAI tool messages
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                bt = b.get("type")
                if bt == "tool_result":
                    out["messages"].append({
                        "role": "tool",
                        "tool_call_id": b.get("tool_use_id", ""),
                        "content": _text_of(b.get("content")),
                    })
                elif bt == "text":
                    out["messages"].append({"role": "user", "content": b.get("text", "")})
                elif bt == "image":
                    out["messages"].append({"role": "user", "content": "[image omitted in benchmark]"})
        elif role == "assistant":
            texts, calls = [], []
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                bt = b.get("type")
                if bt == "text":
                    texts.append(b.get("text", ""))
                elif bt == "tool_use":
                    calls.append({
                        "id": b.get("id") or ("call_" + uuid.uuid4().hex[:12]),
                        "type": "function",
                        "function": {
                            "name": b.get("name", ""),
                            "arguments": json.dumps(b.get("input") or {}, ensure_ascii=False),
                        },
                    })
            msg = {"role": "assistant"}
            joined = "\n".join(t for t in texts if t)
            if joined:
                msg["content"] = joined
            if calls:
                msg["tool_calls"] = calls
            if joined or calls:
                out["messages"].append(msg)

    tools = []
    for t in body.get("tools") or []:
        if isinstance(t, dict) and t.get("name"):
            tools.append({
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("input_schema") or {"type": "object", "properties": {}},
                },
            })
    if tools:
        out["tools"] = tools
    if body.get("max_tokens"):
        out["max_tokens"] = body["max_tokens"]
    return out


def chat_to_anthropic(resp, model, stream=False):
    """Return (content_type: str, body: bytes) in Anthropic Messages format."""
    choice = (resp.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    u = resp.get("usage") or {}
    in_tok = u.get("prompt_tokens", 0) or 0
    out_tok = u.get("completion_tokens", 0) or 0
    cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0
    finish = choice.get("finish_reason") or "stop"
    stop_reason = "tool_use" if finish == "tool_calls" else ("max_tokens" if finish == "length" else "end_turn")

    blocks = []
    text = msg.get("content")
    if text:
        blocks.append({"type": "text", "text": text})
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        raw_args = fn.get("arguments") or "{}"
        if isinstance(raw_args, str):
            try:
                parsed = json.loads(raw_args)
            except Exception:
                parsed = {}
        else:
            parsed = raw_args
        blocks.append({
            "type": "tool_use",
            "id": tc.get("id") or ("toolu_" + uuid.uuid4().hex[:12]),
            "name": fn.get("name", ""),
            "input": parsed,
        })
    if not blocks:
        blocks.append({"type": "text", "text": ""})

    usage = {
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "cache_read_input_tokens": cached,
        "cache_creation_input_tokens": 0,
    }
    message = {
        "id": "msg_" + uuid.uuid4().hex[:16],
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": blocks,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": usage,
    }
    if not stream:
        return "application/json", json.dumps(message, ensure_ascii=False).encode("utf-8")

    events = []
    events.append(("message_start", {"type": "message_start", "message": {
        **{k: v for k, v in message.items() if k != "content"},
        "content": [],
        "usage": {**usage, "output_tokens": 0},
    }}))
    for idx, b in enumerate(blocks):
        if b["type"] == "text":
            events.append(("content_block_start", {
                "type": "content_block_start", "index": idx,
                "content_block": {"type": "text", "text": ""},
            }))
            events.append(("content_block_delta", {
                "type": "content_block_delta", "index": idx,
                "delta": {"type": "text_delta", "text": b["text"]},
            }))
        else:
            events.append(("content_block_start", {
                "type": "content_block_start", "index": idx,
                "content_block": {"type": "tool_use", "id": b["id"], "name": b["name"], "input": {}},
            }))
            events.append(("content_block_delta", {
                "type": "content_block_delta", "index": idx,
                "delta": {"type": "input_json_delta", "partial_json": json.dumps(b["input"], ensure_ascii=False)},
            }))
        events.append(("content_block_stop", {"type": "content_block_stop", "index": idx}))
    events.append(("message_delta", {
        "type": "message_delta",
        "delta": {"stop_reason": stop_reason, "stop_sequence": None},
        "usage": {"output_tokens": out_tok},
    }))
    events.append(("message_stop", {"type": "message_stop"}))
    sse = "".join(f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n" for name, data in events)
    return "text/event-stream", sse.encode("utf-8")


# ---------------------------------------------------------------------------
# OpenAI Responses <-> OpenAI Chat Completions
# ---------------------------------------------------------------------------

def responses_to_chat(body):
    out = {"model": body.get("model"), "messages": []}
    inp = body.get("input")
    if isinstance(inp, str):
        out["messages"].append({"role": "user", "content": inp})
    elif isinstance(inp, list):
        for item in inp:
            if not isinstance(item, dict):
                continue
            it = item.get("type")
            if it == "message":
                role = item.get("role", "user")
                if role == "developer":
                    role = "system"
                if role not in ("system", "user", "assistant"):
                    role = "user"
                text = _text_of(item.get("content"))
                out["messages"].append({"role": role, "content": text})
            elif it == "function_call":
                fn = item.get("name", "")
                call_id = item.get("call_id") or ("call_" + uuid.uuid4().hex[:12])
                out["messages"].append({
                    "role": "assistant",
                    "tool_calls": [{
                        "id": call_id,
                        "type": "function",
                        "function": {"name": fn, "arguments": item.get("arguments") or "{}"},
                    }],
                })
            elif it == "function_call_output":
                out["messages"].append({
                    "role": "tool",
                    "tool_call_id": item.get("call_id", ""),
                    "content": _text_of(item.get("output")),
                })
            # reasoning / other items are not sent to the chat-completions upstream

    tools = []
    for t in body.get("tools") or []:
        if isinstance(t, dict) and t.get("type") == "function":
            fn = t.get("function") or t
            tools.append({
                "type": "function",
                "function": {
                    "name": fn.get("name", ""),
                    "description": fn.get("description", ""),
                    "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
                },
            })
    if tools:
        out["tools"] = tools
    if body.get("max_output_tokens"):
        out["max_tokens"] = body["max_output_tokens"]
    return out


def chat_to_responses(resp, model, stream=False):
    """Return (content_type: str, body: bytes) in OpenAI Responses format."""
    choice = (resp.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    u = resp.get("usage") or {}
    in_tok = u.get("prompt_tokens", 0) or 0
    out_tok = u.get("completion_tokens", 0) or 0
    finish = choice.get("finish_reason") or "stop"

    items = []
    text = msg.get("content")
    if text:
        items.append({
            "type": "message",
            "id": "msg_" + uuid.uuid4().hex[:16],
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": text, "annotations": []}],
        })
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        items.append({
            "type": "function_call",
            "id": "fc_" + uuid.uuid4().hex[:16],
            "call_id": tc.get("id") or ("call_" + uuid.uuid4().hex[:12]),
            "name": fn.get("name", ""),
            "arguments": fn.get("arguments") or "{}",
            "status": "completed",
        })
    if not items:
        items.append({
            "type": "message",
            "id": "msg_" + uuid.uuid4().hex[:16],
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": "", "annotations": []}],
        })

    response = {
        "id": "resp_" + uuid.uuid4().hex[:16],
        "object": "response",
        "created_at": int(time.time()),
        "status": "completed",
        "model": model,
        "output": items,
        "usage": {"input_tokens": in_tok, "output_tokens": out_tok, "total_tokens": in_tok + out_tok},
        "parallel_tool_calls": True,
        "tool_choice": "auto",
        "tools": [],
        "store": False,
    }
    if not stream:
        return "application/json", json.dumps(response, ensure_ascii=False).encode("utf-8")

    events = [
        ("response.created", {"type": "response.created", "response": {**response, "status": "in_progress", "output": []}}),
        ("response.in_progress", {"type": "response.in_progress", "response": {**response, "status": "in_progress", "output": []}}),
    ]
    for i, item in enumerate(items):
        events.append(("response.output_item.added", {
            "type": "response.output_item.added", "output_index": i, "item": item,
        }))
        if item["type"] == "message":
            events.append(("response.content_part.added", {
                "type": "response.content_part.added", "output_index": i, "content_index": 0,
                "part": {"type": "output_text", "text": "", "annotations": []},
            }))
            text = item["content"][0]["text"]
            events.append(("response.output_text.delta", {
                "type": "response.output_text.delta", "output_index": i, "content_index": 0,
                "item_id": item["id"], "delta": text,
            }))
            events.append(("response.output_text.done", {
                "type": "response.output_text.done", "output_index": i, "content_index": 0,
                "item_id": item["id"], "text": text,
            }))
            events.append(("response.content_part.done", {
                "type": "response.content_part.done", "output_index": i, "content_index": 0,
                "part": {"type": "output_text", "text": text, "annotations": []},
            }))
        events.append(("response.output_item.done", {
            "type": "response.output_item.done", "output_index": i, "item": item,
        }))
    events.append(("response.completed", {"type": "response.completed", "response": response}))
    sse = "".join(f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n" for name, data in events)
    return "text/event-stream", sse.encode("utf-8")
