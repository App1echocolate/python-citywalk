#!/usr/bin/env python3
# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""
课程数据处理脚本：演示「读取 → 清洗 → 预处理 → 分析 → 导出」完整流程。

输入：课程提交材料/data/citywalk_poi_dataset.csv
输出：课程提交材料/data/processed_poi_summary.csv
      课程提交材料/data/analysis_report.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "课程提交材料" / "data"
INPUT_CSV = DATA_DIR / "citywalk_poi_dataset.csv"
OUTPUT_CSV = DATA_DIR / "processed_poi_summary.csv"
OUTPUT_JSON = DATA_DIR / "analysis_report.json"


def main() -> None:
    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"请先运行 build_test_dataset.py 生成 {INPUT_CSV}")

    df = pd.read_csv(INPUT_CSV)
    print(f"[1/5] 读取原始数据：{len(df)} 行")

    # 清洗：去重、去空名称、类型标准化
    df = df.dropna(subset=["name"])
    df["name"] = df["name"].astype(str).str.strip()
    df = df[df["name"] != ""]
    df = df.drop_duplicates(subset=["city", "name", "lng", "lat"], keep="first")
    print(f"[2/5] 清洗后：{len(df)} 行")

    # 预处理：数值化、缺失补全
    for col in ["score", "price", "distance_to_start_m"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if "score" in df.columns:
        df["score"] = df["score"].fillna(df["score"].median()).fillna(4.0)
    if "price" in df.columns:
        df["price"] = df["price"].fillna(0)
    if "category" in df.columns:
        df["category"] = df["category"].fillna("其他")
    print("[3/5] 预处理完成")

    # 分析
    by_city = df.groupby("city").size().sort_values(ascending=False).head(15)
    by_category = df.groupby("category").size().sort_values(ascending=False)
    top_score = df.sort_values("score", ascending=False).head(20)[
        ["city", "name", "category", "score"]
    ]

    report = {
        "total_rows": int(len(df)),
        "city_count": int(df["city"].nunique()),
        "category_distribution": {str(k): int(v) for k, v in by_category.items()},
        "top_cities": {str(k): int(v) for k, v in by_city.items()},
        "avg_score": round(float(df["score"].mean()), 3) if "score" in df.columns else None,
    }
    print("[4/5] 分析完成")

    summary = df.groupby(["city", "category"]).agg(
        poi_count=("name", "count"),
        avg_score=("score", "mean"),
        avg_distance_m=("distance_to_start_m", "mean"),
    ).reset_index()
    summary.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")
    OUTPUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[5/5] 已导出 {OUTPUT_CSV.name} 与 {OUTPUT_JSON.name}")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main() or 0)
