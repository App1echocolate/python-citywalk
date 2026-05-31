# 代码来源：学生 — 详见 课程提交材料/CODE_SOURCES.md
"""CityWalk 路线 POI 筛选：排除公司/租赁/器材等非娱乐场所。"""

from typing import Tuple

# 高德 type 字段中的非休闲大类（分号分隔路径的首段或完整段）
NON_LEISURE_TYPE_SEGMENTS = (
    "公司企业",
    "政府机构及社会团体",
    "交通设施服务",
    "金融保险服务",
    "医疗保健服务",
    "汽车服务",
    "汽车维修",
    "汽车销售",
    "摩托车服务",
    "生活服务;洗衣",
    "生活服务;洗涤",
    "生活服务;家政",
    "生活服务;维修",
    "生活服务;物流",
    "生活服务;丧葬",
    "生活服务;人才市场",
    "生活服务;事务所",
    "购物服务;家居建材",
    "购物服务;家电电子卖场",
    "科教文化服务;学校",
    "科教文化服务;培训机构",
    "商务住宅",
    "工业",
    "农林牧渔",
)

# 名称/地址/类型中出现则直接排除
BLOCKLIST_HINTS = (
    "有限公司",
    "有限责任公司",
    "股份有限公司",
    "科技公司",
    "科技有限公司",
    "科技有限",
    "实业有限",
    "贸易有限",
    "商贸",
    "租赁",
    "器材",
    "设备公司",
    "影视器材",
    "摄影器材",
    "灯光器材",
    "音响器材",
    "舞台设备",
    "制造",
    "工厂",
    "产业园",
    "工业园",
    "写字楼",
    "办公区",
    "物流",
    "仓储",
    "汽修",
    "4S店",
    "银行",
    "保险",
    "证券",
    "医院",
    "诊所",
    "卫生服务",
    "派出所",
    "政府",
    "委员会",
    "培训中心",
    "教育咨询",
    "房产中介",
    "物业",
    "汽车服务",
    "机动车检测",
)

# 允许的休闲 type 路径前缀（满足其一且未命中黑名单即可）
LEISURE_TYPE_PREFIXES = (
    "风景名胜",
    "风景名胜相关",
    "公园广场",
    "购物服务;商场",
    "购物服务;特色商业街",
    "购物服务;商业步行街",
    "购物服务;服装鞋帽皮具店",
    "购物服务;专卖店",
    "体育休闲服务;休闲场所",
    "体育休闲服务;运动场馆",
    "体育休闲服务;影剧院",
    "体育休闲服务;娱乐场所",
    "科教文化服务;博物馆",
    "科教文化服务;美术馆",
    "科教文化服务;图书馆",
    "科教文化服务;文化宫",
    "科教文化服务;展览馆",
    "科教文化服务;科技馆",
    "科教文化服务;文艺团体",
    "科教文化服务;新闻出版",
    "餐饮服务;咖啡厅",
    "餐饮服务;茶艺馆",
    "餐饮服务;冷饮店",
    "生活服务;洗浴推拿场所",
    "生活服务;温泉",
)

# 名称关键词可兜底识别为休闲（类型字段缺失或不准时）
LEISURE_NAME_HINTS = (
    "公园",
    "广场",
    "景区",
    "景点",
    "风景",
    "博物",
    "纪念馆",
    "古迹",
    "寺",
    "庙",
    "教堂",
    "步行街",
    "商场",
    "购物",
    "咖啡",
    "书店",
    "文创",
    "艺术",
    "画廊",
    "剧场",
    "剧院",
    "乐园",
    "游乐",
    "温泉",
    "洗浴",
    "湿地",
    "湖",
    "山",
    "塔",
    "桥",
    "胡同",
    "老街",
    "古城",
    "夜市",
)


def _normalize_text(*parts: str) -> str:
    return " ".join(p.strip() for p in parts if p).lower()


def _hits_blocklist(text: str) -> bool:
    lower = text.lower()
    return any(h.lower() in lower for h in BLOCKLIST_HINTS)


def _hits_non_leisure_type(type_str: str) -> bool:
    if not type_str:
        return False
    for seg in NON_LEISURE_TYPE_SEGMENTS:
        if seg in type_str:
            return True
    return False


def _matches_leisure_type(type_str: str) -> bool:
    if not type_str:
        return False
    return any(type_str.startswith(prefix) or f";{prefix}" in type_str for prefix in LEISURE_TYPE_PREFIXES)


def _matches_leisure_name(name: str) -> bool:
    return any(h in name for h in LEISURE_NAME_HINTS)


def is_valid_citywalk_poi(type_str: str, name_str: str, address_str: str = "") -> Tuple[bool, str]:
    """
    判断 POI 是否适合 CityWalk 路线。
    返回 (是否保留, 排除原因)。
    """
    name = (name_str or "").strip()
    typ = (type_str or "").strip()
    addr = (address_str or "").strip()
    combined = _normalize_text(name, typ, addr)

    if not name:
        return False, "无名称"

    if _hits_blocklist(combined):
        return False, "非娱乐场所(公司/租赁/器材等)"

    if _hits_non_leisure_type(typ):
        return False, "非休闲 POI 类型"

    if _matches_leisure_type(typ):
        return True, ""

    if _matches_leisure_name(name):
        return True, ""

    # 类型为空或过泛时，名称也不像景点/休闲，则排除
    if "其他" in typ or not typ or typ == "未知类型":
        return False, "无法识别为休闲场所"

    return False, "不在 CityWalk 休闲白名单"
