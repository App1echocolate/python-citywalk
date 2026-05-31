# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""用户输入解析与城市/起点一致性校验（全国通用，依赖高德实时检索）。"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from services.city_data import (
    expand_place_alias,
    extract_city_and_start_from_location,
    get_all_cities,
    is_known_city,
    match_city_in_text,
    match_city_token,
    normalize_city_name,
)
from services.qa_service import QwenClient

KEYWORD_HINTS = [
    "夜景", "公园", "博物馆", "咖啡", "亲子", "步行街", "历史古迹", "文艺",
    "购物", "美食", "小吃", "温泉", "烧烤", "洗浴", "自然", "古镇",
]

# 兼容旧引用
KNOWN_CITIES = list(get_all_cities())


def _friendly_location_error(exc: Exception) -> str:
    msg = str(exc)
    if "ENGINE_RESPONSE_DATA_ERROR" in msg:
        return (
            "地点名称过于简略或无法识别。请补充所在城市，或使用更完整的地标"
            "（如：××大学深圳研究院、××广场、××地铁站）。"
        )
    return msg


def _strip_city_from_start(start: str, city: str) -> str:
    s = (start or "").strip()
    c = (city or "").strip()
    if not s or not c:
        return s
    c_key = normalize_city_name(c)
    if s in (c, c_key, f"{c}市", f"{c_key}市"):
        return s
    institution_markers = (
        "大学", "学院", "中学", "学校", "景区", "公园", "广场", "地铁", "酒店", "研究院", "校区", "码头", "屿",
    )
    if any(marker in s for marker in institution_markers) and (
        s.startswith(c) or s.startswith(c_key) or s.startswith(f"{c}市") or s.startswith(f"{c_key}市")
    ):
        return s
    for prefix in (f"{c}的", f"{c}市", c, f"{c_key}的", f"{c_key}市", c_key):
        if s.startswith(prefix):
            rest = s[len(prefix) :].strip()
            if len(rest) <= 2 and any(
                token in s for token in ("大学", "学院", "中学", "学校", "一中", "二中", "三中", "研究院")
            ):
                return s
            if len(rest) >= 3:
                s = rest
            break
    return s


def _normalize_place_query(start: str, city: str = "") -> str:
    """通用地点表述规范化：去掉口语后缀，不臆造「××校区」等官方未使用的名称。"""
    s = (start or "").strip()
    if not s:
        return s
    if city:
        s = _strip_city_from_start(s, city)
    for suffix in ("附近", "周边", "这一带", "这边", "一带"):
        if s.endswith(suffix):
            s = s[: -len(suffix)].strip()
    # 用户口语中的「校区」不一定准确（如深圳人大实为研究院），还原为机构主体名供 POI 检索
    if s.endswith("校区") and any(token in s for token in ("大学", "学院", "学校")):
        s = s[: -2].strip()
    s = expand_place_alias(s, city)
    return s


def _should_fallback_to_city_center(start: str) -> bool:
    """短简称或口语化起点在解析失败时，允许回退到城市中心继续规划。"""
    s = (start or "").strip()
    if not s:
        return True
    if len(s) <= 4:
        return True
    vague_tokens = ("附近", "这边", "这儿", "市中心", "老城", "新城", "一中", "二中", "三中", "万达")
    return any(token in s for token in vague_tokens)


def _generate_search_queries(start: str, city: str = "") -> List[str]:
    """为全国任意城市/地点生成多种检索写法。"""
    s = _normalize_place_query(start, city)
    city_key = normalize_city_name(city)
    queries: List[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        value = (value or "").strip()
        if value and value not in seen:
            seen.add(value)
            queries.append(value)

    add(s)
    add(start)
    if city_key:
        if any(token in s for token in ("大学", "学院", "学校")):
            if city_key not in s:
                add(f"{city}{s}")
                add(f"{city_key}{s}")
        add(f"{city_key}{s}")
        add(f"{city}{s}")
    return queries


def _try_resolve_in_city(amap: Any, city: str, start: str) -> tuple[str, bool]:
    city = (city or "").strip()
    start = (start or "").strip()
    if not city or not start:
        return start, False
    normalized = _normalize_place_query(start, city)
    resolved = amap.resolve_place_in_city(city=city, query=normalized)
    if resolved and resolved.get("name"):
        return str(resolved["name"]), True
    if normalized != start:
        resolved = amap.resolve_place_in_city(city=city, query=start)
        if resolved and resolved.get("name"):
            return str(resolved["name"]), True
    return start, False


def _collect_city_candidates_from_geocodes(geocodes: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    seen: set[str] = set()
    candidates: List[Dict[str, str]] = []
    for item in geocodes:
        cityname = normalize_city_name(str(item.get("cityname") or ""))
        if not cityname or cityname in seen:
            continue
        seen.add(cityname)
        candidates.append(
            {
                "city": cityname,
                "formatted_address": str(item.get("formatted_address") or ""),
                "level": str(item.get("level") or ""),
            }
        )
    return candidates


def resolve_location_for_input(
    amap: Any,
    city: str = "",
    start: str = "",
    city_alternatives: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """根据起点推断城市；全国任意城市均通过高德检索定位，无需维护地标白名单。"""
    city = (city or "").strip()
    start = (start or "").strip()
    alts = [str(x).strip() for x in (city_alternatives or []) if str(x).strip()]

    result: Dict[str, Any] = {
        "city": city,
        "start": start,
        "city_candidates": [],
        "needs_city_clarification": False,
        "warning_type": "",
        "warning_title": "",
        "location_note": "",
    }

    if not start and city:
        return result
    if not start and not city:
        result["needs_city_clarification"] = True
        result["warning_type"] = "needs_city_clarification"
        result["warning_title"] = "请补充城市"
        result["location_note"] = "请填写城市，或在上方一句话里说明您在哪里。"
        return result

    if city:
        normalized = _normalize_place_query(start, city)
        if normalized != start:
            result["start"] = normalized
            start = normalized
            result["location_note"] = f"已规范地点表述为「{normalized}」。"

    raw_start = start

    if alts and not city:
        result["city_candidates"] = [{"city": c, "formatted_address": "", "source": "ai"} for c in alts[:8]]
        result["needs_city_clarification"] = True
        result["warning_type"] = "needs_city_clarification"
        result["warning_title"] = "请补充城市"
        result["location_note"] = (
            f"「{raw_start}」可能在多个城市出现（{'、'.join(alts[:6])}），"
            "请在「城市」栏补充您所在的城市。"
        )
        return result

    if city:
        resolved_start, ok = _try_resolve_in_city(amap, city, start)
        if ok:
            result["city"] = city
            result["start"] = resolved_start
            result["needs_city_clarification"] = False
            if resolved_start != raw_start:
                note = f"已定位到{city}的「{resolved_start}」。"
                result["location_note"] = f"{result['location_note']} {note}".strip()
            return result
        if _should_fallback_to_city_center(raw_start):
            result["city"] = city
            result["start"] = city
            result["needs_city_clarification"] = False
            result["warning_type"] = ""
            result["warning_title"] = ""
            result["location_note"] = (
                f"在「{city}」未能精确定位「{raw_start}」，已先回退为「{city}市中心」继续规划。"
                "建议补充更具体起点（商圈/地铁站/学校全称）以获得更精准路线。"
            )
            return result
        result["needs_city_clarification"] = True
        result["warning_type"] = "needs_start_detail"
        result["warning_title"] = "请完善起点"
        result["city_candidates"] = [{"city": city, "formatted_address": "", "source": "hint"}]
        result["location_note"] = (
            f"在「{city}」未能定位「{raw_start}」。"
            f"请尝试更完整名称（如：{city}+学校/商圈/地铁站官方全称）。"
            "系统支持全国城市实时检索，不受本地测试数据集大小限制。"
        )
        return result

    geocodes = amap.geocode_multi(start)
    candidates = _collect_city_candidates_from_geocodes(geocodes)
    if candidates:
        result["city_candidates"] = candidates
        if len(candidates) == 1:
            result["city"] = candidates[0]["city"]
            result["needs_city_clarification"] = False
            note = f"已根据「{start}」识别为 {candidates[0]['city']}。"
            result["location_note"] = f"{result['location_note']} {note}".strip()
            return result
        cities_str = "、".join(c["city"] for c in candidates[:6])
        result["needs_city_clarification"] = True
        result["warning_type"] = "needs_city_clarification"
        result["warning_title"] = "请补充城市"
        result["location_note"] = (
            f"「{raw_start}」匹配到多个城市（{cities_str}），请在「城市」栏补充您所在的城市。"
        )
        return result

    result["needs_city_clarification"] = True
    result["warning_type"] = "needs_start_detail" if city else "needs_city_clarification"
    result["warning_title"] = "请完善起点" if city else "请补充城市"
    result["location_note"] = (
        f"未能定位「{raw_start}」。请补充城市名，或使用更具体的地标（商圈、地铁站、学校全称等）。"
        "系统支持全国城市实时检索，不受本地测试数据集大小限制。"
    )
    return result


def build_location_clarification_warning(resolution: Dict[str, Any]) -> Dict[str, Any]:
    warning_type = str(resolution.get("warning_type") or "needs_city_clarification")
    title = str(resolution.get("warning_title") or ("请完善起点" if warning_type == "needs_start_detail" else "请补充城市"))
    return {
        "type": warning_type,
        "title": title,
        "message": resolution.get("location_note") or "请在「城市」栏填写所在城市。",
        "city_candidates": resolution.get("city_candidates") or [],
    }


def check_city_start_match(
    user_city: str,
    start_text: str,
    geocode_cityname: str,
    geocode_formatted: str,
    geocode_adname: str = "",
) -> Optional[Dict[str, str]]:
    user_key = normalize_city_name(user_city)
    geo_key = normalize_city_name(geocode_cityname)
    start = (start_text or "").strip()
    formatted = geocode_formatted or start or user_city

    warnings: List[str] = []

    if user_key and geo_key and user_key not in geo_key and geo_key not in user_key:
        warnings.append(
            f"您填写的城市是「{user_city}」，但起点解析到了「{formatted}」（属 {geocode_cityname}）。"
            f"请确认城市与起点是否匹配，否则路线可能偏离预期。"
        )

    if start:
        if not (user_key and (start.startswith(user_city) or start.startswith(user_key))):
            for other in get_all_cities():
                other_key = normalize_city_name(other)
                if other_key == user_key or len(other) <= 2:
                    continue
                if other in start and (
                    start.startswith(f"{other}的")
                    or start.startswith(other)
                    or f"在{other}" in start
                    or f"从{other}" in start
                    or f"{other}市" in start
                ):
                    warnings.append(
                        f"起点「{start}」里出现了「{other}」，与您选择的城市「{user_city}」可能不一致，请核对后再生成。"
                    )
                    break

    if not warnings:
        return None

    return {
        "type": "city_start_mismatch",
        "title": "城市与起点可能不匹配",
        "message": " ".join(warnings),
    }


def _keywords_from_text(text: str) -> str:
    found = [k for k in KEYWORD_HINTS if k in (text or "")]
    return ",".join(dict.fromkeys(found))


def _is_keyword_only_segment(segment: str) -> bool:
    s = (segment or "").strip().strip("，,")
    if not s:
        return False
    if s in KEYWORD_HINTS:
        return True
    if not _keywords_from_text(s):
        return False
    remainder = s
    for hint in KEYWORD_HINTS:
        remainder = remainder.replace(hint, "")
    remainder = re.sub(r"(想|要|去|逛|看|玩|转转|看看|一下|有些|还有|附近|周边)", "", remainder).strip()
    return len(remainder) <= 1


def _parse_comma_intent_after_wozai(raw: str) -> Dict[str, str]:
    """
    解析「我在A，B，C」：
    - 末尾纯兴趣词 → 关键词
    - 中间段 → 起点
    - 首段 → 省+市 或 城市
    例：我在福建厦门鼓浪屿，公园 → 厦门 / 鼓浪屿 / 公园
    """
    m = re.search(r"我在\s*(.+)$", raw)
    if not m:
        return {}
    parts = [p.strip() for p in re.split(r"[，,]+", m.group(1)) if p.strip()]
    if len(parts) < 2:
        return {}

    keyword_segments: List[str] = []
    while parts and _is_keyword_only_segment(parts[-1]):
        keyword_segments.insert(0, parts.pop())

    keywords = _keywords_from_text("，".join(keyword_segments))
    if not parts:
        return {"keywords": keywords}

    if len(parts) == 1:
        city, start = extract_city_and_start_from_location(parts[0])
    else:
        city, _ = extract_city_and_start_from_location(parts[0])
        if not city:
            city = match_city_in_text(parts[0]) or match_city_in_text("".join(parts))
        start = parts[-1]
        if city:
            city_key = normalize_city_name(city)
            if start.startswith(city) or start.startswith(city_key) or start.startswith(f"{city}市"):
                start = _normalize_place_query(start, city)
            else:
                start = _normalize_place_query(_strip_city_from_start(start, city), city)

    result: Dict[str, str] = {}
    if city:
        result["city"] = city
    if start and not _is_keyword_only_segment(start):
        result["start"] = start
    if keywords:
        result["keywords"] = keywords
    return result


def _fix_keyword_start_swap(city: str, start: str, keywords: str, raw: str) -> tuple[str, str, str]:
    """若起点被误填成兴趣词，尝试从原文重新抽取地点。"""
    start = (start or "").strip()
    keywords = (keywords or "").strip()
    if start not in KEYWORD_HINTS and start not in {k.strip() for k in keywords.split(",") if k.strip()}:
        return city, start, keywords

    extra_kw = _keywords_from_text(start)
    keywords = ",".join(dict.fromkeys([k for k in (keywords + "," + extra_kw).split(",") if k.strip()]))

    m = re.search(r"我在\s*([^，,]+)", raw)
    if m:
        loc_city, loc_start = extract_city_and_start_from_location(m.group(1).strip())
        if loc_city:
            city = loc_city
        if loc_start and loc_start not in KEYWORD_HINTS and not _is_keyword_only_segment(loc_start):
            start = loc_start
        else:
            start = ""
    else:
        start = ""

    if city and start:
        start = _normalize_place_query(_strip_city_from_start(start, city), city)
    return city, start, keywords


def _local_parse_intent(text: str) -> Dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        return {"city": "", "start": "", "keywords": "", "parse_note": "请输入描述", "source": "local"}

    city = match_city_in_text(raw)
    start = ""
    keywords = ""

    comma_parsed = _parse_comma_intent_after_wozai(raw)
    if comma_parsed:
        city = comma_parsed.get("city") or city
        start = comma_parsed.get("start") or start
        keywords = comma_parsed.get("keywords") or keywords

    m_combo = re.search(r"我在\s*([^，,。！？\n]{2,24})\s*[，,]\s*([^，,。！？\n]{1,40})", raw)
    if m_combo and not start:
        city_part = m_combo.group(1).strip()
        rest = m_combo.group(2).strip()
        if _is_keyword_only_segment(rest):
            parsed_city, parsed_start = extract_city_and_start_from_location(city_part)
            if parsed_city:
                city = parsed_city
            if parsed_start and not _is_keyword_only_segment(parsed_start):
                start = _normalize_place_query(parsed_start, city)
            kw = _keywords_from_text(rest)
            if kw:
                keywords = kw
        else:
            start_part = re.split(r"[，,]", rest, maxsplit=1)[0].strip()
            start_part = re.sub(r"(想|要|去|逛|看|玩|转转|看看).*$", "", start_part).strip()
            matched_city = match_city_token(city_part) or extract_city_and_start_from_location(city_part)[0]
            if not matched_city and is_known_city(city_part):
                matched_city = city_part
            if matched_city and start_part and not is_known_city(start_part):
                city = matched_city
                start = _normalize_place_query(start_part, city)
            elif matched_city and not start_part:
                city = matched_city

    m_campus = re.search(r"在([^的，,。！？]{1,12})的([^，,。！？]{2,30})", raw)
    if m_campus:
        city_part = m_campus.group(1).strip()
        start_part = m_campus.group(2).strip()
        matched = match_city_token(city_part)
        if matched:
            city = matched
            start = _normalize_place_query(start_part, city)

    if not start:
        m = re.search(r"(?:我现在在|我在|目前在|位于|起点在|从)([^，,。！？\s]{2,30})", raw)
        start = m.group(1).strip() if m else ""
        if start and city:
            start = _normalize_place_query(_strip_city_from_start(start, city), city)
        if start and city and city in start and len(start) <= len(city) + 1:
            start = ""

    if not start:
        m2 = re.search(r"在([^，,。！？]{2,24}?)(?:附近|这边|这|逛|看|玩|转转)", raw)
        if m2:
            candidate = m2.group(1).strip()
            if not is_known_city(candidate):
                if city:
                    candidate = _strip_city_from_start(candidate, city)
                start = _normalize_place_query(candidate, city)

    if city and start:
        start = _normalize_place_query(_strip_city_from_start(start, city), city)

    if not keywords:
        keywords = _keywords_from_text(raw)

    city, start, keywords = _fix_keyword_start_swap(city, start, keywords, raw)

    notes = []
    if city:
        notes.append(f"城市：{city}")
    if start:
        notes.append(f"起点：{start}")
    if keywords:
        notes.append(f"兴趣：{keywords}")
    parse_note = "本地解析：" + ("；".join(notes) if notes else "未能识别，请手动补充")

    return {
        "city": city,
        "start": start,
        "keywords": keywords,
        "parse_note": parse_note,
        "source": "local",
    }


def parse_natural_language(
    text: str,
    qwen: QwenClient,
    amap: Any = None,
) -> Dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        return {"city": "", "start": "", "keywords": "", "parse_note": "请输入一句话描述", "source": "none"}

    city = ""
    start = ""
    keywords = ""
    parse_note = ""
    source = "none"
    city_alternatives: List[str] = []

    if qwen.api_key:
        try:
            parsed = qwen.parse_travel_intent(raw)
            city = str(parsed.get("city", "")).strip()
            start = str(parsed.get("start", "")).strip()
            keywords = str(parsed.get("keywords", "")).strip()
            parse_note = str(parsed.get("summary") or "").strip()
            alts = parsed.get("city_alternatives") or []
            if isinstance(alts, list):
                city_alternatives = [str(x).strip() for x in alts if str(x).strip()]
            if city or start or keywords:
                source = "ai"
        except Exception:
            pass

    if source != "ai":
        local = _local_parse_intent(raw)
        city = local.get("city", "")
        start = local.get("start", "")
        keywords = local.get("keywords", "")
        parse_note = local.get("parse_note", "")
        source = "local"
        parse_note = parse_note + "（未配置千问 Key 或 AI 暂不可用时使用）"

    if not city:
        city = match_city_in_text(raw)
    if city and start:
        start = _normalize_place_query(_strip_city_from_start(start, city), city)

    city, start, keywords = _fix_keyword_start_swap(city, start, keywords, raw)

    data: Dict[str, Any] = {
        "city": city,
        "start": start,
        "keywords": keywords,
        "parse_note": parse_note or "已解析您的描述，请确认后生成路线。",
        "source": source,
        "city_candidates": [],
        "needs_city_clarification": False,
        "warning_type": "",
        "warning_title": "",
        "location_note": "",
    }

    if amap is not None and start:
        resolution = resolve_location_for_input(
            amap,
            city=city,
            start=start,
            city_alternatives=city_alternatives,
        )
        data["city"] = resolution.get("city") or city
        data["start"] = resolution.get("start") or start
        data["city_candidates"] = resolution.get("city_candidates") or []
        data["needs_city_clarification"] = bool(resolution.get("needs_city_clarification"))
        data["warning_type"] = str(resolution.get("warning_type") or "")
        data["warning_title"] = str(resolution.get("warning_title") or "")
        data["location_note"] = resolution.get("location_note") or ""
        if resolution.get("location_note"):
            if data["needs_city_clarification"]:
                data["parse_note"] = resolution["location_note"]
            elif data["city"] and not city:
                data["parse_note"] = (
                    f"{parse_note or 'AI 已解析您的描述'} {resolution['location_note']}".strip()
                )
            elif resolution.get("location_note"):
                data["parse_note"] = (
                    f"{parse_note or '已解析您的描述，请确认后生成路线。'} {resolution['location_note']}".strip()
                )

    return data
