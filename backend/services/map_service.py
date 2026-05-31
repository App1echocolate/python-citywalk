from typing import Any, Dict, List, Tuple
from urllib.parse import urlencode

from services.amap_service import AmapClient, amap_http_get


def _route_center_and_zoom(poi_list: List[Dict[str, Any]]) -> Tuple[float, float, int]:
    lngs = [float(p["lng"]) for p in poi_list]
    lats = [float(p["lat"]) for p in poi_list]
    center_lng = sum(lngs) / len(lngs)
    center_lat = sum(lats) / len(lats)
    span = max(max(lngs) - min(lngs), max(lats) - min(lats), 0.01)
    if span > 0.08:
        zoom = 12
    elif span > 0.04:
        zoom = 13
    elif span > 0.02:
        zoom = 14
    else:
        zoom = 15
    return center_lng, center_lat, zoom


def build_static_map_url(amap: AmapClient, route: Dict[str, Any], size: str = "900*420") -> str:
    poi_list = route.get("poi_list", [])
    if not poi_list:
        raise ValueError("路线无点位，无法生成地图")

    center_lng, center_lat, zoom = _route_center_and_zoom(poi_list)
    markers: List[str] = []
    for idx, poi in enumerate(poi_list, start=1):
        markers.append(f"mid,0x933cff,{idx}:{poi['lng']},{poi['lat']}")

    path_points: List[str] = []
    polyline = route.get("polyline") or []
    if polyline:
        for pt in polyline:
            path_points.append(f"{pt[1]},{pt[0]}")
    else:
        for poi in poi_list:
            path_points.append(f"{poi['lng']},{poi['lat']}")

    params = {
        "key": amap.api_key,
        "location": f"{center_lng},{center_lat}",
        "zoom": zoom,
        "size": size,
        "markers": "|".join(markers),
    }
    if len(path_points) >= 2:
        params["paths"] = f"5,0x4a59ff,1,,:{';'.join(path_points)}"

    return f"https://restapi.amap.com/v3/staticmap?{urlencode(params)}"


def fetch_static_map_image(amap: AmapClient, route: Dict[str, Any]) -> bytes:
    url = build_static_map_url(amap, route)
    resp = amap_http_get(url, timeout=amap.timeout)
    resp.raise_for_status()
    if resp.headers.get("Content-Type", "").startswith("application/json"):
        raise ValueError("地图生成失败，请稍后重试")
    return resp.content
