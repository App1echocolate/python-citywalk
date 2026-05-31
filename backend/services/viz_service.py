# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""模块4：数据可视化 — 由后端生成 ECharts option（前端直接 setOption 渲染）。"""
from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

from services import analytics_service as A

_PALETTE = ["#4a59ff", "#9a4dff", "#ff8f3c", "#2bb3a3", "#ff6b9a", "#7c89ff"]


def city_category_stack_option(df: pd.DataFrame, top_cities: int = 10) -> Dict[str, Any]:
    """各城市景点/美食/商业堆叠柱状图。"""
    matrix = A.city_category_matrix(df, top_cities=top_cities)
    series = [
        {
            "name": cat,
            "type": "bar",
            "stack": "total",
            "emphasis": {"focus": "series"},
            "data": matrix["series"][cat],
        }
        for cat in matrix["categories"]
    ]
    return {
        "title": {"text": "各城市 POI 品类分布", "left": "center"},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "legend": {"top": 28},
        "grid": {"left": 50, "right": 20, "bottom": 40, "top": 70},
        "color": _PALETTE,
        "xAxis": {"type": "category", "data": matrix["cities"], "axisLabel": {"interval": 0, "rotate": 30}},
        "yAxis": {"type": "value", "name": "POI 数量"},
        "series": series,
    }


def score_distance_scatter_option(df: pd.DataFrame, city: str = "") -> Dict[str, Any]:
    """评分-距离散点图，帮助发现「近而美」的隐藏好去处。"""
    result = A.score_distance_correlation(df, city=city)
    data = [[p["distance_m"], p["score"], p["name"], p["category"]] for p in result["points"]]
    corr = result.get("corr")
    subtitle = f"皮尔逊相关系数 r = {corr}" if corr is not None else "样本不足"
    return {
        "title": {"text": "评分 vs 距起点距离", "subtext": subtitle, "left": "center"},
        "tooltip": {
            "trigger": "item",
            "formatter": "{@[2]}<br/>距离: {@[0]} m<br/>评分: {@[1]}",
        },
        "grid": {"left": 50, "right": 24, "bottom": 50, "top": 70},
        "color": _PALETTE,
        "xAxis": {"type": "value", "name": "距起点 (m)"},
        "yAxis": {"type": "value", "name": "评分", "min": 0, "max": 5},
        "series": [{"type": "scatter", "symbolSize": 8, "data": data}],
    }


def spatial_heatmap_option(df: pd.DataFrame, city: str, grid: int = 24) -> Dict[str, Any]:
    """经纬度网格 POI 密度热力图。"""
    sub = df[df["city"] == city].dropna(subset=["lng", "lat"])
    if sub.empty:
        return {"title": {"text": f"{city} 暂无坐标数据", "left": "center"}, "series": []}

    lng_min, lng_max = sub["lng"].min(), sub["lng"].max()
    lat_min, lat_max = sub["lat"].min(), sub["lat"].max()
    lng_step = (lng_max - lng_min) / grid or 1e-6
    lat_step = (lat_max - lat_min) / grid or 1e-6

    counts: Dict[tuple, int] = {}
    for lng, lat in zip(sub["lng"], sub["lat"]):
        gx = min(int((lng - lng_min) / lng_step), grid - 1)
        gy = min(int((lat - lat_min) / lat_step), grid - 1)
        counts[(gx, gy)] = counts.get((gx, gy), 0) + 1

    data = [[gx, gy, n] for (gx, gy), n in counts.items()]
    max_n = max((n for _, _, n in data), default=1)
    return {
        "title": {"text": f"{city} POI 空间密度热力", "left": "center"},
        "tooltip": {"position": "top"},
        "grid": {"left": 40, "right": 20, "bottom": 40, "top": 60, "height": "70%"},
        "xAxis": {"type": "category", "data": list(range(grid)), "splitArea": {"show": True}},
        "yAxis": {"type": "category", "data": list(range(grid)), "splitArea": {"show": True}},
        "visualMap": {
            "min": 0,
            "max": max_n,
            "calculable": True,
            "orient": "horizontal",
            "left": "center",
            "bottom": 0,
            "inRange": {"color": ["#e6f0ff", "#9a4dff", "#ff6b9a"]},
        },
        "series": [
            {
                "type": "heatmap",
                "data": data,
                "label": {"show": False},
                "emphasis": {"itemStyle": {"shadowBlur": 10, "shadowColor": "rgba(0,0,0,0.3)"}},
            }
        ],
    }


def category_pie_option(df: pd.DataFrame, city: str = "") -> Dict[str, Any]:
    """当前城市/全局的品类占比饼图。"""
    sub = df[df["city"] == city] if city else df
    counts = sub["category_norm"].value_counts()
    data = [{"name": str(k), "value": int(v)} for k, v in counts.items()]
    title = f"{city} 品类占比" if city else "全局品类占比"
    return {
        "title": {"text": title, "left": "center"},
        "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
        "legend": {"bottom": 0},
        "color": _PALETTE,
        "series": [
            {
                "type": "pie",
                "radius": ["38%", "66%"],
                "center": ["50%", "52%"],
                "data": data,
                "label": {"formatter": "{b}\n{d}%"},
            }
        ],
    }


def route_sequence_option(routes: List[Dict[str, Any]]) -> Dict[str, Any]:
    """路线沿途品类阶梯图：横轴为停留序号，不同路线为不同折线。"""
    cat_levels = {"景点": 3, "美食": 2, "商业": 1, "其他": 0}
    level_names = {3: "景点", 2: "美食", 1: "商业", 0: "其他"}
    series = []
    max_len = 0
    for idx, route in enumerate(routes):
        seq = route.get("category_sequence", [])
        max_len = max(max_len, len(seq))
        series.append(
            {
                "name": f"路线{idx + 1}",
                "type": "line",
                "step": "middle",
                "symbol": "circle",
                "symbolSize": 9,
                "data": [cat_levels.get(c, 0) for c in seq],
            }
        )
    return {
        "title": {"text": "路线沿途品类变化", "left": "center"},
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 28},
        "grid": {"left": 60, "right": 20, "bottom": 40, "top": 70},
        "color": _PALETTE,
        "xAxis": {
            "type": "category",
            "name": "停留序号",
            "data": [str(i + 1) for i in range(max_len)],
        },
        "yAxis": {
            "type": "value",
            "min": 0,
            "max": 3,
            "interval": 1,
            "axisLabel": {},
            "name": "品类",
        },
        "series": series,
        "_levelNames": level_names,
    }


def route_radar_option(routes: List[Dict[str, Any]]) -> Dict[str, Any]:
    """多路线五维雷达：评分 / 多样性 / 美食占比 / 景点占比 / 紧凑度。"""
    indicators = [
        {"name": "平均评分", "max": 5},
        {"name": "多样性熵", "max": 2},
        {"name": "美食占比", "max": 1},
        {"name": "景点占比", "max": 1},
        {"name": "紧凑度", "max": 1},
    ]
    data = []
    for idx, route in enumerate(routes):
        share = route.get("category_share", {})
        compactness = 1 - min(route.get("total_distance_km", 0) / 8.0, 1.0)
        data.append(
            {
                "name": f"路线{idx + 1}",
                "value": [
                    round(route.get("avg_score", 0), 3),
                    round(route.get("diversity_entropy", 0), 3),
                    round(share.get("美食", 0), 3),
                    round(share.get("景点", 0), 3),
                    round(compactness, 3),
                ],
            }
        )
    return {
        "title": {"text": "路线多维对比", "left": "center"},
        "tooltip": {"trigger": "item"},
        "legend": {"top": 28},
        "color": _PALETTE,
        "radar": {"indicator": indicators, "center": ["50%", "58%"], "radius": "62%"},
        "series": [{"type": "radar", "data": data}],
    }
