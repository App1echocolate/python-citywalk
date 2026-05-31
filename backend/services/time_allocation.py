from typing import Any, Dict, List, Optional, Tuple

from services.amap_service import AmapClient
from services.commute_service import compute_route_commute

MAX_TRIP_HOURS = 5
MEAL_MINUTES = 30

VISIT_MINUTES = {
    "景点": 25,
    "商业": 18,
    "文艺": 22,
    "亲子": 25,
    "餐饮": 25,
    "其他": 15,
}


def _format_duration(seconds: int) -> str:
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    if hours <= 0:
        return f"{minutes}分钟"
    return f"{hours}小时{minutes}分钟"


def poi_count_visit_scale(total_pois: int) -> float:
    """点位越多，单点平均停留越短。"""
    if total_pois <= 4:
        return 1.0
    if total_pois <= 6:
        return 0.88
    if total_pois <= 8:
        return 0.78
    return 0.68


def visit_minutes_for_poi(category: str, poi_index: int, total_pois: int) -> int:
    """按类型给基础时长，再随总点数与点位序号递减。"""
    base = VISIT_MINUTES.get(category, 15)
    count_scale = poi_count_visit_scale(max(total_pois, poi_index))
    position_scale = max(0.82, 1.0 - (poi_index - 1) * 0.04)
    minutes = int(base * count_scale * position_scale)
    return max(10, minutes)


def estimate_visit_seconds(poi_list: List[Dict[str, Any]]) -> int:
    total_pois = len(poi_list)
    if total_pois == 0:
        return 0
    total_minutes = sum(
        visit_minutes_for_poi(p.get("category", "其他"), i + 1, total_pois)
        for i, p in enumerate(poi_list)
    )
    return total_minutes * 60


def visit_seconds_for_new_poi(category: str, current_poi_count: int) -> int:
    """路线构建阶段：按即将加入后的点位数量估算该点停留时间。"""
    projected_total = max(current_poi_count + 1, 6)
    return visit_minutes_for_poi(category, current_poi_count + 1, projected_total) * 60


def estimate_trip_seconds(
    commute_seconds: int,
    poi_list: List[Dict[str, Any]],
    max_hours: int = MAX_TRIP_HOURS,
) -> Dict[str, int]:
    commute_s = max(0, int(commute_seconds))
    meal_s = MEAL_MINUTES * 60
    max_total_s = max_hours * 3600
    raw_visit_s = estimate_visit_seconds(poi_list)

    budget_visit_s = max_total_s - commute_s - meal_s
    if budget_visit_s <= 0:
        visit_s = min(raw_visit_s, max(600, 12 * 60 * len(poi_list)))
    elif raw_visit_s > budget_visit_s:
        visit_s = int(budget_visit_s)
    else:
        visit_s = raw_visit_s

    total_s = min(commute_s + visit_s + meal_s, max_total_s)
    return {
        "commute_s": commute_s,
        "visit_s": visit_s,
        "meal_s": meal_s,
        "total_s": total_s,
    }


def enrich_route_timing(
    route: Dict[str, Any],
    max_hours: int = MAX_TRIP_HOURS,
    amap: Optional[AmapClient] = None,
    city: str = "",
    start: Optional[Tuple[float, float]] = None,
) -> Dict[str, Any]:
    poi_list = route.get("poi_list", [])

    if amap and city and start and poi_list:
        commute_result = compute_route_commute(amap, start, poi_list, city=city)
        commute_s = commute_result["commute_duration_s"]
        if commute_result["total_distance_m"] > 0:
            route["total_distance_m"] = commute_result["total_distance_m"]
            route["total_distance_km"] = round(commute_result["total_distance_m"] / 1000, 2)
    else:
        commute_s = int(route.get("commute_duration_s") or route.get("total_duration_s") or 0)

    timing = estimate_trip_seconds(commute_s, poi_list, max_hours=max_hours)

    route["commute_duration_s"] = timing["commute_s"]
    route["commute_duration_text"] = _format_duration(timing["commute_s"])
    route["visit_duration_s"] = timing["visit_s"]
    route["visit_duration_text"] = _format_duration(timing["visit_s"])
    route["walk_duration_s"] = timing["commute_s"]
    route["walk_duration_text"] = _format_duration(timing["commute_s"])
    route["total_duration_s"] = timing["total_s"]
    route["total_duration_text"] = _format_duration(timing["total_s"])
    route["total_duration_minutes"] = timing["total_s"] // 60
    route["transit_note"] = "通勤时间为高德步行/公交路径规划，游玩时间随点位数量递减"
    return route
