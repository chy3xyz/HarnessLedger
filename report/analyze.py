#!/usr/bin/env python3
"""Aggregate benchmark usage + verification into CSV, JSON and HTML reports."""

import argparse
import csv
import json
import os
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = os.environ.get("BENCH_TOOLS", "zaif,pi,opencode,dsh,codebuddy,claude-code,codex").split(",")
TASKS = os.environ.get("BENCH_TASKS", "T0,T1,T2,T3,T4,T5").split(",")


def median(vals):
    return round(statistics.median(vals), 1) if vals else 0.0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", default="p0p1")
    a = p.parse_args()
    run = ROOT / "results" / a.run_id
    out = ROOT / "report" / a.run_id
    out.mkdir(parents=True, exist_ok=True)

    summary = [json.loads(l) for l in (run / "summary.jsonl").read_text().splitlines() if l.strip()]
    usage = [json.loads(l) for l in (run / "usage.jsonl").read_text().splitlines() if l.strip()] if (run / "usage.jsonl").exists() else []

    bucket = defaultdict(list)
    for u in usage:
        key = (u.get("tool"), u.get("task_id"), u.get("repeat"))
        if u.get("tool") in TOOLS and u.get("status") == 200:
            bucket[key].append(u)

    rows = []
    for s in summary:
        us = bucket.get((s["tool"], s["task"], s["repeat"]), [])
        u_in = sum((x["usage"] or {}).get("prompt_tokens", 0) for x in us)
        u_out = sum((x["usage"] or {}).get("completion_tokens", 0) for x in us)
        cached = sum((x["usage"] or {}).get("prompt_tokens_details", {}).get("cached_tokens", 0) for x in us)
        reasoning = sum((x["usage"] or {}).get("completion_tokens_details", {}).get("reasoning_tokens", 0) for x in us)
        rows.append({
            "tool": s["tool"], "task": s["task"], "repeat": s["repeat"],
            "passed": s["passed"], "exit_code": s["exit_code"],
            "requests": len(us),
            "input_tokens": u_in, "output_tokens": u_out, "total_tokens": u_in + u_out,
            "cached_tokens": cached, "reasoning_tokens": reasoning,
            "system_chars_med": median([x["system_chars"] for x in us]),
            "tools_med": median([x["tools"] for x in us]),
            "latency_ms": sum(x["latency_ms"] for x in us),
            "duration_ms": s["duration_ms"],
        })

    with (out / "detail.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    by_tool = {}
    for t in TOOLS:
        tr = [r for r in rows if r["tool"] == t]
        t0 = [r for r in tr if r["task"] == "T0"]
        passed = [r for r in tr if r["passed"]]
        inp = sum(r["input_tokens"] for r in tr)
        outp = sum(r["output_tokens"] for r in tr)
        tot = inp + outp
        by_tool[t] = {
            "runs": len(tr), "passed": len(passed), "pass_rate": round(100 * len(passed) / len(tr), 1) if tr else 0,
            "baseline_input": median([r["input_tokens"] for r in t0]),
            "baseline_tools": median([r["tools_med"] for r in t0]),
            "baseline_system_chars": median([r["system_chars_med"] for r in t0]),
            "median_input_per_task": median([r["input_tokens"] for r in tr]),
            "median_output_per_task": median([r["output_tokens"] for r in tr]),
            "median_total_per_task": median([r["total_tokens"] for r in tr]),
            "sum_input": inp, "sum_output": outp, "sum_total": tot,
            "tokens_per_passed_task": round(tot / len(passed), 1) if passed else 0,
            "output_ratio": round(100 * outp / tot, 1) if tot else 0,
            "cached_tokens": sum(r["cached_tokens"] for r in tr),
            "uncached_input": inp - sum(r["cached_tokens"] for r in tr),
            "cache_hit_rate": round(100 * sum(r["cached_tokens"] for r in tr) / inp, 1) if inp else 0,
            "reasoning_tokens": sum(r["reasoning_tokens"] for r in tr),
            "requests": sum(r["requests"] for r in tr),
            "median_duration_ms": median([r["duration_ms"] for r in tr]),
            "median_requests": median([r["requests"] for r in tr]),
        }

    # Cached prompt tokens are billed at a discount on real APIs (e.g. 0.1x on
    # Anthropic, 0.5x on OpenAI). Report both full-price and cache-weighted
    # effective cost so the ranking does not conflate prefix size with work done.
    for t in TOOLS:
        d = by_tool[t]
        d["effective_cost_01"] = round(d["uncached_input"] + 0.1 * d["cached_tokens"] + d["sum_output"], 1)
        d["effective_cost_05"] = round(d["uncached_input"] + 0.5 * d["cached_tokens"] + d["sum_output"], 1)

    base = by_tool["zaif"]["tokens_per_passed_task"] or 1
    eff_min = min((by_tool[t]["effective_cost_01"] for t in TOOLS), default=0) or 1
    for t in TOOLS:
        by_tool[t]["vs_zaif"] = round(by_tool[t]["tokens_per_passed_task"] / base, 2)
        by_tool[t]["effective_vs_min_01"] = round(by_tool[t]["effective_cost_01"] / eff_min, 2)

    (out / "summary.json").write_text(json.dumps(by_tool, ensure_ascii=False, indent=2), encoding="utf-8")

    by_task = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_task[r["task"]][r["tool"]].append(r)

    def fmt(n):
        return f"{int(round(n)):,}"

    task_rows = []
    for task in TASKS:
        cells = []
        for t in TOOLS:
            rr = by_task[task][t]
            cells.append(f"{median([x['total_tokens'] for x in rr]):,.0f}" if rr else "-")
        task_rows.append("<tr><td>" + task + "</td>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")

    tool_rows = []
    for t in TOOLS:
        d = by_tool[t]
        tool_rows.append(
            "<tr><td><b>" + t + "</b></td>"
            f"<td>{d['pass_rate']:.0f}%</td>"
            f"<td>{fmt(d['baseline_input'])}</td>"
            f"<td>{d['baseline_tools']:.0f}</td>"
            f"<td>{fmt(d['median_input_per_task'])}</td>"
            f"<td>{fmt(d['median_output_per_task'])}</td>"
            f"<td>{fmt(d['median_total_per_task'])}</td>"
            f"<td>{fmt(d['tokens_per_passed_task'])}</td>"
            f"<td>{d['output_ratio']:.1f}%</td>"
            f"<td>{d['cache_hit_rate']:.1f}%</td>"
            f"<td>{fmt(d['uncached_input'])}</td>"
            f"<td>{fmt(d['effective_cost_01'])}</td>"
            f"<td>{fmt(d['effective_cost_05'])}</td>"
            f"<td>{d['vs_zaif']:.2f}x</td>"
            f"<td>{d['median_duration_ms']/1000:.1f}s</td></tr>"
        )

    max_v = max(d["tokens_per_passed_task"] for d in by_tool.values()) or 1
    bars = "".join(
        f'<div class="bar-row"><span class="bar-label">{t}</span>'
        f'<div class="bar-track"><div class="bar-fill" style="width:{100*by_tool[t]["tokens_per_passed_task"]/max_v:.1f}%"></div></div>'
        f'<span class="bar-val">{fmt(by_tool[t]["tokens_per_passed_task"])}</span></div>'
        for t in TOOLS
    )
    max_eff = max(d["effective_cost_01"] for d in by_tool.values()) or 1
    eff_bars = "".join(
        f'<div class="bar-row"><span class="bar-label">{t}</span>'
        f'<div class="bar-track"><div class="bar-fill" style="width:{100*by_tool[t]["effective_cost_01"]/max_eff:.1f}%;background:#10b981"></div></div>'
        f'<span class="bar-val">{fmt(by_tool[t]["effective_cost_01"])}</span></div>'
        for t in sorted(TOOLS, key=lambda x: by_tool[x]["effective_cost_01"])
    )

    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>HarnessLedger · Token 效率对照报告 · {a.run_id}</title>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;color:#1c1e21;background:#f7f8fa;margin:0;padding:32px}}
.wrap{{max-width:1120px;margin:auto}}
h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:16px;margin:28px 0 10px}}
.sub{{color:#666;font-size:13px;margin-bottom:24px}}
table{{border-collapse:collapse;width:100%;background:#fff;border:1px solid #e3e6ea;border-radius:8px;overflow:hidden;font-size:13px}}
th,td{{padding:9px 11px;text-align:right;border-bottom:1px solid #eef0f3}}
th:first-child,td:first-child{{text-align:left}}
th{{background:#f0f2f5;font-weight:600;color:#333}}
tr:last-child td{{border-bottom:none}}
.bar-row{{display:flex;align-items:center;gap:12px;margin:9px 0;font-size:13px}}
.bar-label{{width:90px}} .bar-track{{flex:1;height:16px;background:#e9edf2;border-radius:4px;overflow:hidden}}
.bar-fill{{height:100%;background:#3b82f6}} .bar-val{{width:90px;text-align:right;font-variant-numeric:tabular-nums}}
.note{{font-size:12px;color:#666;line-height:1.7;margin-top:20px}}
</style></head><body><div class="wrap">
<h1>HarnessLedger · Token 效率对照报告 · {a.run_id}</h1>
<div class="sub">智能体框架 Token 效率基准：量一量 AI 编码智能体把 Token 花在了哪儿（Harness 开销 × 轮次，而非模型输出）<br>统一模型 Qwen4-35B-A3B（Splash 本地 · 127.0.0.1:8080）· reasoning_effort=low · 6 任务 × 3 次重复 · 计量代理逐请求统计</div>
<h2>总览：每通过任务的 Token 消耗（全额 prompt_tokens，越低越好）</h2>
{bars}
<h2>缓存折算有效成本（uncached + 0.1×cached + output，越低越好）</h2>
{eff_bars}
<h2>工具维度汇总</h2>
<table><thead><tr><th>工具</th><th>通过率</th><th>T0 固定输入</th><th>T0 工具数</th><th>单任务输入中位数</th><th>单任务输出中位数</th><th>单任务总 Token 中位数</th><th>Token/通过任务</th><th>有效输出比</th><th>缓存命中率</th><th>非缓存输入</th><th>有效成本 α=0.1</th><th>有效成本 α=0.5</th><th>相对 zaif</th><th>耗时中位数</th></tr></thead>
<tbody>{''.join(tool_rows)}</tbody></table>
<h2>各任务总 Token 中位数</h2>
<table><thead><tr><th>任务</th>{''.join(f'<th>{t}</th>' for t in TOOLS)}</tr></thead>
<tbody>{''.join(task_rows)}</tbody></table>
<div class="note">
说明：所有数值来自本地计量代理的 upstream usage，非各工具自报口径；固定输入（T0）包含各自 system prompt 与工具定义。
opencode 与 dsh 的辅助请求（标题生成等）已计入其真实总消耗。upstream 的 prompt_tokens 含 cached_tokens，
因此「非缓存输入」才是每轮真正新增的上下文计算；全额排序反映「上下文吞吐」，有效成本则按缓存读取折扣折算（α=0.1 参考 Anthropic，α=0.5 参考 OpenAI，均为示意系数而非本地模型实际定价）。
全额排序反映「固定前缀 × 轮数」的上下文吞吐，有效成本排序反映缓存折扣后的综合开销，二者最优者可能不同（见上方两张排行）。
思考 tokens、逐次请求明细见 summary.json / detail.csv。
</div>
</div></body></html>"""
    (out / "report.html").write_text(html, encoding="utf-8")
    print(f"wrote {out/'report.html'} and CSV/JSON ({len(rows)} rows)")
    for t in TOOLS:
        d = by_tool[t]
        print(f"{t:9s} pass={d['pass_rate']:5.1f}% base_in={d['baseline_input']:8.0f} "
              f"tok/passed={d['tokens_per_passed_task']:9.0f} eff01={d['effective_cost_01']:9.0f} "
              f"eff_vs_min={d['effective_vs_min_01']:.2f}x vs_zaif={d['vs_zaif']:.2f}x")


if __name__ == "__main__":
    main()
