# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""问数 Agent 的白名单工具集：所有数字均由 pandas 计算，LLM 不直接执行代码。"""
from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

from services import analytics_service as A

CATEGORY_NORMS = ["景点", "美食", "商业", "其他"]


def query_poi(df: pd.DataFrame, city: str = "", category_norm: str = "", keyword: str = "", limit: int = 5) -> Dict[str, Any]:
    """查询某城市某品类评分最高的若干 POI。"""
    res = A.query_top_pois(df, city=city, category_norm=category_norm, keyword=keyword, limit=limit)
    items = res["items"]
    summary = res["summary"]
    if not items:
        answer = f"未找到匹配的 POI（城市={city or '全部'}，品类={category_norm or '全部'}，关键词={keyword or '无'}）。"
    else:
        names = "、".join(i["name"] for i in items[:limit])
        avg = summary.get("avg_score")
        answer = (
            f"{city or '全部城市'}{('的' + category_norm) if category_norm else ''}"
            f"共匹配 {summary['matched']} 个 POI，平均评分 {avg}。"
            f"评分最高的有：{names}。"
        )
    provenance = {
        "tool": "query_poi",
        "filters": {"city": city, "category_norm": category_norm, "keyword": keyword},
        "matched": summary.get("matched"),
    }
    return {"answer": answer, "data": res, "provenance": provenance}


def compare_cities(df: pd.DataFrame, city_a: str, city_b: str, category_norm: str = "") -> Dict[str, Any]:
    """对比两城市某品类的 POI 数量与平均评分。"""
    def stat(c: str) -> Dict[str, Any]:
        sub = A.filter_pois(df, city=c, category_norm=category_norm)
        return {
            "city": c,
            "count": int(len(sub)),
            "avg_score": round(float(sub["score"].mean()), 3) if len(sub) else None,
        }

    sa, sb = stat(city_a), stat(city_b)
    label = category_norm or "全部品类"
    if sa["count"] == 0 and sb["count"] == 0:
        answer = f"{city_a} 与 {city_b} 均未找到 {label} 相关 POI。"
    else:
        more = city_a if sa["count"] >= sb["count"] else city_b
        higher = (
            city_a
            if (sa["avg_score"] or 0) >= (sb["avg_score"] or 0)
            else city_b
        )
        answer = (
            f"{label}方面：{city_a} 有 {sa['count']} 个（均分 {sa['avg_score']}），"
            f"{city_b} 有 {sb['count']} 个（均分 {sb['avg_score']}）。"
            f"数量更多的是 {more}，平均评分更高的是 {higher}。"
        )
    return {
        "answer": answer,
        "data": {"a": sa, "b": sb, "category_norm": category_norm},
        "provenance": {"tool": "compare_cities", "cities": [city_a, city_b], "category_norm": category_norm},
    }


def analyze_route_scenery(route: Dict[str, Any]) -> Dict[str, Any]:
    """分析已生成路线的品类构成与多样性。"""
    cats: List[str] = route.get("category_sequence", [])
    if not cats:
        return {"answer": "当前没有可分析的路线，请先生成路线。", "data": {}, "provenance": {"tool": "analyze_route_scenery"}}
    share = A.category_share(cats)
    entropy = A.diversity_entropy(cats)
    share_text = "、".join(f"{k} {round(v * 100)}%" for k, v in share.items())
    answer = (
        f"该路线共 {len(cats)} 个停留点，品类构成：{share_text}；"
        f"多样性熵为 {entropy}（越高代表景食越均衡）。"
    )
    return {
        "answer": answer,
        "data": {"category_share": share, "diversity_entropy": entropy, "count": len(cats)},
        "provenance": {"tool": "analyze_route_scenery"},
    }


def whatif_distance(df: pd.DataFrame, city: str, base_m: int = 1000, extra_m: int = 800, category_norm: str = "美食") -> Dict[str, Any]:
    """What-if：步行半径从 base_m 扩展到 base_m+extra_m，新增多少某品类 POI。"""
    sub = A.filter_pois(df, city=city, category_norm=category_norm)
    if "distance_to_start_m" not in sub.columns or sub.empty:
        return {
            "answer": f"{city} 缺少距离数据，无法进行 What-if 分析。",
            "data": {},
            "provenance": {"tool": "whatif_distance"},
        }
    within_base = int((sub["distance_to_start_m"] <= base_m).sum())
    within_ext = int((sub["distance_to_start_m"] <= base_m + extra_m).sum())
    added = within_ext - within_base
    answer = (
        f"在 {city}，步行半径从 {base_m} 米扩大到 {base_m + extra_m} 米，"
        f"{category_norm} POI 从 {within_base} 个增加到 {within_ext} 个，"
        f"多走 {extra_m} 米可多覆盖 {added} 个{category_norm}点。"
    )
    return {
        "answer": answer,
        "data": {"within_base": within_base, "within_ext": within_ext, "added": added},
        "provenance": {"tool": "whatif_distance", "city": city, "base_m": base_m, "extra_m": extra_m},
    }
