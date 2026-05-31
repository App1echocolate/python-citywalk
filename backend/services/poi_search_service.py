from typing import Any, Dict, List, Set, Tuple

from services.amap_service import AmapClient, AmapDailyQuotaExceededError, AmapQuotaExceededError

# 用户输入词 → 扩展检索词（提高召回；扩展在本地完成，不额外调用 API）
KEYWORD_EXPANSION: Dict[str, List[str]] = {
    "夜景": ["夜景", "灯光", "步行街", "广场", "公园", "观景台", "滨河", "风景名胜"],
    "景点": ["景点", "风景名胜", "公园", "博物馆", "古迹", "广场", "旅游"],
    "历史": ["历史古迹", "博物馆", "文物", "纪念馆", "古城", "文化"],
    "历史古迹": ["历史古迹", "博物馆", "文物", "古迹", "遗址", "文化"],
    "文艺": ["文艺", "咖啡", "书店", "文创", "艺术", "画廊", "文化"],
    "咖啡": ["咖啡", "咖啡馆", "书店", "文创", "休闲"],
    "购物": ["购物", "商场", "步行街", "商业街", "市集", "广场"],
    "商场": ["商场", "购物", "步行街", "商业", "广场"],
    "亲子": ["亲子", "儿童", "游乐", "公园", "动物园", "广场"],
    "公园": ["公园", "广场", "湿地", "绿道", "风景", "风景名胜", "旅游景点", "城市公园", "滨水"],
    "广场": ["广场", "公园", "步行街", "风景名胜", "城市广场", "休闲"],
    "自然": ["公园", "湿地", "山", "风景", "绿道", "风景名胜", "生态"],
    "小吃": ["小吃", "特色街", "步行街", "老字号", "美食街"],
    "美食": ["特色小吃", "步行街", "老字号", "美食街"],
    "温泉": ["温泉", "度假", "风景", "休闲"],
    "洗浴": ["洗浴", "休闲", "温泉"],
    "烧烤": ["烧烤", "特色餐饮", "步行街", "美食街"],
    "博物馆": ["博物馆", "纪念馆", "文化", "历史古迹", "展览"],
    "文创": ["文创", "书店", "艺术", "文化", "创意"],
    "步行街": ["步行街", "商业街", "广场", "购物", "老字号"],
}

GENERIC_FILLERS = ["风景名胜", "旅游景点", "公园", "步行街", "博物馆", "文化创意", "休闲娱乐"]

BROAD_SUPPLEMENT_KEYWORDS = [
    "风景名胜",
    "旅游景点",
    "公园",
    "广场",
    "步行街",
    "博物馆",
    "休闲娱乐",
]

MIN_EXPANDED_KEYWORDS = 10
MAX_EXPANDED_KEYWORDS = 12
MIN_MERGED_POIS_BEFORE_SUPPLEMENT = 30

# 常规：3 次周边 + 5 次文本 ≈ 8 次 API
MAX_TEXT_KEYWORDS_NORMAL = 5
MAX_AROUND_THEMES_NORMAL = 3

# 窄关键词：4 次周边 + 7 次文本 ≈ 11 次 API；补充最多 +3 次文本
MAX_TEXT_KEYWORDS_NARROW = 7
MAX_AROUND_THEMES_NARROW = 4
MAX_SUPPLEMENT_TEXT = 3

AROUND_SEARCH_THEMES = [
    ("风景名胜", 4000),
    ("公园", 3500),
    ("步行街", 3000),
    ("旅游景点", 4500),
]


def is_narrow_keyword_query(keywords: List[str]) -> bool:
    """用户只给了 1～2 个主题词时，自动加大检索范围。"""
    clean = [k.strip() for k in keywords if (k or "").strip()]
    return len(clean) <= 2


def expand_search_keywords(keywords: List[str]) -> List[str]:
    expanded: List[str] = []
    seen: Set[str] = set()

    def add(term: str) -> None:
        t = (term or "").strip()
        if t and t not in seen:
            seen.add(t)
            expanded.append(t)

    for kw in keywords:
        for term in KEYWORD_EXPANSION.get(kw, [kw]):
            add(term)

    for filler in GENERIC_FILLERS + BROAD_SUPPLEMENT_KEYWORDS:
        add(filler)
        if len(expanded) >= MAX_EXPANDED_KEYWORDS:
            break

    while len(expanded) < MIN_EXPANDED_KEYWORDS:
        for filler in BROAD_SUPPLEMENT_KEYWORDS:
            add(filler)
            if len(expanded) >= MIN_EXPANDED_KEYWORDS:
                break
        break

    return expanded[:MAX_EXPANDED_KEYWORDS]


def estimate_fetch_api_calls(keywords: List[str]) -> int:
    """估算一次 fetch_route_pois 的高德 API 调用次数（用于调试/限流控制）。"""
    narrow = is_narrow_keyword_query(keywords)
    around = MAX_AROUND_THEMES_NARROW if narrow else MAX_AROUND_THEMES_NORMAL
    text = MAX_TEXT_KEYWORDS_NARROW if narrow else MAX_TEXT_KEYWORDS_NORMAL
    total = around + text
    if narrow:
        total += MAX_SUPPLEMENT_TEXT
    return total


def _merge_pois(*poi_lists: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: List[Dict[str, Any]] = []
    seen_ids: Set[str] = set()
    for pois in poi_lists:
        for poi in pois:
            pid = poi.get("id")
            if not pid or pid in seen_ids:
                continue
            seen_ids.add(pid)
            merged.append(poi)
    return merged


def _search_around_themes(
    amap: AmapClient,
    city: str,
    start: Tuple[float, float],
    themes: List[Tuple[str, int]],
) -> List[Dict[str, Any]]:
    around_pois: List[Dict[str, Any]] = []
    start_lng, start_lat = start
    for theme, radius in themes:
        batch = amap.search_around(
            city=city,
            location=(start_lng, start_lat),
            keyword=theme,
            radius=radius,
            page_size=20,
        )
        around_pois.extend(batch)
    return around_pois


def fetch_route_pois(
    amap: AmapClient,
    city: str,
    keywords: List[str],
    start: Tuple[float, float],
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    分层检索，控制 API 次数：
    1. 周边分类检索（结果贴近起点，优先）
    2. 扩展关键词文本检索（单页）
    3. 仅当合并结果仍不足时，补搜少量未用过的 broad 词
    """
    expanded = expand_search_keywords(keywords)
    narrow = is_narrow_keyword_query(keywords)

    max_around = MAX_AROUND_THEMES_NARROW if narrow else MAX_AROUND_THEMES_NORMAL
    max_text = MAX_TEXT_KEYWORDS_NARROW if narrow else MAX_TEXT_KEYWORDS_NORMAL

    # 先做 1 次周边检索：额度/限流错误立即抛出，避免后续批量空跑
    probe_theme, probe_radius = AROUND_SEARCH_THEMES[0]
    probe_pois = amap.search_around(
        city=city,
        location=start,
        keyword=probe_theme,
        radius=probe_radius,
        page_size=20,
    )
    other_themes = AROUND_SEARCH_THEMES[1:max_around]
    if narrow:
        other_themes = other_themes + NARROW_AROUND_SEARCH_THEMES[:1]
    around_pois = _merge_pois(probe_pois, _search_around_themes(amap, city, start, other_themes))
    text_keywords = expanded[:max_text]
    text_pois = amap.search_pois_parallel(
        city=city,
        keywords=text_keywords,
        page_size=25,
        pages=1,
        max_workers=min(4, max(1, len(text_keywords))),
    )

    merged = _merge_pois(around_pois, text_pois)

    if len(merged) < MIN_MERGED_POIS_BEFORE_SUPPLEMENT:
        searched = set(text_keywords)
        supplement_keywords = [
            k for k in expanded[max_text:] + BROAD_SUPPLEMENT_KEYWORDS if k not in searched
        ][:MAX_SUPPLEMENT_TEXT]
        if supplement_keywords:
            supplement_pois = amap.search_pois_parallel(
                city=city,
                keywords=supplement_keywords,
                page_size=25,
                pages=1,
                max_workers=min(3, len(supplement_keywords)),
            )
            merged = _merge_pois(merged, supplement_pois)

    return merged, expanded
