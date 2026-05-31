# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""模块2：数据预处理 — 清洗、品类归一、特征工程、异常处理。"""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

# 归一品类与原始 category 文本的匹配关键词（按优先级从上到下匹配）
CATEGORY_RULES: List[tuple[str, tuple[str, ...]]] = [
    ("美食", ("餐饮", "咖啡", "小吃", "美食", "饭店", "餐厅", "料理", "火锅", "烧烤")),
    ("景点", ("景点", "风景名胜", "博物馆", "公园", "纪念", "寺", "古迹", "观景")),
    ("商业", ("商业", "购物", "步行街", "商场", "广场", "特色商业街")),
]


def _normalize_category(raw: Any) -> str:
    text = str(raw) if raw is not None else ""
    for label, hints in CATEGORY_RULES:
        if any(h in text for h in hints):
            return label
    return "其他"


def preprocess_poi(df: pd.DataFrame) -> tuple[pd.DataFrame, Dict[str, Any]]:
    """执行完整清洗流程，返回处理后的 DataFrame 与可展示的处理报告。"""
    report: Dict[str, Any] = {"steps": []}
    out = df.copy()
    n_raw = len(out)

    # 1. 去除空名称
    if "name" in out.columns:
        out = out.dropna(subset=["name"])
        out["name"] = out["name"].astype(str).str.strip()
        out = out[out["name"] != ""]
    report["steps"].append({"step": "去除空名称", "removed": int(n_raw - len(out))})

    # 2. 去重（同城同名同坐标视为重复）
    before = len(out)
    subset = [c for c in ["city", "name", "lng", "lat"] if c in out.columns]
    if len(subset) >= 2:
        out = out.drop_duplicates(subset=subset, keep="first")
    report["steps"].append({"step": "去重", "removed": int(before - len(out))})

    # 3. 数值列标准化
    for col in ["score", "price", "distance_to_start_m", "lng", "lat"]:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")

    # 4. 坐标缺失行剔除（路线/热力依赖经纬度）
    before = len(out)
    if "lng" in out.columns and "lat" in out.columns:
        out = out.dropna(subset=["lng", "lat"])
    report["steps"].append({"step": "剔除无坐标", "removed": int(before - len(out))})

    # 5. 评分缺失补全 + IQR 异常裁剪
    if "score" in out.columns:
        med = out["score"].median()
        out["score"] = out["score"].fillna(med if pd.notna(med) else 4.0)
        q1, q3 = out["score"].quantile(0.25), out["score"].quantile(0.75)
        iqr = q3 - q1
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        mask = (out["score"] < low) | (out["score"] > high)
        report["score_outliers_clipped"] = int(mask.sum())
        out.loc[mask, "score"] = out.loc[mask, "score"].clip(low, high)
    else:
        out["score"] = 4.0

    # 6. 价格缺失补 0
    if "price" in out.columns:
        out["price"] = out["price"].fillna(0)

    # 7. 品类归一（核心特征）
    if "category" in out.columns:
        out["category"] = out["category"].fillna("其他").astype(str)
        out["category_norm"] = out["category"].map(_normalize_category)
    else:
        out["category_norm"] = "其他"

    # 8. 距离特征工程：公里 + 分箱
    if "distance_to_start_m" in out.columns:
        out["distance_km"] = (out["distance_to_start_m"] / 1000).round(3)
        out["distance_bin"] = pd.cut(
            out["distance_to_start_m"],
            bins=[-0.1, 500, 1000, 2000, 5000, np.inf],
            labels=["0-500m", "500m-1km", "1-2km", "2-5km", "5km+"],
        ).astype(str)

    # 9. 关键词列兜底
    if "query_keywords" in out.columns:
        out["query_keywords"] = out["query_keywords"].fillna("").astype(str)
    else:
        out["query_keywords"] = ""

    out = out.reset_index(drop=True)
    report["rows_raw"] = int(n_raw)
    report["rows_final"] = int(len(out))
    report["city_count"] = int(out["city"].nunique()) if "city" in out.columns else 0
    report["category_norm_distribution"] = {
        str(k): int(v) for k, v in out["category_norm"].value_counts().items()
    }
    return out, report
