from typing import Any, Dict, List, Tuple

from services.amap_service import AmapClient, haversine_meters


FOOD_SEARCH_KEYWORDS = ["美食", "餐厅", "特色小吃"]


def _parse_poi_record(poi: Dict[str, Any], ref_lng: float, ref_lat: float) -> Dict[str, Any]:
    lng, lat = map(float, poi["location"].split(","))
    biz = poi.get("biz_ext", {}) or {}
    price_raw = biz.get("cost", 0)
    try:
        price = float(price_raw) if price_raw not in (None, "", "[]") else 0.0
    except (TypeError, ValueError):
        price = 0.0
    score_raw = biz.get("rating", 0)
    try:
        score = float(score_raw) if score_raw not in (None, "", "[]") else 0.0
    except (TypeError, ValueError):
        score = 0.0

    return {
        "id": poi.get("id"),
        "name": poi.get("name", "未知餐厅"),
        "address": poi.get("address", "暂无地址"),
        "type": poi.get("type", "餐饮"),
        "price": price,
        "score": score if score > 0 else 4.0,
        "tel": poi.get("tel", ""),
        "lng": lng,
        "lat": lat,
        "distance_m": int(haversine_meters((ref_lng, ref_lat), (lng, lat))),
    }


def fetch_nearby_food(
    amap: AmapClient,
    city: str,
    route_pois: List[Dict[str, Any]],
    limit: int = 20,
) -> Dict[str, Any]:
    if not route_pois:
        return {"items": [], "summary": "当前路线暂无点位，无法推荐附近美食。"}

    anchor = route_pois[len(route_pois) // 2]
    ref_lng, ref_lat = float(anchor["lng"]), float(anchor["lat"])

    merged: List[Dict[str, Any]] = []
    seen = set()
    for keyword in FOOD_SEARCH_KEYWORDS:
        pois = amap.search_around(
            city=city,
            location=(ref_lng, ref_lat),
            keyword=keyword,
            radius=2500,
            page_size=15,
        )
        for poi in pois:
            pid = poi.get("id")
            if not pid or pid in seen:
                continue
            seen.add(pid)
            merged.append(_parse_poi_record(poi, ref_lng, ref_lat))

    route_ids = {p.get("name") for p in route_pois}
    filtered = [x for x in merged if x["name"] not in route_ids]
    filtered.sort(key=lambda x: (-x["score"], x["distance_m"]))
    items = filtered[:limit]

    return {
        "anchor_name": anchor.get("name", "路线中点"),
        "radius_m": 2500,
        "count": len(items),
        "items": items,
        "summary": f"已基于路线中点「{anchor.get('name', '未知')}」周边检索到 {len(items)} 家餐饮推荐。",
    }
