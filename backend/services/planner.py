# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
import random
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, List, Set, Tuple

import pandas as pd

from services.amap_service import AmapClient, AmapDailyQuotaExceededError, AmapQuotaExceededError, estimate_commute_duration_seconds, haversine_meters
from services.city_data import normalize_city_name
from services.poi_filter import is_valid_citywalk_poi
from services.poi_search_service import fetch_route_pois, is_narrow_keyword_query
from services.input_service import check_city_start_match
from services.time_allocation import MAX_TRIP_HOURS, MEAL_MINUTES, enrich_route_timing, visit_seconds_for_new_poi

# 全局硬上限（任何城市都不得超过）
ABS_MAX_ANCHOR_RADIUS_M = 7000
ABS_MAX_LEG_M = 1200
ABS_MAX_ROUTE_M = 10000
ABS_MIN_ROUTE_POIS = 6
ABS_MAX_ROUTE_POIS = 10
MIN_ROUTE_POI_DIFF = 3
MAX_ROUTE_OVERLAP = 0.45
MIN_CANDIDATES = 28

NORTHEAST_HINTS = {
    "辽宁",
    "吉林",
    "黑龙江",
    "沈阳",
    "大连",
    "长春",
    "哈尔滨",
    "鞍山",
    "锦州",
    "齐齐哈尔",
}

DEFAULT_KEYWORDS = ["小吃", "咖啡", "公园", "历史古迹", "夜景"]
MAX_KEYWORDS = 6

ROUTE_KEYWORD_REPLACE = {
    "美食": "小吃",
    "饭店": "小吃",
    "餐厅": "小吃",
    "火锅": "小吃",
    "烧烤": "小吃",
    "海鲜": "小吃",
    "正餐": "小吃",
}

FOOD_TYPE_HINTS = (
    "餐饮",
    "饭店",
    "餐厅",
    "美食",
    "火锅",
    "烧烤",
    "海鲜",
    "酒楼",
    "料理",
    "快餐",
    "小吃",
    "小吃店",
    "中餐厅",
    "西餐厅",
)


def parse_keywords(raw_keywords: str) -> List[str]:
    if not raw_keywords:
        return DEFAULT_KEYWORDS.copy()
    cleaned = (
        raw_keywords.replace("，", ",")
        .replace("、", ",")
        .replace("；", ",")
        .replace(" ", ",")
        .replace("/", ",")
    )
    values = [x.strip() for x in cleaned.split(",") if x.strip()]
    return values or DEFAULT_KEYWORDS.copy()


def _normalize_route_keywords(keywords: List[str]) -> Tuple[List[str], bool]:
    """路线检索关键词：删除/替换美食类词，返回是否用户曾输入美食。"""
    wanted_food = any(k in {"美食", "饭店", "餐厅", "火锅", "烧烤", "海鲜", "正餐"} for k in keywords)
    normalized: List[str] = []
    seen = set()
    for kw in keywords:
        mapped = ROUTE_KEYWORD_REPLACE.get(kw, kw)
        if mapped not in seen:
            seen.add(mapped)
            normalized.append(mapped)
    if wanted_food and "小吃" not in seen:
        normalized.append("小吃")
    return normalized, wanted_food


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, "", "[]"):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_price(poi: Dict[str, Any]) -> float:
    biz = poi.get("biz_ext", {})
    return _safe_float(biz.get("cost", 0), default=0.0)


def _parse_score(poi: Dict[str, Any]) -> float:
    return _safe_float(poi.get("biz_ext", {}).get("rating", 0), default=0.0)


def _business_open_rank(poi: Dict[str, Any]) -> int:
    business = poi.get("business", {}) if isinstance(poi.get("business"), dict) else {}
    status = str(business.get("status", "")).lower()
    if "open" in status or "营业" in status:
        return 2
    if "close" in status or "休" in status:
        return 0
    return 1


def _poi_category(type_str: str, name_str: str) -> str:
    text = f"{type_str} {name_str}"
    if any(h in text for h in FOOD_TYPE_HINTS):
        return "餐饮"
    if any(h in text for h in ("公园", "风景", "景点", "古迹", "博物馆", "广场", "寺庙", "教堂")):
        return "景点"
    if any(h in text for h in ("商场", "购物", "商业", "步行街", "市集")):
        return "商业"
    if any(h in text for h in ("咖啡", "书店", "文创", "艺术", "画廊", "文艺")):
        return "文艺"
    if any(h in text for h in ("亲子", "儿童", "游乐")):
        return "亲子"
    return "其他"


def _is_food_poi(type_str: str, name_str: str) -> bool:
    return _poi_category(type_str, name_str) == "餐饮"


def _clean_and_preprocess(raw_pois: List[Dict[str, Any]], start_lng: float, start_lat: float) -> Tuple[pd.DataFrame, int]:
    records: List[Dict[str, Any]] = []
    seen = set()
    filtered_non_leisure = 0
    for poi in raw_pois:
        if not poi.get("location") or poi.get("id") in seen:
            continue
        name = poi.get("name", "未知点位")
        type_str = poi.get("type", "未知类型")
        address = poi.get("address", "")
        ok, _reason = is_valid_citywalk_poi(type_str, name, address)
        if not ok:
            filtered_non_leisure += 1
            continue
        seen.add(poi.get("id"))
        lng, lat = map(float, poi["location"].split(","))
        distance_to_start = haversine_meters((start_lng, start_lat), (lng, lat))
        records.append(
            {
                "id": poi.get("id"),
                "name": name,
                "address": address or "暂无地址",
                "type": type_str,
                "category": _poi_category(type_str, name),
                "cityname": poi.get("cityname", ""),
                "adname": poi.get("adname", ""),
                "location_lng": lng,
                "location_lat": lat,
                "distance_to_start": distance_to_start,
                "price": _parse_price(poi),
                "score": _parse_score(poi),
                "open_rank": _business_open_rank(poi),
                "tel": poi.get("tel", ""),
            }
        )

    df = pd.DataFrame(records)
    if df.empty:
        return df, filtered_non_leisure

    if (df["score"] == 0).all():
        df["score"] = 4.2
    else:
        non_zero_mean = df.loc[df["score"] > 0, "score"].mean()
        df.loc[df["score"] == 0, "score"] = non_zero_mean if non_zero_mean else 4.2

    return df, filtered_non_leisure


@dataclass
class WalkProfile:
    """根据本次检索到的 POI 密度，自适应计算步行范围（通用于任意城市）。"""

    max_anchor_radius_m: float
    max_leg_m: float
    max_route_m: float
    min_candidates: int = MIN_CANDIDATES


def _compute_walk_profile(df: pd.DataFrame) -> WalkProfile:
    if df.empty:
        return WalkProfile(3500, 800, 6500)

    dists = df["distance_to_start"].sort_values().tolist()
    n = len(dists)

    def _pct(p: float) -> float:
        idx = min(max(int(n * p), 0), n - 1)
        return float(dists[idx])

    p50, p70, p85 = _pct(0.5), _pct(0.7), _pct(0.85)
    anchor = min(max(p85, 2200), ABS_MAX_ANCHOR_RADIUS_M)
    leg = min(max(p50 * 0.45, 550), ABS_MAX_LEG_M)
    route_m = min(max(anchor * 1.55, 4200), ABS_MAX_ROUTE_M)
    return WalkProfile(anchor, leg, route_m)


def _adaptive_candidate_pool(
    df: pd.DataFrame,
    profile: WalkProfile,
    start_adname: str = "",
) -> pd.DataFrame:
    """以起点为锚点截取候选池：密度高则范围小，密度低则自动放宽。"""
    if df.empty:
        return df

    pool = df[df["distance_to_start"] <= profile.max_anchor_radius_m].copy()
    if len(pool) < profile.min_candidates:
        expanded = min(profile.max_anchor_radius_m * 1.35, ABS_MAX_ANCHOR_RADIUS_M)
        pool = df[df["distance_to_start"] <= expanded].copy()
    if len(pool) < 20:
        pool = df.nsmallest(max(30, profile.min_candidates), "distance_to_start").copy()

    if start_adname:
        same = pool["adname"].astype(str).eq(start_adname)
        pool = pool.copy()
        pool["score"] = pool["score"] + same.astype(float) * 0.25

    return pool.sort_values(["score", "open_rank", "distance_to_start"], ascending=[False, False, True])


def _route_overlap_ratio(a: List[Dict[str, Any]], b: List[Dict[str, Any]]) -> float:
    names_a = {str(p.get("name", "")).strip() for p in a if p.get("name")}
    names_b = {str(p.get("name", "")).strip() for p in b if p.get("name")}
    if not names_a or not names_b:
        return 0.0
    overlap = len(names_a & names_b)
    return overlap / min(len(names_a), len(names_b))


def _route_poi_diff_count(a: List[Dict[str, Any]], b: List[Dict[str, Any]]) -> int:
    names_a = {str(p.get("name", "")).strip() for p in a if p.get("name")}
    names_b = {str(p.get("name", "")).strip() for p in b if p.get("name")}
    return len(names_a.symmetric_difference(names_b))


def _route_fingerprint(poi_list: List[Dict[str, Any]]) -> Tuple[str, ...]:
    return tuple(str(p.get("name", "")).strip() for p in poi_list)


def _routes_too_similar(a: List[Dict[str, Any]], b: List[Dict[str, Any]]) -> bool:
    if _route_fingerprint(a) == _route_fingerprint(b):
        return True
    if _route_overlap_ratio(a, b) > MAX_ROUTE_OVERLAP:
        return True
    if _route_poi_diff_count(a, b) < MIN_ROUTE_POI_DIFF:
        return True
    return False


def _limit_keywords(keywords: List[str]) -> List[str]:
    deduped: List[str] = []
    seen = set()
    for item in keywords:
        if item and item not in seen:
            seen.add(item)
            deduped.append(item)
        if len(deduped) >= MAX_KEYWORDS:
            break
    return deduped


def _prepare_keywords(city: str, raw_keywords: str) -> Tuple[List[str], bool]:
    base, wanted_food = _normalize_route_keywords(parse_keywords(raw_keywords))
    if any(tag in city for tag in NORTHEAST_HINTS):
        for extra in ["洗浴", "烧烤", "温泉"]:
            if extra not in base:
                base.append(extra)
    return _limit_keywords(base), wanted_food


def _filter_route_candidates(df: pd.DataFrame) -> pd.DataFrame:
    """排除餐饮及非休闲类 POI。"""
    if df.empty:
        return df

    def keep_row(row: pd.Series) -> bool:
        if _is_food_poi(str(row["type"]), str(row["name"])):
            return False
        ok, _ = is_valid_citywalk_poi(str(row["type"]), str(row["name"]), str(row.get("address", "")))
        return ok

    return df[df.apply(keep_row, axis=1)].copy()


def _segment_commute_seconds(current: Tuple[float, float], dest: Tuple[float, float]) -> int:
    seg_distance = int(haversine_meters(current, dest) * 1.35)
    return estimate_commute_duration_seconds(seg_distance)


def _segment_distance_m(current: Tuple[float, float], dest: Tuple[float, float]) -> int:
    return int(haversine_meters(current, dest) * 1.35)


def _poi_visit_seconds(category: str, current_poi_count: int) -> int:
    return visit_seconds_for_new_poi(category, current_poi_count)


def _projected_trip_seconds(commute_s: int, visit_s: int) -> int:
    return commute_s + visit_s + MEAL_MINUTES * 60


def _candidate_score(
    poi: Dict[str, Any],
    current: Tuple[float, float],
    variant: str,
    used_categories: Set[str],
    profile: WalkProfile,
    pick_rank: int = 0,
) -> float:
    """统一的候选点评分：三种方案只是权重不同，适用于任意城市/关键词。"""
    dest = (float(poi["location_lng"]), float(poi["location_lat"]))
    leg_m = haversine_meters(current, dest) * 1.35
    dist0 = float(poi.get("distance_to_start", leg_m))
    score = float(poi.get("score", 4.0))
    open_rank = float(poi.get("open_rank", 1))
    cat = str(poi.get("category", "其他"))
    cat_bonus = 1.8 if cat not in used_categories else 0.0
    rank_penalty = pick_rank * 0.05

    if variant == "shortest":
        return -leg_m * 1.4 - dist0 * 0.6 + score * 1.2 + cat_bonus * 0.5 - rank_penalty
    if variant == "score_first":
        return score * 12 + open_rank * 1.5 - dist0 / 700 - leg_m / 900 + cat_bonus - rank_penalty
    return score * 7 + open_rank - dist0 / 900 - leg_m / 650 + cat_bonus * 1.2 - rank_penalty


def _row_to_route_poi(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "address": row["address"],
        "type": row["type"],
        "category": row["category"],
        "price": float(row["price"]),
        "score": float(row["score"]),
        "lng": float(row["location_lng"]),
        "lat": float(row["location_lat"]),
        "distance_to_start": float(row.get("distance_to_start", 0)),
        "tel": row.get("tel", ""),
    }


def _build_route_variant(
    points_df: pd.DataFrame,
    start: Tuple[float, float],
    variant: str,
    profile: WalkProfile,
    max_hours: int = MAX_TRIP_HOURS,
    exclude_ids: Set[str] | None = None,
    pick_offset: int = 0,
    min_route_pois: int = ABS_MIN_ROUTE_POIS,
) -> Dict[str, Any]:
    """
    从起点向外「长」路线：每步选得分最高且满足距离/时长约束的下一个点。
    不再按类别轮询跨区取点，避免全城跳跃。
    """
    if points_df.empty:
        return {}

    exclude_ids = exclude_ids or set()
    route_df = _filter_route_candidates(points_df)
    if exclude_ids:
        route_df = route_df[~route_df["id"].isin(exclude_ids)].copy()
    records = route_df.to_dict("records")
    if len(records) < min_route_pois:
        return {}

    route_points: List[Dict[str, Any]] = []
    used_ids: Set[str] = set()
    used_categories: Set[str] = set()
    current = start
    total_commute_s = 0
    total_visit_s = 0
    total_distance = 0
    max_seconds = max_hours * 3600

    while len(route_points) < ABS_MAX_ROUTE_POIS:
        viable: List[Tuple[float, Dict[str, Any], int]] = []
        for idx, poi in enumerate(records):
            if poi["id"] in used_ids:
                continue
            if float(poi.get("distance_to_start", 0)) > profile.max_anchor_radius_m * 1.05:
                continue
            dest = (float(poi["location_lng"]), float(poi["location_lat"]))
            seg_distance = _segment_distance_m(current, dest)
            if route_points and seg_distance > profile.max_leg_m:
                continue
            if total_distance + seg_distance > profile.max_route_m and len(route_points) >= min_route_pois:
                break
            seg_commute = _segment_commute_seconds(current, dest)
            seg_visit = _poi_visit_seconds(str(poi.get("category", "其他")), len(route_points))
            projected = _projected_trip_seconds(total_commute_s + seg_commute, total_visit_s + seg_visit)
            if projected > max_seconds and len(route_points) >= min_route_pois:
                break
            if projected > max_seconds:
                continue
            rank = max(0, idx - pick_offset)
            s = _candidate_score(poi, current, variant, used_categories, profile, pick_rank=rank)
            viable.append((s, poi, idx))

        if not viable:
            break

        viable.sort(key=lambda x: -x[0])
        top_score = viable[0][0]
        top_candidates = [item for item in viable if item[0] >= top_score - 0.35][:5]
        _, chosen, _ = random.choice(top_candidates)

        dest = (float(chosen["location_lng"]), float(chosen["location_lat"]))
        seg_distance = _segment_distance_m(current, dest)
        seg_commute = _segment_commute_seconds(current, dest)
        seg_visit = _poi_visit_seconds(str(chosen.get("category", "其他")), len(route_points))

        used_ids.add(chosen["id"])
        used_categories.add(str(chosen.get("category", "其他")))
        total_commute_s += seg_commute
        total_visit_s += seg_visit
        total_distance += seg_distance
        route_points.append(_row_to_route_poi(chosen))
        current = dest

    if len(route_points) < min_route_pois:
        return {}

    route_points = _reorder_nearest_neighbor(start, route_points)
    if not _validate_route_geometry(start, route_points, profile):
        route_points = _reorder_nearest_neighbor(start, route_points[:ABS_MAX_ROUTE_POIS])

    total_distance = 0
    total_commute_s = 0
    current = start
    for poi in route_points:
        dest = (float(poi["lng"]), float(poi["lat"]))
        total_distance += _segment_distance_m(current, dest)
        total_commute_s += _segment_commute_seconds(current, dest)
        current = dest

    return {
        "poi_list": route_points,
        "total_distance_m": total_distance,
        "commute_duration_s": total_commute_s,
        "total_duration_s": total_commute_s,
        "polyline": [[p["lat"], p["lng"]] for p in route_points],
        "category_stats": dict(Counter(p["category"] for p in route_points)),
    }


def _validate_route_geometry(
    start: Tuple[float, float],
    points: List[Dict[str, Any]],
    profile: WalkProfile,
) -> bool:
    current = start
    total = 0
    for poi in points:
        dest = (float(poi["lng"]), float(poi["lat"]))
        leg = haversine_meters(current, dest) * 1.35
        if leg > profile.max_leg_m * 1.15:
            return False
        total += leg
        if float(poi.get("distance_to_start", 0)) > profile.max_anchor_radius_m * 1.1:
            return False
        current = dest
    return total <= profile.max_route_m * 1.1


def _reorder_nearest_neighbor(start: Tuple[float, float], points: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按地理邻近重排，避免路线来回折返。"""
    remaining = points.copy()
    ordered: List[Dict[str, Any]] = []
    current = start
    while remaining:
        nearest = min(
            remaining,
            key=lambda p: haversine_meters(current, (float(p["lng"]), float(p["lat"]))),
        )
        ordered.append(nearest)
        remaining.remove(nearest)
        current = (float(nearest["lng"]), float(nearest["lat"]))
    return ordered


def _format_duration(seconds: int) -> str:
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    return f"{hours}小时{minutes}分钟"


def _dedupe_routes(routes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    unique: List[Dict[str, Any]] = []
    for route in routes:
        poi_list = route.get("poi_list", [])
        if not poi_list:
            continue
        if any(_routes_too_similar(poi_list, ex.get("poi_list", [])) for ex in unique):
            continue
        unique.append(route)
    return unique


def _finalize_route_with_timing(
    route: Dict[str, Any],
    amap: AmapClient,
    city: str,
    start: Tuple[float, float],
    max_hours: int = MAX_TRIP_HOURS,
    min_route_pois: int = ABS_MIN_ROUTE_POIS,
) -> Dict[str, Any]:
    if not route.get("poi_list"):
        return {}
    route = enrich_route_timing(route, max_hours=max_hours, amap=amap, city=city, start=start)
    poi_list = route.get("poi_list", [])
    while route.get("total_duration_s", 0) > max_hours * 3600 and len(poi_list) > min_route_pois:
        drop_idx = max(
            range(len(poi_list)),
            key=lambda i: float(poi_list[i].get("distance_to_start", 0)),
        )
        poi_list = [p for j, p in enumerate(poi_list) if j != drop_idx]
        route["poi_list"] = poi_list
        route["category_stats"] = dict(Counter(p["category"] for p in poi_list))
        route = enrich_route_timing(route, max_hours=max_hours, amap=amap, city=city, start=start)
    if len(poi_list) < min_route_pois:
        return {}
    route["poi_count"] = len(poi_list)
    route["total_distance_km"] = round(route.get("total_distance_m", 0) / 1000, 2)
    return route


def _variant_tagline(variant: str) -> str:
    return {
        "balanced": "景点与商圈平衡，适合第一次逛",
        "score_first": "高分必去优先，适合想少踩雷",
        "shortest": "少走冤枉路，适合轻松慢逛",
    }.get(variant, "综合推荐")


def _user_route_insights(routes: List[Dict[str, Any]]) -> Dict[str, Any]:
    compare = []
    for i, route in enumerate(routes):
        pois = route.get("poi_list", [])
        avg_score = round(sum(p.get("score", 0) for p in pois) / max(len(pois), 1), 1)
        compare.append(
            {
                "label": f"方案{i + 1}·{方案名称(route.get('variant', ''))}",
                "variant": route.get("variant"),
                "tagline": _variant_tagline(route.get("variant", "")),
                "distance_km": route.get("total_distance_km"),
                "duration_text": route.get("total_duration_text", ""),
                "poi_count": route.get("poi_count", len(pois)),
                "avg_score": avg_score,
            }
        )
    return {"plan_compare": compare}


def 方案名称(variant: str) -> str:
    return {
        "balanced": "综合推荐",
        "score_first": "高分必去",
        "shortest": "轻松少走路",
        "tuned": "微调方案",
    }.get(variant, "推荐方案")


def _analysis_summary(df: pd.DataFrame) -> Dict[str, Any]:
    if df.empty:
        return {"avg_score": 0, "category_distribution": [], "top_types": []}
    cat_counter = Counter(df["category"].tolist())
    top_types = Counter(df["type"].fillna("未知").tolist()).most_common(6)
    return {
        "avg_score": round(df["score"].mean(), 2),
        "category_distribution": [{"name": k, "count": int(v)} for k, v in cat_counter.most_common()],
        "top_types": [{"name": t[0], "count": int(t[1])} for t in top_types],
    }


def _min_route_pois_for_pool(candidate_count: int) -> int:
    if candidate_count >= 12:
        return ABS_MIN_ROUTE_POIS
    if candidate_count >= 8:
        return 5
    return 4


def _relax_walk_profile(profile: WalkProfile) -> WalkProfile:
    """小城市/稀疏 POI 时放宽单段步行距离，避免路线构建失败。"""
    return WalkProfile(
        max_anchor_radius_m=min(profile.max_anchor_radius_m * 1.35, ABS_MAX_ANCHOR_RADIUS_M),
        max_leg_m=min(max(profile.max_leg_m * 1.55, 900), 2000),
        max_route_m=min(profile.max_route_m * 1.25, ABS_MAX_ROUTE_M),
        min_candidates=max(20, profile.min_candidates - 8),
    )


def _ultra_relax_walk_profile(profile: WalkProfile) -> WalkProfile:
    """极小城市或锚点仍稀疏时的最后兜底。"""
    return WalkProfile(
        max_anchor_radius_m=ABS_MAX_ANCHOR_RADIUS_M,
        max_leg_m=2000,
        max_route_m=ABS_MAX_ROUTE_M,
        min_candidates=15,
    )


COARSE_ANCHOR_KEYWORDS = (
    "万达广场",
    "吾悦广场",
    "步行街",
    "银泰",
    "商贸城",
    "文化广场",
    "中心广场",
    "人民广场",
    "商业中心",
    "古城",
    "十字街",
    "商业街",
    "老街",
    "火车站",
    "高铁站",
    "汽车站",
    "公园",
    "商圈",
    "新天地",
)


def _is_coarse_city_geocode(formatted: str, city: str, start_text: str) -> bool:
    city_key = normalize_city_name(city)
    start = (start_text or "").strip()
    formatted = (formatted or "").strip()
    vague_starts = {
        city,
        city_key,
        f"{city}市",
        f"{city_key}市",
        "市中心",
        f"{city}中心",
        f"{city_key}中心",
        f"{city}市中心",
        f"{city_key}市中心",
    }
    if not start or start in vague_starts:
        return True
    coarse = {city, city_key, f"{city}市", f"{city_key}市"}
    if formatted in coarse or start in coarse:
        return True
    detail_markers = ("路", "街", "号", "大学", "学院", "医院", "公司", "村", "镇", "乡")
    if any(marker in formatted for marker in detail_markers):
        return False
    if "区" in formatted or "县" in formatted:
        return False
    if city_key and (city_key in formatted or city in formatted):
        for suffix in ("市", "盟", "州", "地区"):
            if formatted.endswith(f"{city}{suffix}") or formatted.endswith(f"{city_key}{suffix}"):
                return True
        if formatted.endswith(city) or formatted.endswith(city_key):
            return True
        if len(formatted) <= len(city) + 15:
            return True
    return False


def _score_anchor_hit(
    hit: Dict[str, Any],
    city: str,
    city_key: str,
    origin: Tuple[float, float],
) -> float:
    if not hit.get("lng"):
        return -999.0
    dist = haversine_meters(origin, (float(hit["lng"]), float(hit["lat"])))
    if dist < 800:
        return -999.0
    adname = str(hit.get("adname") or "")
    name = str(hit.get("name") or "")
    score = 0.0
    if 1500 <= dist <= 6500:
        score += 15.0
    elif dist <= 9000:
        score += 8.0
    else:
        score += 2.0
    if adname.endswith("市") and city_key not in adname:
        score -= 20.0
    if "区" in adname:
        score += 10.0
    if any(token in name for token in ("步行街", "万达", "吾悦", "广场", "商圈", "地铁", "文化", "银泰", "商贸")):
        score += 12.0
    if any(token in name for token in ("遗址", "装修", "停业", "酒店", "支行", "营业厅", "车场")):
        score -= 10.0
    return score


def _anchor_note(name: str) -> str:
    return (
        f"您仅填写了城市或未指定具体起点，已自动以「{name}」一带作为规划中心。"
        "补充商圈/地铁站/学校等具体起点可获得更精准路线。"
    )


def _collect_coarse_start_anchors(
    amap: AmapClient,
    city: str,
    lng: float,
    lat: float,
    formatted: str,
    start_text: str,
    limit: int = 4,
) -> List[Dict[str, Any]]:
    if not _is_coarse_city_geocode(formatted, city, start_text):
        return []

    origin = (lng, lat)
    city_key = normalize_city_name(city)
    scored: List[Tuple[float, Dict[str, Any]]] = []
    seen_points: List[Tuple[float, float]] = []

    for keyword in COARSE_ANCHOR_KEYWORDS:
        try:
            hit = amap.resolve_place_in_city(city=city, query=keyword)
        except Exception:
            hit = None
        if not hit or not hit.get("lng"):
            continue
        point = (float(hit["lng"]), float(hit["lat"]))
        if any(haversine_meters(point, seen) < 500 for seen in seen_points):
            continue
        score = _score_anchor_hit(hit, city, city_key, origin)
        if score <= -900:
            continue
        seen_points.append(point)
        scored.append((score, hit))

    scored.sort(key=lambda item: item[0], reverse=True)
    anchors: List[Dict[str, Any]] = []
    for score, hit in scored[:limit]:
        name = str(hit.get("name") or hit.get("formatted_address") or "城市热门区域").strip()
        anchors.append(
            {
                "lng": float(hit["lng"]),
                "lat": float(hit["lat"]),
                "formatted": str(hit.get("formatted_address") or name),
                "adname": str(hit.get("adname") or ""),
                "cityname": str(hit.get("cityname") or city),
                "name": name,
                "note": _anchor_note(name),
                "score": score,
            }
        )
    return anchors


def _fallback_anchor_from_poi_density(
    amap: AmapClient,
    city: str,
    origin: Tuple[float, float],
    raw_keywords: str,
) -> Dict[str, Any] | None:
    """无商圈锚点时，用城市中心附近 POI 密度推断热点区域。"""
    city_key = normalize_city_name(city)
    search_keywords, _ = _prepare_keywords(city, raw_keywords)
    try:
        merged_raw, _ = fetch_route_pois(amap, city=city, keywords=search_keywords, start=origin)
    except Exception:
        return None
    points: List[Tuple[float, float, str]] = []
    for poi in merged_raw:
        location = str(poi.get("location") or "")
        if "," not in location:
            continue
        lng, lat = map(float, location.split(",", 1))
        adname = str(poi.get("adname") or "")
        if adname.endswith("市") and city_key not in adname:
            continue
        dist = haversine_meters(origin, (lng, lat))
        if dist > 12000:
            continue
        points.append((lng, lat, adname))
    if len(points) < 6:
        return None
    points.sort(key=lambda item: haversine_meters(origin, (item[0], item[1])))
    cluster = points[: min(20, len(points))]
    clng = sum(item[0] for item in cluster) / len(cluster)
    clat = sum(item[1] for item in cluster) / len(cluster)
    ad_counter = Counter(item[2] for item in cluster if item[2])
    adname = ad_counter.most_common(1)[0][0] if ad_counter else ""
    name = f"{adname or city}热门区域"
    return {
        "lng": clng,
        "lat": clat,
        "formatted": f"{city}{adname or ''}热门区域",
        "adname": adname,
        "cityname": city,
        "name": name,
        "note": _anchor_note(name),
        "score": 0.0,
    }


def _refine_coarse_start_anchor(
    amap: AmapClient,
    city: str,
    lng: float,
    lat: float,
    formatted: str,
    start_text: str,
) -> Tuple[float, float, str, str, str, str]:
    anchors = _collect_coarse_start_anchors(amap, city, lng, lat, formatted, start_text, limit=1)
    if not anchors:
        return lng, lat, formatted, "", "", ""
    best = anchors[0]
    return (
        best["lng"],
        best["lat"],
        best["formatted"],
        best["adname"],
        best["cityname"],
        best["note"],
    )


def _try_build_variant_route(
    processed: pd.DataFrame,
    start: Tuple[float, float],
    variant: str,
    profile: WalkProfile,
    amap: AmapClient,
    city: str,
    exclude_ids: Set[str],
    existing_plans: List[Dict[str, Any]],
) -> Dict[str, Any]:
    min_pois = _min_route_pois_for_pool(len(processed))
    profiles = [profile, _relax_walk_profile(profile), _ultra_relax_walk_profile(profile)]
    for active_profile in profiles:
        for pick_offset in (0, 2, 5, 8):
            route = _build_route_variant(
                processed,
                start=start,
                variant=variant,
                profile=active_profile,
                exclude_ids=exclude_ids,
                pick_offset=pick_offset,
                min_route_pois=min_pois,
            )
            if not route:
                continue
            route = _finalize_route_with_timing(
                route, amap=amap, city=city, start=start, min_route_pois=min_pois
            )
            if not route:
                continue
            if any(_routes_too_similar(route.get("poi_list", []), p.get("poi_list", [])) for p in existing_plans):
                continue
            return route
    return {}


def _build_routes_at_start(
    amap: AmapClient,
    city: str,
    start_lng: float,
    start_lat: float,
    start_formatted: str,
    start_adname: str,
    geocode_cityname: str,
    raw_keywords: str,
    route_count: int,
) -> Dict[str, Any] | None:
    search_keywords, wanted_food = _prepare_keywords(city, raw_keywords)
    narrow_keywords = is_narrow_keyword_query(search_keywords)
    merged_raw, expanded_keywords = fetch_route_pois(
        amap,
        city=city,
        keywords=search_keywords,
        start=(start_lng, start_lat),
    )

    processed, filtered_non_leisure = _clean_and_preprocess(merged_raw, start_lng, start_lat)
    if processed.empty:
        return None

    walk_profile = _compute_walk_profile(processed)
    processed = _adaptive_candidate_pool(processed, walk_profile, start_adname)
    removed_total = int(len(merged_raw) - len(processed))
    data_summary = _analysis_summary(processed)

    route_variants = ["balanced", "score_first", "shortest"]
    plans: List[Dict[str, Any]] = []
    reserved_ids: Set[str] = set()
    start = (start_lng, start_lat)

    for idx, variant in enumerate(route_variants[: max(route_count, 1)]):
        exclude = set(reserved_ids)
        if idx >= 1 and plans:
            exclude.update(str(p.get("id")) for p in plans[0].get("poi_list", []) if p.get("id"))
        route = _try_build_variant_route(
            processed, start, variant, walk_profile, amap, city, exclude, plans
        )
        if not route:
            continue
        plans.append(
            {
                "variant": variant,
                "city": city,
                "start": start_formatted,
                "tagline": _variant_tagline(variant),
                "total_distance_km": route.get("total_distance_km"),
                "total_duration_text": route.get("total_duration_text", ""),
                "poi_count": len(route.get("poi_list", [])),
                "poi_list": route["poi_list"],
                "polyline": route["polyline"],
                "category_stats": route.get("category_stats", {}),
            }
        )
        for poi in route.get("poi_list", []):
            pid = poi.get("id")
            if pid:
                reserved_ids.add(str(pid))

    plans = _dedupe_routes(plans)
    if not plans:
        return None

    return {
        "city": city,
        "start_lng": start_lng,
        "start_lat": start_lat,
        "start_address": start_formatted,
        "start_district": start_adname,
        "geocode_cityname": geocode_cityname,
        "keywords_used": search_keywords,
        "keywords_expanded": expanded_keywords,
        "wanted_food": wanted_food,
        "walk_profile": walk_profile,
        "merged_raw_count": len(merged_raw),
        "removed_total": removed_total,
        "filtered_non_leisure": filtered_non_leisure,
        "processed_count": int(len(processed)),
        "data_summary": data_summary,
        "routes": plans,
        "narrow_keywords": narrow_keywords,
    }


def build_citywalk_plan(
    amap: AmapClient,
    city: str,
    start_text: str,
    raw_keywords: str,
    route_count: int = 3,
) -> Dict[str, Any]:
    start_lng, start_lat, start_formatted, start_adname, geocode_cityname = amap.geocode(
        city=city, address=start_text
    )
    origin = (start_lng, start_lat)
    coarse = _is_coarse_city_geocode(start_formatted, city, start_text)

    input_warning = check_city_start_match(
        user_city=city,
        start_text=start_text,
        geocode_cityname=geocode_cityname,
        geocode_formatted=start_formatted,
        geocode_adname=start_adname,
    )
    if input_warning:
        raise ValueError(input_warning["message"])

    attempts: List[Dict[str, Any]] = []
    if coarse:
        attempts.extend(
            _collect_coarse_start_anchors(
                amap, city, start_lng, start_lat, start_formatted, start_text, limit=4
            )
        )
    attempts.append(
        {
            "lng": start_lng,
            "lat": start_lat,
            "formatted": start_formatted,
            "adname": start_adname,
            "cityname": geocode_cityname,
            "name": start_formatted,
            "note": "",
            "score": -1.0,
        }
    )

    seen_starts: List[Tuple[float, float]] = []
    unique_attempts: List[Dict[str, Any]] = []
    for attempt in sorted(attempts, key=lambda item: item.get("score", -1), reverse=True):
        point = (float(attempt["lng"]), float(attempt["lat"]))
        if any(haversine_meters(point, seen) < 400 for seen in seen_starts):
            continue
        seen_starts.append(point)
        unique_attempts.append(attempt)

    anchor_note = ""
    result: Dict[str, Any] | None = None
    quota_error: Exception | None = None
    for attempt in unique_attempts:
        try:
            built = _build_routes_at_start(
                amap=amap,
                city=city,
                start_lng=float(attempt["lng"]),
                start_lat=float(attempt["lat"]),
                start_formatted=str(attempt["formatted"]),
                start_adname=str(attempt.get("adname") or ""),
                geocode_cityname=str(attempt.get("cityname") or geocode_cityname),
                raw_keywords=raw_keywords,
                route_count=route_count,
            )
        except (AmapDailyQuotaExceededError, AmapQuotaExceededError) as exc:
            quota_error = exc
            break
        if built:
            result = built
            anchor_note = str(attempt.get("note") or "")
            break

    if quota_error:
        raise quota_error

    if not result:
        try:
            fallback = _fallback_anchor_from_poi_density(amap, city, origin, raw_keywords)
            if fallback:
                built = _build_routes_at_start(
                    amap=amap,
                    city=city,
                    start_lng=float(fallback["lng"]),
                    start_lat=float(fallback["lat"]),
                    start_formatted=str(fallback["formatted"]),
                    start_adname=str(fallback.get("adname") or ""),
                    geocode_cityname=str(fallback.get("cityname") or geocode_cityname),
                    raw_keywords=raw_keywords,
                    route_count=route_count,
                )
                if built:
                    result = built
                    anchor_note = str(fallback.get("note") or "")
        except (AmapDailyQuotaExceededError, AmapQuotaExceededError) as exc:
            raise exc

    if not result:
        raise ValueError(
            "当前起点与关键词附近可用点位不足。系统支持全国实时检索，不需要补充本地数据集；"
            "请改用更具体起点或更宽泛关键词再试。"
        )

    plans = result["routes"]
    walk_profile = result["walk_profile"]
    text_replies = [
        f"以「{result['start_address']}」为中心，在约 {int(walk_profile.max_anchor_radius_m)} 米范围内规划路线。",
        f"检索词：{'、'.join(result['keywords_expanded'][:6])}{'…' if len(result['keywords_expanded']) > 6 else ''}。",
        f"共 {len(plans)} 条方案，步行与停留合计不超过 {MAX_TRIP_HOURS} 小时。",
    ]
    if anchor_note:
        text_replies.insert(0, anchor_note)
    if result.get("narrow_keywords"):
        text_replies.insert(
            1 if anchor_note else 0,
            f"检测到兴趣词较少（{'、'.join(result['keywords_used'])}），已自动扩展检索：{'、'.join(result['keywords_expanded'][:8])}{'…' if len(result['keywords_expanded']) > 8 else ''}。",
        )
    if result["wanted_food"]:
        text_replies.append("检测到您输入了“美食”，路线中已自动改为“小吃+多元点位”，餐饮请查看附近美食推荐。")

    return {
        "city": city,
        "start_lng": result["start_lng"],
        "start_lat": result["start_lat"],
        "start_address": result["start_address"],
        "start_district": result["start_district"],
        "geocode_cityname": result["geocode_cityname"],
        "keywords_used": result["keywords_used"],
        "keywords_expanded": result["keywords_expanded"],
        "wanted_food": result["wanted_food"],
        "user_insights": _user_route_insights(plans),
        "walk_profile": {
            "anchor_radius_m": int(walk_profile.max_anchor_radius_m),
            "max_leg_m": int(walk_profile.max_leg_m),
            "max_route_m": int(walk_profile.max_route_m),
        },
        "data_pipeline": {
            "realtime_fetch": {
                "source": "高德地图Web服务API实时检索",
                "raw_count": result["merged_raw_count"],
            },
            "data_cleaning": {
                "removed_duplicates_and_invalid": result["removed_total"],
                "filtered_non_leisure": result["filtered_non_leisure"],
                "cleaned_count": result["processed_count"],
            },
            "data_analysis": result["data_summary"],
        },
        "text_replies": text_replies,
        "routes": plans,
    }
