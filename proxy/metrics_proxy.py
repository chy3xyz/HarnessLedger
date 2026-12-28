#!/usr/bin/env python3
"""Local OpenAI-compatible metering proxy for HarnessLedger.

Every agent points at http://127.0.0.1:8787/v1. Each request is recorded with
the upstream usage block before being forwarded to the target model endpoint
(default: http://127.0.0.1:8080/v1). This makes token accounting independent
of each agent's own reporting format.

Environment variables:
    BENCH_PROXY_PORT       Port to listen on (default: 8787)
    BENCH_UPSTREAM_HOST    Upstream host (default: 127.0.0.1)
    BENCH_UPSTREAM_PORT    Upstream port (default: 8080)
    BENCH_UPSTREAM_KEY     Upstream bearer token (optional)
    BENCH_MODEL            Model id to force for all agents (default: Qwen4-35B-A3B)
    BENCH_FORCE_MODEL      Set to 0 to pass through the agent's model id
    BENCH_REASONING_EFFORT Default reasoning_effort if absent (empty to disable)
    BENCH_PROXY_VERBOSE    Set to 1 to log proxy access lines
"""

import http.client
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from protocol_bridge import (
    anthropic_to_chat, chat_to_anthropic, responses_to_chat, chat_to_responses,
)
from tool_policy import apply as apply_tool_policy

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM_HOST = os.environ.get("BENCH_UPSTREAM_HOST", "127.0.0.1")
UPSTREAM_PORT = int(os.environ.get("BENCH_UPSTREAM_PORT", "8080"))
LISTEN_PORT = int(os.environ.get("BENCH_PROXY_PORT", "8787"))
UPSTREAM_KEY = os.environ.get("BENCH_UPSTREAM_KEY") or os.environ.get("QWEN4_LOCAL_API_KEY", "")
FORCE_MODEL = os.environ.get("BENCH_MODEL", "Qwen4-35B-A3B")
FORCE_MODEL_ENABLED = os.environ.get("BENCH_FORCE_MODEL", "1") != "0"
FORCE_REASONING = os.environ.get("BENCH_REASONING_EFFORT", "low")
LOCK = threading.Lock()


def active_context():
    try:
        return json.loads((ROOT / "state" / "active.json").read_text())
    except Exception:
        return {"run_id": "unknown", "tool": "unknown", "task_id": "unknown", "repeat": 0}


def log_usage(record):
    ctx = active_context()
    record.update({k: ctx.get(k) for k in ("run_id", "tool", "task_id", "repeat")})
    out_dir = ROOT / "results" / str(record.get("run_id", "unknown"))
    out_dir.mkdir(parents=True, exist_ok=True)
    with LOCK:
        with (out_dir / "usage.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if os.environ.get("BENCH_PROXY_VERBOSE"):
            sys.stderr.write("[proxy] " + (fmt % args) + "\n")

    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.rstrip("/") in ("/health", "/v1/health"):
            self._send_json(200, {"ok": True, "upstream": f"{UPSTREAM_HOST}:{UPSTREAM_PORT}"})
            return
        if self.path.endswith("/models") or self.path == "/models":
            self._proxy(models_only=True)
            return
        self._send_json(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if "/chat/completions" in path or path.endswith("/completions"):
            self._proxy()
            return
        if path.endswith("/messages"):
            self._bridged("anthropic-messages")
            return
        if path.endswith("/responses"):
            self._bridged("openai-responses")
            return
        self._send_json(404, {"error": "not found: " + self.path})

    def _read_body(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else None
        except Exception:
            parsed = None
        return raw, (parsed if isinstance(parsed, dict) else None)

    def _normalize(self, body):
        body = dict(body or {})
        if FORCE_MODEL_ENABLED:
            body["model"] = FORCE_MODEL
        if FORCE_REASONING and "reasoning_effort" not in body:
            body["reasoning_effort"] = FORCE_REASONING
        policy = active_context().get("tool_policy", "")
        return apply_tool_policy(body, policy)

    def _call_upstream(self, body, models_only=False):
        out = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else b""
        target = "/v1/models" if models_only else "/v1/chat/completions"
        t0 = time.time()
        conn = http.client.HTTPConnection(UPSTREAM_HOST, UPSTREAM_PORT, timeout=900)
        headers = {"Content-Type": "application/json"}
        if UPSTREAM_KEY:
            headers["Authorization"] = "Bearer " + UPSTREAM_KEY
        try:
            conn.request("GET" if models_only else "POST", target, body=None if models_only else out, headers=headers)
            resp = conn.getresponse()
            status = resp.status
            ctype = resp.getheader("Content-Type", "application/json")
            captured = resp.read()
            usage = None
            if "text/event-stream" in (ctype or ""):
                for line in captured.decode("utf-8", errors="ignore").splitlines():
                    if line.startswith("data: ") and '"usage"' in line:
                        try:
                            obj = json.loads(line[6:])
                            if obj.get("usage"):
                                usage = obj["usage"]
                        except Exception:
                            pass
            elif captured:
                try:
                    usage = json.loads(captured.decode("utf-8")).get("usage")
                except Exception:
                    pass
            return status, captured, ctype, int((time.time() - t0) * 1000), usage
        finally:
            conn.close()

    def _send_bytes(self, status, ctype, captured):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(captured)))
        self.send_header("Connection", "close")
        self.end_headers()
        if captured:
            self.wfile.write(captured)
            self.wfile.flush()

    def _log(self, status, elapsed_ms, raw, chat_req, usage, protocol):
        msgs = chat_req.get("messages") or []
        system_chars = sum(len(str(m.get("content", ""))) for m in msgs if m.get("role") == "system")
        log_usage({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "status": status,
            "latency_ms": elapsed_ms,
            "protocol": protocol,
            "stream": bool(chat_req.get("stream")),
            "request_model": chat_req.get("model"),
            "messages": len(msgs),
            "tools": len(chat_req.get("tools") or []),
            "tool_policy": active_context().get("tool_policy", ""),
            "system_chars": system_chars,
            "prompt_chars": len(raw),
            "usage": usage or {},
        })

    def _proxy(self, models_only=False):
        raw, body = self._read_body()
        if models_only:
            try:
                status, captured, ctype, elapsed_ms, _ = self._call_upstream(None, models_only=True)
                self._send_bytes(status, ctype, captured)
            except Exception as exc:
                self._send_json(502, {"error": f"proxy upstream error: {exc}"})
            return
        chat_req = self._normalize(body or {})
        try:
            status, captured, ctype, elapsed_ms, usage = self._call_upstream(chat_req)
            self._send_bytes(status, ctype, captured)
            self._log(status, elapsed_ms, raw, chat_req, usage, "openai-chat")
        except Exception as exc:
            self._send_json(502, {"error": f"proxy upstream error: {exc}"})
            log_usage({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "status": 502, "error": str(exc)})

    def _bridged(self, protocol):
        """Translate Claude Code / Codex native protocols to chat-completions."""
        raw, body = self._read_body()
        if body is None:
            self._send_json(400, {"error": "invalid JSON body"})
            return
        try:
            if protocol == "anthropic-messages":
                chat_req = anthropic_to_chat(body)
                to_native = chat_to_anthropic
            else:
                chat_req = responses_to_chat(body)
                to_native = chat_to_responses
            chat_req = self._normalize(chat_req)
            # The upstream is queried non-streaming so usage is always present
            # and the native SSE reply can be synthesized deterministically.
            chat_req["stream"] = False
            status, captured, _, elapsed_ms, usage = self._call_upstream(chat_req)
            if status != 200:
                self._send_bytes(status, "application/json", captured)
                self._log(status, elapsed_ms, raw, chat_req, usage, protocol)
                return
            resp_json = json.loads(captured.decode("utf-8"))
            client_stream = bool(body.get("stream"))
            native_ctype, native_body = to_native(resp_json, chat_req.get("model"), stream=client_stream)
            self._send_bytes(200, native_ctype, native_body)
            self._log(200, elapsed_ms, raw, chat_req, usage, protocol)
        except Exception as exc:
            self._send_json(502, {"error": f"proxy bridge error: {exc}"})
            log_usage({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "status": 502, "error": str(exc)})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", LISTEN_PORT), Handler)
    print(f"[metrics-proxy] listening on 127.0.0.1:{LISTEN_PORT} -> {UPSTREAM_HOST}:{UPSTREAM_PORT}/v1", flush=True)
    srv.serve_forever()
