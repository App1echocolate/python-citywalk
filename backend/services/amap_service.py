import math
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple

import requests


AMAP_BASE_URL = "https://restapi.amap.com/v3"
# 绕过 macOS/IDE 注入的系统代理，直连高德 Web 服务
AMAP_NO_PROXY = {"http": None, "https": None}
_AMAP_HTTP = requests.Session()
_AMAP_HTTP.trust_env = False


def amap_http_get(url: str, **kwargs: Any) -> requests.Response:
    kwargs.setdefault("proxies", AMAP_NO_PROXY)
    return _AMAP_HTTP.get(url, **kwargs)


class AmapApiError(Exception):
    pass


class AmapQuotaExceededError(AmapApiError):
    pass


class AmapDailyQuotaExceededError(AmapApiError):
    pass


@dataclass
class AmapClient:
    api_key: str
    timeout: int = 8
    retry_times: int = 0
    _cache: Dict[str, Any] = field(default_factory=dict, repr=False)

    def _cache_get(self, key: str) -> Any:
        item = self._cache.get(key)
        if not item:
            return None
        value, expire_at = item
        if time.time() > expire_at:
            self._cache.pop(key, None)
            return None
        return value

    def _cache_set(self, key: str, value: Any, ttl_seconds: int = 600) -> None:
        self._cache[key] = (value, time.time() + ttl_seconds)

    def _request(self, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        cache_key = f"{path}:{tuple(sorted(params.items()))}"
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        query = {"key": self.api_key, **params}
        last_error: Exception | None = None
        for i in range(self.retry_times + 1):
            try:
                resp = amap_http_get(f"{AMAP_BASE_URL}/{path}", params=query, timeout=self.timeout)
                resp.raise_for_status()
                data = resp.json()
                if data.get("status") != "1":
                    info = str(data.get("info", "高德接口调用失败"))
                    info_code = str(data.get("infocode", ""))
                    if "USER_DAILY_QUERY_OVER_LIMIT" in info or info_code == "10044":
                        raise AmapDailyQuotaExceededError(
                            "高德 Web 服务 Key 今日调用次数已达上限（USER_DAILY_QUERY_OVER_LIMIT）"
                        )
                    if "CUQPS_HAS_EXCEEDED_THE_LIMIT" in info or info_code == "10021":
                        raise AmapQuotaExceededError("高德接口限流：CUQPS_HAS_EXCEEDED_THE_LIMIT")
                    raise AmapApiError(info)
                self._cache_set(cache_key, data)
                return data
            except requests.RequestException as exc:
                last_error = AmapApiError(f"网络请求失败：{exc}")
            except AmapQuotaExceededError as exc:
                last_error = exc
            except AmapApiError as exc:
                last_error = exc

            if i < self.retry_times:
                time.sleep(0.6 * (i + 1))
        raise last_error or AmapApiError("高德接口调用失败")

    def geocode_multi(self, address: str, city: str = "") -> List[Dict[str, Any]]:
        """地理编码，返回全部候选（用于推断城市 / 歧义检测）。"""
        address = (address or "").strip()
        if not address:
            return []
        params: Dict[str, Any] = {"address": address}
        city = (city or "").strip()
        if city:
            params["city"] = city
        try:
            data = self._request("geocode/geo", params)
        except AmapApiError:
            return []
        return data.get("geocodes", []) or []

    def geocode(self, city: str, address: str) -> Tuple[float, float, str, str, str]:
        city = (city or "").strip()
        address = (address or "").strip()
        if not address or address == city:
            keyword = city
        else:
            keyword = address
        data = self._request("geocode/geo", {"address": keyword, "city": city})
        geocodes = data.get("geocodes", [])
        if not geocodes:
            raise ValueError("未找到起点，请填写更具体的地点（如：地标、商圈、街道名）")

        city_key = city.replace("市", "").replace("省", "").strip()
        best = geocodes[0]
        best_score = -1
        for item in geocodes:
            score = 0
            cityname = str(item.get("cityname", ""))
            formatted = str(item.get("formatted_address", ""))
            level = str(item.get("level", ""))
            if city_key and city_key in cityname:
                score += 12
            if address and address in formatted:
                score += 8
            if address and level in ("兴趣点", "门牌号", "道路", "道路交叉路口", "公交地铁站点", "地铁站"):
                score += 10
            if not address or address == city:
                if level in ("市", "区县", "城市"):
                    score += 6
            if score > best_score:
                best_score = score
                best = item

        lng, lat = map(float, best["location"].split(","))
        formatted = best.get("formatted_address", keyword)
        adname = best.get("district") or best.get("adname") or ""
        cityname = str(best.get("cityname", "") or "")
        return lng, lat, formatted, adname, cityname

    def _score_poi_match(self, poi: Dict[str, Any], query: str, city: str) -> float:
        name = str(poi.get("name") or "").strip()
        if not name:
            return -999.0
        city_key = (city or "").replace("市", "").strip()
        poi_city = str(poi.get("cityname") or "")
        score = 0.0
        if city_key and city_key in poi_city:
            score += 12.0
        if query and query in name:
            score += 18.0
        if name in query:
            score += 10.0
        overlap = sum(1 for ch in query if ch in name)
        score += overlap * 1.5
        typecode = str(poi.get("typecode") or "")
        if typecode.startswith("190") or "风景名胜" in str(poi.get("type") or ""):
            score += 2.0
        # 过滤明显不相关的政府/立法机构误匹配
        noise_words = ("人大常委会", "政协", "政府", "委员会", "干部培训")
        if any(w in name for w in noise_words) and not any(w in query for w in noise_words):
            score -= 25.0
        for token in ("大学", "学院", "公园", "广场", "博物馆", "商场", "地铁", "站"):
            if token in query and token not in name:
                score -= 8.0
        if "校区" in query and "校区" not in name:
            if any(t in name for t in ("研究院", "研究生院", "研究所", "科研", "院区")):
                score += 6.0
            elif "校区" not in query:
                pass
            else:
                score -= 4.0
        return score

    def resolve_place_in_city(self, city: str, query: str) -> Dict[str, Any] | None:
        """
        在指定城市内解析地点：依次尝试地理编码与 POI 检索，返回最佳匹配。
        适用于全国任意城市/地点，无需手工维护地标表。
        """
        from services.city_data import expand_place_alias, get_place_aliases, normalize_city_name

        city = (city or "").strip()
        raw_query = (query or "").strip()
        query = expand_place_alias(raw_query, city)
        if not city or not query:
            return None

        city_key = normalize_city_name(city)
        variants: List[str] = []
        seen: set[str] = set()

        def add(value: str) -> None:
            value = (value or "").strip()
            if not value or value in seen:
                return
            seen.add(value)
            variants.append(value)

        add(query)
        for brief in self._expand_short_place_query(query):
            add(brief)
        for suffix in ("附近", "周边", "这一带", "这边", "一带"):
            if query.endswith(suffix):
                add(query[: -len(suffix)].strip())
        if query.endswith("校区") and any(t in query for t in ("大学", "学院", "学校")):
            add(query[: -2].strip())
        elif any(token in query for token in ("大学", "学院", "学校")):
            if city_key and city_key not in query:
                add(f"{city}{query}")
                add(f"{city_key}{query}")
        add(f"{city_key}{query}")
        add(f"{city}{query}")

        institution_query = any(t in query for t in ("大学", "学院", "学校", "研究院", "校区"))
        place_aliases = get_place_aliases()
        short_or_alias = len(raw_query) <= 4 or query != raw_query or raw_query in place_aliases

        def resolve_via_poi() -> Dict[str, Any] | None:
            best_poi: Dict[str, Any] | None = None
            best_score = -999.0
            for keyword in variants[:8]:
                try:
                    pois = self.search_pois(city=city, keyword=keyword, page_size=10, city_limit=True)
                except Exception:
                    pois = []
                for poi in pois:
                    score = self._score_poi_match(poi, query=query, city=city)
                    if score > best_score:
                        best_score = score
                        best_poi = poi
            # 小城市/简称可能在 citylimit=true 时查不到，补一次放宽检索范围
            if best_score < 6.0:
                for keyword in variants[:5]:
                    broad_kw = keyword if city in keyword else f"{city}{keyword}"
                    try:
                        pois = self.search_pois(city=city, keyword=broad_kw, page_size=10, city_limit=False)
                    except Exception:
                        pois = []
                    for poi in pois:
                        score = self._score_poi_match(poi, query=query, city=city)
                        if score > best_score:
                            best_score = score
                            best_poi = poi
            if best_poi and best_score >= 6.0:
                name = str(best_poi.get("name") or query).strip()
                try:
                    lng, lat, formatted, adname, cityname = self.geocode(city=city, address=name)
                    return {
                        "name": name,
                        "formatted_address": formatted,
                        "lng": lng,
                        "lat": lat,
                        "adname": adname,
                        "cityname": cityname,
                        "source": "poi",
                    }
                except Exception:
                    location = str(best_poi.get("location") or "")
                    lng, lat = 0.0, 0.0
                    if "," in location:
                        lng, lat = map(float, location.split(",", 1))
                    return {
                        "name": name,
                        "formatted_address": str(best_poi.get("address") or name),
                        "lng": lng,
                        "lat": lat,
                        "adname": str(best_poi.get("adname") or ""),
                        "cityname": str(best_poi.get("cityname") or city),
                        "source": "poi",
                    }
            return None

        if institution_query or short_or_alias:
            poi_hit = resolve_via_poi()
            if poi_hit:
                return poi_hit

        for address in variants:
            try:
                lng, lat, formatted, adname, cityname = self.geocode(city=city, address=address)
                if self._geocode_is_too_coarse(formatted, address, query, city, city_key):
                    continue
                return {
                    "name": address,
                    "formatted_address": formatted,
                    "lng": lng,
                    "lat": lat,
                    "adname": adname,
                    "cityname": cityname,
                    "source": "geocode",
                }
            except Exception:
                continue

        return resolve_via_poi()

    def _expand_short_place_query(self, query: str) -> List[str]:
        """对口语化短地名补全检索词，提高小城市/简称命中率。"""
        s = (query or "").strip()
        if not s:
            return []
        variants: List[str] = []
        seen: set[str] = set()

        def add(v: str) -> None:
            v = (v or "").strip()
            if v and v not in seen and v != s:
                seen.add(v)
                variants.append(v)

        # 例如「一中」「二中」->「第一中学」
        m = re.fullmatch(r"([一二三四五六七八九十])中", s)
        if m:
            n = m.group(1)
            add(f"第{n}中学")
            add(f"{n}中学")
            add(f"{n}中")

        # 例如「万达」「银泰」「老城」等常见简称
        if len(s) <= 3 and not any(
            s.endswith(x) for x in ("大学", "学院", "中学", "医院", "公园", "广场", "商场", "地铁站", "步行街")
        ):
            add(f"{s}广场")
            add(f"{s}公园")
            add(f"{s}商圈")
            add(f"{s}中心")

        if s.endswith("站") and len(s) <= 4:
            add(f"{s}地铁站")
            add(f"{s}公交站")

        return variants

    def _geocode_is_too_coarse(
        self,
        formatted: str,
        address: str,
        query: str,
        city: str,
        city_key: str,
    ) -> bool:
        """拒绝把简称/口语词 geocode 成整座城市中心（如「人大」→「北京人大」/「北京市」）。"""
        formatted = (formatted or "").strip()
        coarse_names = {city, city_key, f"{city}市", f"{city_key}市"}
        if formatted in coarse_names and len(query) <= 8:
            return True
        if address in (f"{city_key}{query}", f"{city}{query}") and formatted in coarse_names:
            return True
        return False

    def search_pois(
        self,
        city: str,
        keyword: str,
        page_size: int = 20,
        pages: int = 1,
        city_limit: bool = True,
    ) -> List[Dict[str, Any]]:
        records: List[Dict[str, Any]] = []
        for page in range(1, pages + 1):
            try:
                data = self._request(
                    "place/text",
                    {
                        "keywords": keyword,
                        "city": city,
                        "citylimit": "true" if city_limit else "false",
                        "offset": page_size,
                        "page": page,
                        "extensions": "all",
                    },
                )
            except (AmapQuotaExceededError, AmapDailyQuotaExceededError):
                raise
            except AmapApiError:
                break
            pois = data.get("pois", [])
            if not pois:
                break
            records.extend(pois)
        return records

    def search_around(
        self,
        city: str,
        location: Tuple[float, float],
        keyword: str,
        radius: int = 2000,
        page_size: int = 15,
    ) -> List[Dict[str, Any]]:
        lng, lat = location
        try:
            data = self._request(
                "place/around",
                {
                    "keywords": keyword,
                    "location": f"{lng},{lat}",
                    "radius": radius,
                    "city": city,
                    "offset": page_size,
                    "page": 1,
                    "extensions": "all",
                },
            )
        except (AmapQuotaExceededError, AmapDailyQuotaExceededError):
            raise
        except AmapApiError:
            return []
        return data.get("pois", [])

    def search_pois_parallel(
        self,
        city: str,
        keywords: List[str],
        page_size: int = 20,
        pages: int = 1,
        max_workers: int = 4,
    ) -> List[Dict[str, Any]]:
        if not keywords:
            return []
        if len(keywords) == 1:
            return self.search_pois(city=city, keyword=keywords[0], page_size=page_size, pages=pages)

        merged: List[Dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=min(max_workers, len(keywords))) as pool:
            futures = {
                pool.submit(self.search_pois, city, kw, page_size, pages): kw
                for kw in keywords
            }
            for future in as_completed(futures):
                try:
                    merged.extend(future.result())
                except (AmapQuotaExceededError, AmapDailyQuotaExceededError):
                    raise
                except (AmapApiError, AmapQuotaExceededError):
                    continue
        return merged

    def walking_route(self, origin: Tuple[float, float], destination: Tuple[float, float]) -> Dict[str, Any]:
        try:
            data = self._request(
                "direction/walking",
                {
                    "origin": f"{origin[0]},{origin[1]}",
                    "destination": f"{destination[0]},{destination[1]}",
                },
            )
        except AmapQuotaExceededError:
            return {"distance": 0, "duration": 0, "polyline": []}
        paths = data.get("route", {}).get("paths", [])
        if not paths:
            return {"distance": 0, "duration": 0, "polyline": []}
        path = paths[0]
        steps = path.get("steps", [])
        polyline: List[List[float]] = []
        for step in steps:
            pts = step.get("polyline", "").split(";")
            for point in pts:
                if not point:
                    continue
                lng_str, lat_str = point.split(",")
                polyline.append([float(lat_str), float(lng_str)])
        return {
            "distance": int(path.get("distance", 0)),
            "duration": int(path.get("duration", 0)),
            "polyline": polyline,
        }

    def transit_route(
        self,
        origin: Tuple[float, float],
        destination: Tuple[float, float],
        city: str,
    ) -> Dict[str, Any]:
        try:
            data = self._request(
                "direction/transit/integrated",
                {
                    "origin": f"{origin[0]},{origin[1]}",
                    "destination": f"{destination[0]},{destination[1]}",
                    "city": city,
                    "cityd": city,
                    "strategy": "0",
                },
            )
        except AmapQuotaExceededError:
            return {"distance": 0, "duration": 0, "mode": "transit"}
        transits = data.get("route", {}).get("transits", [])
        if not transits:
            return {"distance": 0, "duration": 0, "mode": "transit"}
        best = transits[0]
        try:
            duration = int(best.get("duration", 0))
        except (TypeError, ValueError):
            duration = 0
        walking_distance = 0
        for segment in best.get("segments", []):
            if segment.get("walking"):
                try:
                    walking_distance += int(segment["walking"].get("distance", 0))
                except (TypeError, ValueError):
                    pass
        return {
            "distance": walking_distance or int(haversine_meters(origin, destination) * 1.35),
            "duration": duration,
            "mode": "transit",
        }

    def commute_route(
        self,
        origin: Tuple[float, float],
        destination: Tuple[float, float],
        city: str,
    ) -> Dict[str, Any]:
        """短距步行路径，长距优先公交/地铁路径规划，失败则降级估算。"""
        straight_m = haversine_meters(origin, destination)
        if straight_m <= 800:
            result = self.walking_route(origin, destination)
            result["mode"] = "walking"
            if result["duration"] > 0:
                return result

        walk = self.walking_route(origin, destination)
        transit = self.transit_route(origin, destination, city=city)

        candidates = []
        if walk.get("duration", 0) > 0:
            candidates.append(walk)
        if transit.get("duration", 0) > 0:
            candidates.append(transit)

        if candidates:
            best = min(candidates, key=lambda x: int(x.get("duration", 0)))
            best["mode"] = best.get("mode", "walking")
            return best

        fallback_dist = int(straight_m * 1.35)
        return {
            "distance": fallback_dist,
            "duration": estimate_commute_duration_seconds(fallback_dist),
            "mode": "estimate",
        }


def haversine_meters(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    lng1, lat1 = a
    lng2, lat2 = b
    radius = 6371000
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    m = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.atan2(math.sqrt(m), math.sqrt(1 - m))


def estimate_walk_duration_seconds(distance_meters: float) -> int:
    walking_speed = 1.25
    return int(distance_meters / walking_speed)


def estimate_commute_duration_seconds(distance_meters: float) -> int:
    """混合通勤：短距步行，远距按地铁/公交估算（比纯步行更贴近实际 CityWalk）。"""
    d = max(0.0, float(distance_meters))
    if d <= 600:
        return estimate_walk_duration_seconds(d)
    walk = estimate_walk_duration_seconds(d)
    if d <= 1500:
        transit = 420 + int(d / 9.0)
        return min(walk, transit)
    overhead = 600
    ride = int(d / (32000 / 3600))
    return overhead + ride
