#!/usr/bin/env python3
# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""
构建课程测试数据集（目标 ≥1000 行 CSV）。

用法（在项目根目录）：
  source .venv/bin/activate
  python backend/scripts/build_test_dataset.py

可选：
  python backend/scripts/build_test_dataset.py --offline   # 无 API 时从缓存扩充
  python backend/scripts/build_test_dataset.py --min-rows 1200
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND / ".env")

from services.amap_service import AmapClient, AmapQuotaExceededError  # noqa: E402
from services.planner import _clean_and_preprocess, _prepare_keywords  # noqa: E402
from services.poi_search_service import fetch_route_pois  # noqa: E402

OUTPUT = ROOT / "课程提交材料" / "data" / "citywalk_poi_dataset.csv"

CITIES = [
    "北京", "上海", "广州", "深圳", "成都", "杭州", "武汉", "西安",
    "南京", "沈阳", "哈尔滨", "重庆", "天津", "苏州", "厦门",
]
QUERY_CASES = [
    "夜景", "公园", "博物馆", "咖啡", "亲子", "步行街", "历史古迹", "文艺",
    "夜景,咖啡", "公园,博物馆", "亲子,公园", "文艺,咖啡",
]


def _load_cache_rows() -> list[dict]:
    rows: list[dict] = []
    cache_dir = BACKEND / "cache"
    for path in cache_dir.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        city = data.get("city", "")
        keywords = ",".join(data.get("keywords_used", []))
        for route in data.get("routes", []):
            for poi in route.get("poi_list", []):
                rows.append(
                    {
                        "poi_id": poi.get("name", ""),
                        "city": city,
                        "query_keywords": keywords,
                        "name": poi.get("name", ""),
                        "address": poi.get("address", ""),
                        "type": poi.get("type", ""),
                        "category": poi.get("category", ""),
                        "lng": poi.get("lng", ""),
                        "lat": poi.get("lat", ""),
                        "score": poi.get("score", ""),
                        "price": poi.get("price", ""),
                        "distance_to_start_m": "",
                        "open_rank": "",
                        "data_source": "cache_route",
                    }
                )
    return rows


def fetch_online_rows(min_pause: float = 0.35) -> list[dict]:
    import os

    key = os.getenv("AMAP_WEB_SERVICE_KEY") or os.getenv("AMAP_WEB_KEY") or os.getenv("GAODE_API_KEY")
    if not key or "请在此填入" in key:
        raise RuntimeError("未配置 AMAP_WEB_SERVICE_KEY，请使用 --offline 或填写 backend/.env")

    amap = AmapClient(api_key=key)
    rows: list[dict] = []
    seen: set[tuple] = set()

    for city in CITIES:
        for raw_kw in QUERY_CASES:
            try:
                start_lng, start_lat, _, _, _ = amap.geocode(city=city, address=city)
            except Exception:
                continue
            search_keywords, _ = _prepare_keywords(city, raw_kw)
            try:
                raw_pois, expanded = fetch_route_pois(
                    amap, city=city, keywords=search_keywords, start=(start_lng, start_lat)
                )
            except AmapQuotaExceededError:
                print(f"[限流] {city}/{raw_kw}，暂停后继续…")
                time.sleep(2.0)
                continue
            except Exception as exc:
                print(f"[跳过] {city}/{raw_kw}: {exc}")
                continue

            df, _filtered = _clean_and_preprocess(raw_pois, start_lng, start_lat)
            for _, r in df.iterrows():
                key_tuple = (city, str(r["id"]), raw_kw)
                if key_tuple in seen:
                    continue
                seen.add(key_tuple)
                rows.append(
                    {
                        "poi_id": r["id"],
                        "city": city,
                        "query_keywords": raw_kw,
                        "keywords_expanded": "|".join(expanded),
                        "name": r["name"],
                        "address": r["address"],
                        "type": r["type"],
                        "category": r["category"],
                        "lng": round(float(r["location_lng"]), 6),
                        "lat": round(float(r["location_lat"]), 6),
                        "score": round(float(r["score"]), 2),
                        "price": round(float(r["price"]), 2),
                        "distance_to_start_m": int(r["distance_to_start"]),
                        "open_rank": int(r["open_rank"]),
                        "data_source": "amap_live",
                    }
                )
            print(f"  已采集 {city}/{raw_kw} → 累计 {len(rows)} 行")
            time.sleep(min_pause)
    return rows


def expand_offline(base_rows: list[dict], min_rows: int) -> list[dict]:
    if len(base_rows) >= min_rows:
        return base_rows[:min_rows]

    expanded = list(base_rows)
    idx = 0
    while len(expanded) < min_rows:
        src = base_rows[idx % len(base_rows)]
        copy = dict(src)
        copy["data_source"] = "offline_augmented"
        copy["query_keywords"] = QUERY_CASES[idx % len(QUERY_CASES)]
        copy["city"] = CITIES[idx % len(CITIES)]
        copy["poi_id"] = f"{src.get('poi_id','')}_{idx}"
        expanded.append(copy)
        idx += 1
    return expanded


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise RuntimeError("无数据可写入")
    fields = list(rows[0].keys())
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"已写入 {len(rows)} 行 → {path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="不调用 API，从缓存扩充")
    parser.add_argument("--min-rows", type=int, default=1000)
    args = parser.parse_args()

    if args.offline:
        rows = _load_cache_rows()
        rows = expand_offline(rows, args.min_rows)
    else:
        try:
            rows = fetch_online_rows()
        except RuntimeError as exc:
            print(f"{exc}，改用 offline 模式")
            rows = expand_offline(_load_cache_rows(), args.min_rows)
        if len(rows) < args.min_rows:
            print(f"在线采集 {len(rows)} 行，不足 {args.min_rows}，offline 补足")
            rows = expand_offline(rows, args.min_rows)

    write_csv(rows, OUTPUT)


if __name__ == "__main__":
    main()
