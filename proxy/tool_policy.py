#!/usr/bin/env python3
"""Optional request-side controls for controlled A/B experiments.

Activated per benchmark cell via state/active.json -> "tool_policy".
Policies never change the model, reasoning effort, task prompt, or tool
implementations; they only shrink the static prefix injected by a harness so
the causal cost of tool schemas / memory reminders can be measured.
"""

import re

MEMORY_RE = re.compile(r'<system-reminder data-role="memory">.*?</system-reminder>', re.S)

CORE4 = {"Bash", "Read", "Edit", "Write"}
BASH1 = {"Bash"}


def strip_memory_blocks(content):
    if isinstance(content, str):
        return MEMORY_RE.sub("", content)
    if isinstance(content, list):
        cleaned = []
        for block in content:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                text = MEMORY_RE.sub("", block["text"])
                if text.strip():
                    cleaned.append({**block, "text": text})
            else:
                cleaned.append(block)
        return cleaned
    return content


def apply(chat_req, policy):
    """Mutate a normalized chat-completions request according to `policy`."""
    if not policy or policy == "as-is":
        return chat_req
    parts = [p.strip() for p in policy.split("+")]
    if "codebuddy-core4" in parts:
        chat_req["tools"] = [t for t in (chat_req.get("tools") or [])
                             if t.get("function", {}).get("name") in CORE4]
    if "codebuddy-bash1" in parts:
        chat_req["tools"] = [t for t in (chat_req.get("tools") or [])
                             if t.get("function", {}).get("name") in BASH1]
    if "strip-memory" in parts:
        for msg in chat_req.get("messages") or []:
            if msg.get("role") == "user" and "content" in msg:
                msg["content"] = strip_memory_blocks(msg["content"])
    return chat_req
