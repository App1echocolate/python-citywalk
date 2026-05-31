from typing import Any, Dict, List, Tuple

from services.amap_service import (
    AmapClient,
    estimate_commute_duration_seconds,
    haversine_meters,
)


def compute_route_commute(
    amap: AmapClient,
    start: Tuple[float, float],
    poi_list: List[Dict[str, Any]],
    city: str,
) -> Dict[str, int]:
    """用高德步行/公交路径规划 API 计算整条路线通勤时间与距离。"""
    if not poi_list:
        return {"commute_duration_s": 0, "total_distance_m": 0}

    total_duration = 0
    total_distance = 0
    current = start

    for poi in poi_list:
        dest = (float(poi["lng"]), float(poi["lat"]))
        seg = amap.commute_route(current, dest, city=city)
        seg_duration = int(seg.get("duration", 0))
        seg_distance = int(seg.get("distance", 0))

        if seg_duration <= 0 or seg_distance <= 0:
            fallback_dist = int(haversine_meters(current, dest) * 1.35)
            seg_distance = seg_distance or fallback_dist
            seg_duration = seg_duration or estimate_commute_duration_seconds(fallback_dist)

        total_duration += seg_duration
        total_distance += seg_distance
        current = dest

    return {
        "commute_duration_s": total_duration,
        "total_distance_m": total_distance,
    }
