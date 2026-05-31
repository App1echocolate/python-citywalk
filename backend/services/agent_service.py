# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""问数 Agent：自然语言 → 意图识别 → 调用白名单工具 → 结构化回答。

设计原则：
- 默认使用规则匹配意图，**无需任何 API Key 即可离线运行**；
- 数字结论一律由 pandas（agent_tools）计算，LLM 不参与数值计算，避免幻觉。
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import pandas as pd

from services import agent_tools

# 归一品类关键词（用户问句里出现即识别）
_CATEGORY_HINTS = {
    "美食": ("美食", "吃", "餐饮", "餐厅", "咖啡", "小吃", "饭"),
    "景点": ("景点", "景区", "风景", "博物馆", "公园", "古迹", "玩"),
    "商业": ("商业", "购物", "逛街", "商场", "步行街"),
}


def _detect_cities(question: str, known_cities: List[str]) -> List[str]:
    found = [c for c in known_cities if c and c in question]
    # 去重并保持出现顺序
    ordered: List[str] = []
    for c in sorted(found, key=lambda x: question.find(x)):
        if c not in ordered:
            ordered.append(c)
    return ordered


def _detect_category(question: str) -> str:
    for label, hints in _CATEGORY_HINTS.items():
        if any(h in question for h in hints):
            return label
    return ""


def _detect_int(question: str, default: Optional[int] = None) -> Optional[int]:
    m = re.search(r"(\d{2,5})\s*(米|m|公里|km)?", question)
    if not m:
        return default
    val = int(m.group(1))
    unit = m.group(2) or ""
    if unit in ("公里", "km"):
        val *= 1000
    return val


def answer_question(
    df: pd.DataFrame,
    question: str,
    route: Optional[Dict[str, Any]] = None,
    current_city: str = "",
) -> Dict[str, Any]:
    """主入口：根据问句路由到对应工具。返回 {answer, data, chart_hint, provenance, tool}。"""
    q = (question or "").strip()
    if not q:
        return {"answer": "请输入要查询的问题。", "tool": "none", "data": {}, "provenance": {}}

    known_cities = df["city"].unique().tolist()
    cities = _detect_cities(q, known_cities)
    category = _detect_category(q)

    # 意图1：路线相关分析（占比 / 多样性 / 沿途）
    if route and any(k in q for k in ("路线", "沿途", "占比", "多样性", "这条")):
        if "扩大" in q or "多走" in q or "what" in q.lower() or "假如" in q or "如果" in q:
            pass  # 交给 what-if
        else:
            res = agent_tools.analyze_route_scenery(route)
            res["tool"] = "analyze_route_scenery"
            res["chart_hint"] = "routeRadar"
            return res

    # 意图2：What-if 距离扩展
    if any(k in q for k in ("多走", "扩大", "扩展", "再走", "如果走", "假如")) and ("米" in q or "公里" in q or "km" in q.lower()):
        city = cities[0] if cities else current_city
        extra = _detect_int(q, 800) or 800
        cat = category or "美食"
        res = agent_tools.whatif_distance(df, city=city, base_m=1000, extra_m=extra, category_norm=cat)
        res["tool"] = "whatif_distance"
        res["chart_hint"] = "categoryPie"
        return res

    # 意图3：两城市对比
    if len(cities) >= 2 and any(k in q for k in ("对比", "比较", "哪个", "谁", "vs", "更多", "更高")):
        res = agent_tools.compare_cities(df, cities[0], cities[1], category_norm=category)
        res["tool"] = "compare_cities"
        res["chart_hint"] = "cityCategoryStack"
        return res

    # 意图4（默认）：查询 POI
    city = cities[0] if cities else current_city
    res = agent_tools.query_poi(df, city=city, category_norm=category, keyword="", limit=5)
    res["tool"] = "query_poi"
    res["chart_hint"] = "categoryPie"
    return res


# 供答辩演示的内置示例问句
SAMPLE_QUESTIONS = [
    "北京美食 POI 平均分是多少？",
    "成都和上海哪个城市的景点更多？",
    "当前路线里各品类占比是多少？",
    "如果步行范围多走 800 米，能多覆盖多少美食点？",
]
