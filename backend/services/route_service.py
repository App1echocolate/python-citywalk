# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""离线路线生成：基于静态 POI 数据的贪心最近邻 + 评分加权算法（不调用任何 API）。"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import pandas as pd

from services import analytics_service as A

EARTH_RADIUS_M = 6371000.0

# 三种路线偏好：不同品类权重，产出差异化方案
ROUTE_PROFILES = [
    {"name": "经典景点", "prefer": "景点", "min_pois": 6},
    {"name": "美食漫步", "prefer": "美食", "min_pois": 6},
    {"name": "均衡体验", "prefer": None, "min_pois": 6},
]

MAX_POIS = 8


def haversine_m(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    """两经纬度点之间的球面距离（米）。"""
    rlat1, rlat2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat / 2) ** 2 + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def _pick_anchor(pool: pd.DataFrame, start_name: str) -> pd.Series:
    if start_name:
        match = pool[pool["name"].str.contains(start_name.strip(), na=False)]
        if not match.empty:
            return match.sort_values("score", ascending=False).iloc[0]
    return pool.sort_values("score", ascending=False).iloc[0]


def _greedy_route(
    pool: pd.DataFrame,
    anchor: pd.Series,
    prefer: Optional[str],
    max_pois: int,
) -> List[Dict[str, Any]]:
    """贪心：每步在「距离增量小 + 评分高 + 偏好品类」间取折中。"""
    remaining = pool[pool["name"] != anchor["name"]].copy()
    chosen = [anchor]
    cur_lng, cur_lat = float(anchor["lng"]), float(anchor["lat"])

    while len(chosen) < max_pois and not remaining.empty:
        dists = remaining.apply(
            lambda r: haversine_m(cur_lng, cur_lat, float(r["lng"]), float(r["lat"])), axis=1
        )
        # 距离归一（越近越好）+ 评分归一 + 偏好加成，综合打分
        dist_norm = 1 - (dists / (dists.max() or 1.0))
        score_norm = remaining["score"] / 5.0
        prefer_bonus = (remaining["category_norm"] == prefer).astype(float) * 0.25 if prefer else 0.0
        combined = 0.5 * dist_norm + 0.4 * score_norm + prefer_bonus
        best_idx = combined.idxmax()
        best = remaining.loc[best_idx]
        chosen.append(best)
        cur_lng, cur_lat = float(best["lng"]), float(best["lat"])
        remaining = remaining.drop(index=best_idx)

    return [
        {
            "name": str(p["name"]),
            "category_norm": str(p["category_norm"]),
            "score": float(p["score"]),
            "lng": float(p["lng"]),
            "lat": float(p["lat"]),
            "address": str(p.get("address", "")),
        }
        for p in chosen
    ]


def _route_metrics(poi_list: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_distance = 0.0
    for a, b in zip(poi_list, poi_list[1:]):
        total_distance += haversine_m(a["lng"], a["lat"], b["lng"], b["lat"])
    cats = [p["category_norm"] for p in poi_list]
    entropy = A.diversity_entropy(cats)
    share = A.category_share(cats)
    avg_score = sum(p["score"] for p in poi_list) / len(poi_list) if poi_list else 0.0
    total_km = round(total_distance / 1000, 3)
    return {
        "total_distance_km": total_km,
        "category_sequence": cats,
        "diversity_entropy": entropy,
        "category_share": share,
        "avg_score": round(avg_score, 3),
        "composite_score": A.composite_route_score(avg_score, entropy, total_km),
    }


def build_routes(
    df: pd.DataFrame,
    city: str,
    start_name: str = "",
    keyword: str = "",
    route_count: int = 3,
) -> Dict[str, Any]:
    """生成最多 3 条差异化离线路线。"""
    base = A.filter_pois(df, city=city, keyword=keyword)
    base = base.dropna(subset=["lng", "lat", "score"])
    if len(base) < 4:
        raise ValueError(f"{city} 满足条件的 POI 不足，无法生成路线（仅 {len(base)} 个）")

    anchor = _pick_anchor(base, start_name)
    routes = []
    for profile in ROUTE_PROFILES[: max(1, min(route_count, 3))]:
        poi_list = _greedy_route(base, anchor, profile["prefer"], MAX_POIS)
        metrics = _route_metrics(poi_list)
        routes.append(
            {
                "profile": profile["name"],
                "poi_list": poi_list,
                "poi_count": len(poi_list),
                **metrics,
            }
        )

    routes.sort(key=lambda r: r["composite_score"], reverse=True)
    return {
        "city": city,
        "anchor": str(anchor["name"]),
        "routes": routes,
        "recommended_index": 0,
    }
