import re
from typing import Any, Dict, List, Set, Tuple

import pandas as pd

from services.amap_service import AmapClient
from services.planner import (
    _build_route_variant,
    _clean_and_preprocess,
    _compute_walk_profile,
    _adaptive_candidate_pool,
    _finalize_route_with_timing,
    _prepare_keywords,
    _route_fingerprint,
    _routes_too_similar,
    _try_build_variant_route,
    _variant_tagline,
)
from services.poi_search_service import fetch_route_pois


def _question_keywords(question: str) -> List[str]:
    mapping = {
        "文艺": ["文艺", "咖啡", "书店", "文创"],
        "景点": ["景点", "历史", "古迹", "博物馆"],
        "购物": ["购物", "商场", "逛街"],
        "亲子": ["亲子", "儿童"],
        "夜景": ["夜景", "灯光"],
        "公园": ["公园", "自然"],
        "少走路": [],
        "美食": ["小吃"],
        "咖啡": ["咖啡"],
        "书店": ["书店"],
    }
    extra: List[str] = []
    for key, words in mapping.items():
        if key in question:
            extra.extend(words)
    return extra


def _existing_route_signatures(routes: List[Dict[str, Any]]) -> Tuple[Set[Tuple[str, ...]], Set[frozenset[str]]]:
    sequences: Set[Tuple[str, ...]] = set()
    name_sets: Set[frozenset[str]] = set()
    for route in routes:
        fp = _route_fingerprint(route.get("poi_list", []))
        if fp:
            sequences.add(fp)
            name_sets.add(frozenset(fp))
    return sequences, name_sets


def _is_duplicate_route(route: Dict[str, Any], sequences: Set[Tuple[str, ...]], name_sets: Set[frozenset[str]]) -> bool:
    fp = _route_fingerprint(route.get("poi_list", []))
    if not fp:
        return True
    return fp in sequences or frozenset(fp) in name_sets


def _collect_poi_names(routes: List[Dict[str, Any]]) -> Set[str]:
    names: Set[str] = set()
    for route in routes:
        for poi in route.get("poi_list", []):
            name = str(poi.get("name", "")).strip()
            if name:
                names.add(name)
    return names


def _apply_question_bias(df: pd.DataFrame, question: str) -> pd.DataFrame:
    if df.empty or not question.strip():
        return df
    hints = _question_keywords(question) + [w.strip() for w in re.split(r"[,，、\s]+", question) if w.strip()]
    hints = [h for h in hints if len(h) >= 2][:12]

    def relevance(row: pd.Series) -> float:
        text = f"{row.get('name', '')} {row.get('type', '')} {row.get('category', '')}"
        bonus = 0.0
        for hint in hints:
            if hint in text or hint in question:
                bonus += 0.35
        return bonus

    boosted = df.copy()
    boosted["score"] = boosted.apply(lambda row: float(row["score"]) + relevance(row), axis=1)
    return boosted.sort_values(["score", "open_rank", "distance_to_start"], ascending=[False, False, True])


def _variant_from_question(question: str) -> str:
    if "少走路" in question or "减少绕路" in question:
        return "shortest"
    if "高分" in question or "评分" in question:
        return "score_first"
    return "balanced"


def _filter_out_names(df: pd.DataFrame, excluded_names: Set[str]) -> pd.DataFrame:
    if df.empty or not excluded_names:
        return df
    return df[~df["name"].isin(excluded_names)].copy()


def _attempt_new_route(
    processed: pd.DataFrame,
    start: Tuple[float, float],
    question: str,
    excluded_names: Set[str],
    existing_sequences: Set[Tuple[str, ...]],
    existing_name_sets: Set[frozenset[str]],
    walk_profile,
) -> Dict[str, Any]:
    pool = _filter_out_names(processed, excluded_names)
    if pool.empty:
        return {}
    route = _build_route_variant(
        pool,
        start=start,
        variant=_variant_from_question(question),
        profile=walk_profile,
    )
    if not route:
        return {}
    if _is_duplicate_route(route, existing_sequences, existing_name_sets):
        return {}
    return route


def build_tuned_route(
    amap: AmapClient,
    plan: Dict[str, Any],
    question: str,
    route_index: int = 0,
) -> Dict[str, Any]:
    """根据微调需求重新检索并构建全新路线，不复用已有方案。"""
    city = plan.get("city", "")
    routes = plan.get("routes", [])
    base = routes[route_index] if routes else None
    start_lng = plan.get("start_lng")
    start_lat = plan.get("start_lat")
    if not city or start_lng is None or start_lat is None:
        return {}

    merged_keywords = list(plan.get("keywords_used") or [])
    merged_keywords.extend(_question_keywords(question))
    deduped: List[str] = []
    seen = set()
    for kw in merged_keywords:
        if kw and kw not in seen:
            seen.add(kw)
            deduped.append(kw)

    raw_kw = ",".join(deduped[:8])
    search_keywords, _ = _prepare_keywords(city, raw_kw)
    merged_raw, _ = fetch_route_pois(
        amap,
        city=city,
        keywords=search_keywords,
        start=(float(start_lng), float(start_lat)),
    )
    processed, _ = _clean_and_preprocess(merged_raw, float(start_lng), float(start_lat))
    if processed.empty:
        return {}

    processed = _apply_question_bias(processed, question)
    walk_profile = _compute_walk_profile(processed)
    processed = _adaptive_candidate_pool(
        processed,
        walk_profile,
        plan.get("start_district", ""),
    )
    start = (float(start_lng), float(start_lat))
    existing_sequences, existing_name_sets = _existing_route_signatures(routes)
    all_existing_names = _collect_poi_names(routes)
    base_names = _collect_poi_names([base]) if base else set()

    attempts = [
        all_existing_names,
        base_names,
        set(),
    ]
    route: Dict[str, Any] = {}
    for excluded in attempts:
        route = _attempt_new_route(
            processed,
            start=start,
            question=question,
            excluded_names=excluded,
            existing_sequences=existing_sequences,
            existing_name_sets=existing_name_sets,
            walk_profile=walk_profile,
        )
        if route:
            break

    if not route:
        return {}

    route = _finalize_route_with_timing(route, amap=amap, city=city, start=start)
    if not route:
        return {}

    return {
        "variant": "tuned",
        "city": city,
        "start": plan.get("start_address", city),
        "tagline": _variant_tagline("balanced"),
        "total_distance_km": route.get("total_distance_km"),
        "total_duration_text": route.get("total_duration_text", ""),
        "poi_count": len(route.get("poi_list", [])),
        "poi_list": route["poi_list"],
        "polyline": route["polyline"],
        "category_stats": route.get("category_stats", {}),
        "tuned_reason": question,
    }


def sanitize_answer_text(text: str) -> str:
    if not text:
        return ""
    cleaned = text
    cleaned = re.sub(r"\$\$[\s\S]*?\$\$", "", cleaned)
    cleaned = re.sub(r"\$[^$]+\$", "", cleaned)
    cleaned = re.sub(r"\\[([][\s\S]*?\\[\])]", "", cleaned)
    cleaned = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", cleaned)
    cleaned = re.sub(r"\\[a-zA-Z]+", "", cleaned)
    cleaned = cleaned.replace("**", "").replace("__", "").replace("`", "")
    cleaned = re.sub(r"#{1,6}\s*", "", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()
