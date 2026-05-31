from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Tuple

from services.amap_service import AmapClient, estimate_walk_duration_seconds, haversine_meters


def _segment_walk(
    amap: AmapClient,
    origin: Tuple[float, float],
    dest: Tuple[float, float],
    poi: Dict[str, Any],
    index: int,
) -> Dict[str, Any]:
    seg = amap.walking_route(origin, dest)
    seg_distance = seg["distance"]
    seg_duration = seg["duration"]
    if seg_distance <= 0:
        seg_distance = int(haversine_meters(origin, dest) * 1.35)
    if seg_duration <= 0:
        seg_duration = estimate_walk_duration_seconds(seg_distance)
    return {
        "index": index,
        "name": poi["name"],
        "distance_m": seg_distance,
        "duration_s": seg_duration,
        "polyline": seg.get("polyline") or [],
        "dest_lat": float(poi["lat"]),
        "dest_lng": float(poi["lng"]),
    }


def build_walking_path(
    amap: AmapClient,
    start: Tuple[float, float],
    poi_list: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """为地图绘制获取贴合道路的步行折线（按需调用，不影响主流程速度）。"""
    if not poi_list:
        return {"polyline": [], "total_distance_m": 0, "total_duration_s": 0, "segments": []}

    segments_by_idx: Dict[int, Dict[str, Any]] = {}
    origins: List[Tuple[float, float]] = [start]
    for poi in poi_list:
        origins.append((float(poi["lng"]), float(poi["lat"])))

    max_workers = min(6, len(poi_list))
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [
            pool.submit(
                _segment_walk,
                amap,
                origins[i],
                origins[i + 1],
                poi_list[i],
                i + 1,
            )
            for i in range(len(poi_list))
        ]
        for future in as_completed(futures):
            seg = future.result()
            segments_by_idx[seg["index"]] = seg

    full_polyline: List[List[float]] = [[start[1], start[0]]]
    segments: List[Dict[str, Any]] = []
    total_distance = 0
    total_duration = 0

    for idx in range(1, len(poi_list) + 1):
        seg = segments_by_idx[idx]
        seg_distance = seg["distance_m"]
        seg_duration = seg["duration_s"]
        total_distance += seg_distance
        total_duration += seg_duration

        if seg["polyline"]:
            if full_polyline and seg["polyline"][0] == full_polyline[-1]:
                full_polyline.extend(seg["polyline"][1:])
            else:
                full_polyline.extend(seg["polyline"])
        else:
            full_polyline.append([seg["dest_lat"], seg["dest_lng"]])

        segments.append(
            {
                "index": seg["index"],
                "name": seg["name"],
                "distance_m": seg_distance,
                "duration_s": seg_duration,
            }
        )

    return {
        "polyline": full_polyline,
        "total_distance_m": total_distance,
        "total_duration_s": total_duration,
        "segments": segments,
    }
