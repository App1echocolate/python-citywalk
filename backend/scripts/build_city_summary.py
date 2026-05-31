#!/usr/bin/env python3
# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""离线聚合脚本：按城市 × 归一品类汇总 POI 数量与均分，导出 city_travel_summary.csv。

用途：为「智能问数」与快速可视化提供预聚合表，演示「读取→清洗→分析→导出」完整链路。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from services import data_loader, preprocessor  # noqa: E402

OUTPUT = ROOT / "课程提交材料" / "data" / "city_travel_summary.csv"


def main() -> int:
    csv_path = data_loader.resolve_default_csv(ROOT)
    raw, meta = data_loader.load_csv(csv_path)
    print(f"[1/3] 读取原始数据：{meta['rows_raw']} 行")

    df, report = preprocessor.preprocess_poi(raw)
    print(f"[2/3] 预处理后：{report['rows_final']} 行（{report['city_count']} 城）")

    summary = (
        df.groupby(["city", "category_norm"])
        .agg(poi_count=("name", "count"), avg_score=("score", "mean"))
        .reset_index()
    )
    summary["avg_score"] = summary["avg_score"].round(3)
    summary = summary.sort_values(["city", "poi_count"], ascending=[True, False])

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    summary.to_csv(OUTPUT, index=False, encoding="utf-8-sig")
    print(f"[3/3] 已导出：{OUTPUT}（{len(summary)} 行）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
