# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""模块3：数据分析 — 描述统计、相关分析、空间聚类、多样性熵、多目标评分。

所有计算均基于已预处理的静态 DataFrame，不依赖任何在线服务。
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

try:
    from sklearn.cluster import KMeans

    _HAS_SKLEARN = True
except Exception:  # pragma: no cover - 缺库时回退到 numpy 实现
    _HAS_SKLEARN = False


def list_cities(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """返回城市列表及其 POI 数量，按数量降序。"""
    counts = df["city"].value_counts()
    return [{"city": str(c), "poi_count": int(n)} for c, n in counts.items()]


def filter_pois(
    df: pd.DataFrame,
    city: str = "",
    category_norm: str = "",
    keyword: str = "",
) -> pd.DataFrame:
    """按城市 / 归一品类 / 关键词过滤。空参数表示不过滤。"""
    out = df
    if city:
        out = out[out["city"] == city]
    if category_norm and category_norm != "全部":
        out = out[out["category_norm"] == category_norm]
    if keyword:
        kw = keyword.strip()
        mask = out["name"].str.contains(kw, na=False)
        if "query_keywords" in out.columns:
            mask = mask | out["query_keywords"].str.contains(kw, na=False)
        if "address" in out.columns:
            mask = mask | out["address"].str.contains(kw, na=False)
        out = out[mask]
    return out


def query_top_pois(
    df: pd.DataFrame,
    city: str = "",
    category_norm: str = "",
    keyword: str = "",
    limit: int = 20,
) -> Dict[str, Any]:
    """查询并返回评分最高的 POI 列表及统计摘要。"""
    subset = filter_pois(df, city=city, category_norm=category_norm, keyword=keyword)
    ranked = subset.sort_values("score", ascending=False).head(limit)
    cols = [c for c in ["name", "category_norm", "score", "address", "distance_km", "lng", "lat"] if c in ranked.columns]
    items = ranked[cols].to_dict(orient="records")
    summary = {
        "matched": int(len(subset)),
        "avg_score": round(float(subset["score"].mean()), 3) if len(subset) else None,
        "category_breakdown": {
            str(k): int(v) for k, v in subset["category_norm"].value_counts().items()
        },
    }
    return {"items": items, "summary": summary, "city": city, "category_norm": category_norm}


def city_category_matrix(df: pd.DataFrame, top_cities: int = 10) -> Dict[str, Any]:
    """各城市 × 归一品类 的 POI 数量矩阵（用于堆叠柱状图）。"""
    cities = df["city"].value_counts().head(top_cities).index.tolist()
    sub = df[df["city"].isin(cities)]
    pivot = (
        sub.groupby(["city", "category_norm"]).size().unstack(fill_value=0).reindex(cities)
    )
    categories = [c for c in ["景点", "美食", "商业", "其他"] if c in pivot.columns]
    series = {cat: [int(v) for v in pivot[cat].tolist()] for cat in categories}
    return {"cities": [str(c) for c in cities], "categories": categories, "series": series}


def score_distance_correlation(df: pd.DataFrame, city: str = "") -> Dict[str, Any]:
    """评分与距起点距离的相关分析（皮尔逊相关系数 + 散点采样）。"""
    sub = df[df["city"] == city] if city else df
    sub = sub.dropna(subset=["score"])
    if "distance_to_start_m" not in sub.columns or len(sub) < 3:
        return {"corr": None, "points": [], "note": "缺少距离字段或样本不足"}
    sub = sub.dropna(subset=["distance_to_start_m"])
    corr = float(sub["score"].corr(sub["distance_to_start_m"])) if len(sub) >= 3 else None
    sample = sub.sample(min(400, len(sub)), random_state=42)
    points = [
        {
            "distance_m": float(r.distance_to_start_m),
            "score": float(r.score),
            "name": str(r.name_),
            "category": str(r.category_norm),
        }
        for r in sample.rename(columns={"name": "name_"}).itertuples()
    ]
    return {"corr": round(corr, 4) if corr is not None else None, "points": points}


def spatial_clusters(df: pd.DataFrame, city: str, k: int = 5) -> Dict[str, Any]:
    """对某城市 POI 经纬度 + 评分做 K-Means 空间聚类，发现热点区块。"""
    sub = df[df["city"] == city].dropna(subset=["lng", "lat", "score"]).copy()
    if len(sub) < k:
        return {"clusters": [], "note": "样本不足以聚类"}

    feats = sub[["lng", "lat", "score"]].to_numpy(dtype=float)
    # 标准化，避免经纬度量纲压过评分
    mean = feats.mean(axis=0)
    std = feats.std(axis=0)
    std[std == 0] = 1.0
    norm = (feats - mean) / std

    if _HAS_SKLEARN:
        model = KMeans(n_clusters=k, n_init=10, random_state=42)
        labels = model.fit_predict(norm)
    else:
        labels = _kmeans_numpy(norm, k)

    sub["cluster"] = labels
    clusters = []
    for cid, grp in sub.groupby("cluster"):
        clusters.append(
            {
                "cluster": int(cid),
                "size": int(len(grp)),
                "center_lng": round(float(grp["lng"].mean()), 6),
                "center_lat": round(float(grp["lat"].mean()), 6),
                "avg_score": round(float(grp["score"].mean()), 3),
                "top_poi": str(grp.sort_values("score", ascending=False).iloc[0]["name"]),
            }
        )
    clusters.sort(key=lambda c: c["avg_score"], reverse=True)
    return {"clusters": clusters, "k": k, "city": city}


def _kmeans_numpy(x: np.ndarray, k: int, iters: int = 50) -> np.ndarray:
    """无 sklearn 时的轻量 K-Means 回退实现。"""
    rng = np.random.default_rng(42)
    centers = x[rng.choice(len(x), k, replace=False)]
    labels = np.zeros(len(x), dtype=int)
    for _ in range(iters):
        dists = np.linalg.norm(x[:, None, :] - centers[None, :, :], axis=2)
        new_labels = dists.argmin(axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for c in range(k):
            members = x[labels == c]
            if len(members):
                centers[c] = members.mean(axis=0)
    return labels


def diversity_entropy(categories: List[str]) -> float:
    """对一组品类计算 Shannon 多样性熵（越高越「景食均衡」）。"""
    if not categories:
        return 0.0
    counts: Dict[str, int] = {}
    for c in categories:
        counts[c] = counts.get(c, 0) + 1
    total = len(categories)
    entropy = -sum((n / total) * math.log2(n / total) for n in counts.values())
    return round(entropy, 4)


def category_share(categories: List[str]) -> Dict[str, float]:
    """计算各品类占比。"""
    if not categories:
        return {}
    total = len(categories)
    counts: Dict[str, int] = {}
    for c in categories:
        counts[c] = counts.get(c, 0) + 1
    return {k: round(v / total, 4) for k, v in counts.items()}


def composite_route_score(
    avg_score: float,
    entropy: float,
    total_distance_km: float,
    max_entropy: float = 2.0,
    max_distance_km: float = 8.0,
) -> float:
    """多目标加权得分：0.4*评分 + 0.4*多样性 − 0.2*距离（各项归一到 0-1）。"""
    norm_score = avg_score / 5.0
    norm_entropy = min(entropy / max_entropy, 1.0) if max_entropy else 0.0
    norm_distance = min(total_distance_km / max_distance_km, 1.0) if max_distance_km else 0.0
    score = 0.4 * norm_score + 0.4 * norm_entropy - 0.2 * norm_distance
    return round(score, 4)
