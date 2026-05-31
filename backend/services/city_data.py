# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""全国城市名录加载与文本匹配。"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import List

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "china_cities.json"
CUSTOM_ALIAS_PATH = Path(__file__).resolve().parent.parent / "data" / "place_aliases.json"


@lru_cache(maxsize=1)
def get_all_cities() -> tuple[str, ...]:
    if DATA_PATH.exists():
        try:
            data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list) and data:
                return tuple(dict.fromkeys(str(x).strip() for x in data if str(x).strip()))
        except (OSError, json.JSONDecodeError):
            pass
    return ("北京", "上海", "广州", "深圳", "成都", "杭州", "武汉", "西安", "南京", "重庆")


@lru_cache(maxsize=1)
def get_city_keys() -> frozenset[str]:
    return frozenset(normalize_city_name(c) for c in get_all_cities())


def normalize_city_name(name: str) -> str:
    return re.sub(r"[省市自治区特别行政区]$", "", (name or "").strip())


def is_known_city(name: str) -> bool:
    return normalize_city_name(name) in get_city_keys()


def match_city_in_text(text: str) -> str:
    """从文本中匹配最长城市名（支持全国地级市/县级市常用名）。"""
    raw = (text or "").strip()
    if not raw:
        return ""
    for city in get_all_cities():
        if city in raw:
            return city
    m = re.search(r"([\u4e00-\u9fff]{2,8}?)市", raw)
    if m:
        candidate = normalize_city_name(m.group(1))
        if candidate in get_city_keys():
            for city in get_all_cities():
                if normalize_city_name(city) == candidate:
                    return city
    return ""


def match_city_token(token: str) -> str:
    token = (token or "").strip()
    if not token:
        return ""
    if is_known_city(token):
        for city in get_all_cities():
            if normalize_city_name(city) == normalize_city_name(token):
                return city
    return match_city_in_text(token + "市")


def strip_province_prefix(text: str) -> str:
    """去掉「福建省」「内蒙古自治区」等省级前缀，保留城市+地点。"""
    s = (text or "").strip()
    if not s:
        return s
    for direct in ("北京", "上海", "天津", "重庆"):
        if s.startswith(direct):
            return s[len(direct) :].lstrip("市").strip()
    m = re.match(r"^[\u4e00-\u9fff]{2,12}?(?:省|自治区|特别行政区)(.+)$", s)
    if m:
        return m.group(1).strip()
    return s


def extract_city_and_start_from_location(location: str) -> tuple[str, str]:
    """
    从「福建厦门鼓浪屿」「厦门鼓浪屿」「北京中关村」等片段解析城市与起点。
    """
    raw = (location or "").strip()
    if not raw:
        return "", ""
    loc = strip_province_prefix(raw)
    city = match_city_in_text(loc) or match_city_in_text(raw)
    if not city:
        return "", raw
    city_key = normalize_city_name(city)
    remainder = loc
    for marker in (f"{city}市", city, city_key):
        idx = remainder.find(marker)
        if idx >= 0:
            remainder = remainder[idx + len(marker) :].strip()
            break
    start = remainder or city
    if len(start) <= 2 or re.fullmatch(r"[一二三四五六七八九十]?中", start):
        start = loc if loc and loc != city else raw
    if normalize_city_name(start) == city_key and loc:
        start = loc
    return city, start


# 常见口语简称 → 高德可检索的官方主体名（避免「人大」被 geocode 成「北京人大」）
DEFAULT_PLACE_ALIASES: dict[str, str] = {
    "人大": "中国人民大学",
    "人民大学": "中国人民大学",
    "北大": "北京大学",
    "清华": "清华大学",
    "复旦": "复旦大学",
    "交大": "交通大学",
    "上交": "上海交通大学",
    "浙大": "浙江大学",
    "南大": "南京大学",
    "武大": "武汉大学",
    "川大": "四川大学",
    "中大": "中山大学",
    "厦大": "厦门大学",
    "西交": "西安交通大学",
    "重大": "重庆大学",
    "哈工大": "哈尔滨工业大学",
    "北师大": "北京师范大学",
    "北邮": "北京邮电大学",
    "北航": "北京航空航天大学",
    "中传": "中国传媒大学",
    "国贸": "国贸中心",
    "三里屯": "三里屯太古里",
    "外滩": "外滩",
    "夫子庙": "夫子庙",
    "春熙路": "春熙路步行街",
    "解放碑": "解放碑步行街",
    "ruc": "中国人民大学",
    "RUC": "中国人民大学",
}


@lru_cache(maxsize=1)
def get_place_aliases() -> dict[str, str]:
    """内置简称 + 用户自定义简称（backend/data/place_aliases.json）。"""
    merged = dict(DEFAULT_PLACE_ALIASES)
    if CUSTOM_ALIAS_PATH.exists():
        try:
            raw = json.loads(CUSTOM_ALIAS_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    key = str(k).strip()
                    val = str(v).strip()
                    if key and val:
                        merged[key] = val
        except (OSError, json.JSONDecodeError):
            pass
    return merged


# 兼容旧引用（建议逐步替换为 get_place_aliases()）
PLACE_ALIASES = get_place_aliases()


def expand_place_alias(text: str, city: str = "") -> str:
    """将口语简称扩展为更完整的 POI 检索词。city 预留按城扩展，当前以全国通用别名为主。"""
    s = (text or "").strip()
    if not s:
        return s
    aliases = get_place_aliases()
    if s in aliases:
        return aliases[s]
    lowered = s.lower()
    if lowered in aliases:
        return aliases[lowered]
    # 前缀简称：如「北大东门」「交大地铁站」
    for alias, target in aliases.items():
        if not alias or len(alias) < 2:
            continue
        if s.startswith(alias) and len(s) <= len(alias) + 6:
            return s.replace(alias, target, 1)
    return s
