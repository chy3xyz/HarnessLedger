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
        if "/chat/completions" in self.path or "/completions" in self.path:
            self._proxy()
            return
        self._send_json(404, {"error": "not found: " + self.path})

    def _proxy(self, models_only=False):
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b""
        body = None
        if raw:
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception:
                body = None
        if body is not None and isinstance(body, dict):
            if FORCE_MODEL_ENABLED:
                body["model"] = FORCE_MODEL
            if FORCE_REASONING and "reasoning_effort" not in body:
                body["reasoning_effort"] = FORCE_REASONING
            out = json.dumps(body, ensure_ascii=False).encode("utf-8")
        else:
            out = raw

        target = "/v1/models" if models_only else "/v1/chat/completions"
        t0 = time.time()
        conn = http.client.HTTPConnection(UPSTREAM_HOST, UPSTREAM_PORT, timeout=900)
        headers = {"Content-Type": "application/json"}
        if UPSTREAM_KEY:
            headers["Authorization"] = "Bearer " + UPSTREAM_KEY
        try:
            conn.request("GET" if models_only else "POST", target, body=out if not models_only else None, headers=headers)
            resp = conn.getresponse()
            status = resp.status
            ctype = resp.getheader("Content-Type", "application/json")
            is_sse = "text/event-stream" in (ctype or "")

            # Read the full upstream body first: http.client decodes chunked
            # framing, so re-sending Transfer-Encoding: chunked would leave the
            # client waiting forever for a terminating chunk.
            captured = resp.read()
            usage = None
            if is_sse:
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

            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(captured)))
            self.send_header("Connection", "close")
            for key in ("Cache-Control", "X-Request-Id"):
                val = resp.getheader(key)
                if val:
                    self.send_header(key, val)
            self.end_headers()
            if captured:
                self.wfile.write(captured)
                self.wfile.flush()
            elapsed_ms = int((time.time() - t0) * 1000)
            if not models_only:
                req = body or {}
                msgs = req.get("messages") or []
                system_chars = sum(len(str(m.get("content", ""))) for m in msgs if m.get("role") == "system")
                rec = {
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "status": status,
                    "latency_ms": elapsed_ms,
                    "stream": bool(req.get("stream")),
                    "request_model": req.get("model"),
                    "messages": len(msgs),
                    "tools": len(req.get("tools") or []),
                    "system_chars": system_chars,
                    "prompt_chars": len(raw),
                    "usage": usage or {},
                }
                log_usage(rec)
        except Exception as exc:
            try:
                self._send_json(502, {"error": f"proxy upstream error: {exc}"})
            except Exception:
                pass
            log_usage({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "status": 502, "error": str(exc)})
        finally:
            conn.close()


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", LISTEN_PORT), Handler)
    print(f"[metrics-proxy] listening on 127.0.0.1:{LISTEN_PORT} -> {UPSTREAM_HOST}:{UPSTREAM_PORT}/v1", flush=True)
    srv.serve_forever()
