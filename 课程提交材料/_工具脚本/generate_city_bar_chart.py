#!/usr/bin/env python3
"""从 analysis_report.json 生成「城市分布柱状图」SVG（可单独用于 PPT/Poster）。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "课程提交材料" / "data" / "analysis_report.json"
OUT_SVG = ROOT / "课程提交材料" / "城市分布柱状图.svg"


def _bar_color(i: int, n: int) -> str:
    palette = [
        ("#6366f1", "#818cf8"),
        ("#f97316", "#fb923c"),
        ("#14b8a6", "#2dd4bf"),
        ("#8b5cf6", "#a78bfa"),
        ("#ec4899", "#f472b6"),
    ]
    a, b = palette[i % len(palette)]
    return f"url(#grad{i % len(palette)})"


def build_svg(cities: dict[str, int], total_rows: int, city_count: int) -> str:
    items = list(cities.items())
    n = len(items)
    if not n:
        raise ValueError("top_cities 为空")

    max_val = max(cities.values())
    w, h = 920, 520
    margin = {"l": 72, "r": 48, "t": 88, "b": 72}
    plot_w = w - margin["l"] - margin["r"]
    plot_h = h - margin["t"] - margin["b"]
    bar_gap = 10
    bar_w = (plot_w - bar_gap * (n - 1)) / n

    defs = """
    <defs>
      <linearGradient id="grad0" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" stop-color="#818cf8"/><stop offset="100%" stop-color="#6366f1"/></linearGradient>
      <linearGradient id="grad1" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" stop-color="#fb923c"/><stop offset="100%" stop-color="#f97316"/></linearGradient>
      <linearGradient id="grad2" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" stop-color="#2dd4bf"/><stop offset="100%" stop-color="#14b8a6"/></linearGradient>
      <linearGradient id="grad3" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" stop-color="#a78bfa"/><stop offset="100%" stop-color="#8b5cf6"/></linearGradient>
      <linearGradient id="grad4" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" stop-color="#f472b6"/><stop offset="100%" stop-color="#ec4899"/></linearGradient>
      <filter id="shadow" x="-10%" y="-10%" width="120%" height="120%">
        <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#64748b" flood-opacity="0.25"/>
      </filter>
    </defs>
    """

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        defs,
        f'<rect width="{w}" height="{h}" rx="16" fill="#f8fafc"/>',
        f'<text x="{w/2}" y="36" text-anchor="middle" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-size="22" font-weight="700" fill="#1e293b">测试集 POI 城市分布</text>',
        f'<text x="{w/2}" y="62" text-anchor="middle" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-size="13" fill="#64748b">citywalk_poi_dataset.csv 清洗后 {total_rows:,} 条 · {city_count} 城 · 数据来源：高德 POI</text>',
        f'<line x1="{margin["l"]}" y1="{margin["t"] + plot_h}" x2="{w - margin["r"]}" y2="{margin["t"] + plot_h}" stroke="#cbd5e1" stroke-width="1.5"/>',
    ]

    # Y 轴刻度
    for tick in (0, 200, 400, 600, 800):
        if tick > max_val + 50:
            continue
        y = margin["t"] + plot_h - (tick / max_val) * plot_h
        parts.append(
            f'<line x1="{margin["l"]-6}" y1="{y:.1f}" x2="{w-margin["r"]}" y2="{y:.1f}" stroke="#e2e8f0" stroke-width="1" stroke-dasharray="4 4"/>'
        )
        parts.append(
            f'<text x="{margin["l"]-12}" y="{y+4:.1f}" text-anchor="end" font-family="PingFang SC, sans-serif" font-size="11" fill="#94a3b8">{tick}</text>'
        )

    for i, (city, count) in enumerate(items):
        x = margin["l"] + i * (bar_w + bar_gap)
        bar_h = (count / max_val) * plot_h
        y = margin["t"] + plot_h - bar_h
        color = _bar_color(i, n)
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" rx="6" fill="{color}" filter="url(#shadow)"/>'
        )
        parts.append(
            f'<text x="{x + bar_w/2:.1f}" y="{y - 8:.1f}" text-anchor="middle" font-family="PingFang SC, sans-serif" font-size="11" font-weight="600" fill="#334155">{count}</text>'
        )
        parts.append(
            f'<text x="{x + bar_w/2:.1f}" y="{margin["t"] + plot_h + 28:.1f}" text-anchor="middle" font-family="PingFang SC, sans-serif" font-size="12" fill="#475569">{city}</text>'
        )

    parts.append(
        f'<text x="{w - margin["r"]}" y="{h - 24}" text-anchor="end" font-family="PingFang SC, sans-serif" font-size="11" fill="#94a3b8">analysis_report.json · process_poi_data.py</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def main() -> None:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    cities = report.get("top_cities") or {}
    svg = build_svg(
        cities=cities,
        total_rows=int(report.get("total_rows") or 0),
        city_count=int(report.get("city_count") or len(cities)),
    )
    OUT_SVG.write_text(svg, encoding="utf-8")
    print(f"已生成: {OUT_SVG}")


if __name__ == "__main__":
    main()
