# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
import os
import json
import time
from pathlib import Path
from typing import Any, Dict

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory

from services.amap_service import AmapClient
from services.adjust_service import build_tuned_route
from services.food_service import fetch_nearby_food
from services.permission_service import run_permission_check
from services.input_service import (
    build_location_clarification_warning,
    check_city_start_match,
    parse_natural_language,
    resolve_location_for_input,
    _friendly_location_error,
)
from services.planner import build_citywalk_plan
from services.route_path_service import build_walking_path
from services.qa_service import QwenClient
from services.translation_service import translate_texts
from trip_blueprint import trip_bp


load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
CACHE_DIR = ROOT_DIR / "backend" / "cache"

_PLACEHOLDER_HINTS = ("请在此填入", "your_", "replace_me", "changeme", "填入你的")


def _is_real_secret(value: str) -> bool:
    """占位符或未填写的值视为未配置，避免误把模板字符串当 Key 使用。"""
    v = (value or "").strip()
    if not v:
        return False
    lower = v.lower()
    return not any(hint in v or hint in lower for hint in _PLACEHOLDER_HINTS)


def _read_secret(*names: str) -> str:
    for name in names:
        raw = os.getenv(name, "")
        if _is_real_secret(raw):
            return raw.strip()
    return ""


# 高德 Key 说明：一个 Key 只能绑定一种平台，创建后不可修改，通常需要两个 Key。
AMAP_WEB_SERVICE_KEY = _read_secret("AMAP_WEB_SERVICE_KEY", "AMAP_WEB_KEY", "GAODE_API_KEY")
AMAP_JS_KEY = _read_secret("AMAP_JS_KEY", "AMAP_WEB_JS_KEY")
AMAP_MAP_KEY = AMAP_JS_KEY or AMAP_WEB_SERVICE_KEY
AMAP_SECURITY_JS_CODE = _read_secret("AMAP_SECURITY_JS_CODE", "AMAP_JS_CODE")
QWEN_API_KEY = _read_secret("QWEN_API_KEY", "DASHSCOPE_API_KEY")
QWEN_BASE_URL = os.getenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
QWEN_MODEL = os.getenv("QWEN_MODEL", "qwen-plus")

amap_client = AmapClient(api_key=AMAP_WEB_SERVICE_KEY) if AMAP_WEB_SERVICE_KEY else None
qwen_client = QwenClient(api_key=QWEN_API_KEY, base_url=QWEN_BASE_URL, model=QWEN_MODEL)

app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")
app.register_blueprint(trip_bp)

LATEST_PLAN: Dict[str, Any] = {}


def _friendly_error(exc: Exception) -> str:
    msg = str(exc)
    if "USER_DAILY_QUERY_OVER_LIMIT" in msg or "今日调用次数已达上限" in msg:
        return (
            "高德 Web 服务 Key 今日调用额度已用完，POI 检索暂时不可用。"
            "请明天再试，或在 backend/.env 更换新的 Web 服务 Key 后重启服务。"
        )
    if "CUQPS_HAS_EXCEEDED_THE_LIMIT" in msg:
        return "高德接口当前触发限流，请稍后重试（建议间隔30-60秒）。"
    if (
        "ProxyError" in msg
        or ("HTTPSConnectionPool" in msg and "restapi.amap.com" in msg)
        or "Tunnel connection failed" in msg
    ):
        return (
            "连接高德接口失败（网络/代理受限）。"
            "请关闭系统代理或在代理白名单放行 restapi.amap.com:443 后重试。"
        )
    if "ENGINE_RESPONSE_DATA_ERROR" in msg:
        return _friendly_location_error(exc)
    return msg


def _cache_key(city: str, start: str, keywords: str) -> str:
    raw = f"{city.strip()}__{start.strip()}__{keywords.strip()}".replace("/", "_")
    return raw[:120] if raw else "default"


def _save_plan_cache(city: str, start: str, keywords: str, data: Dict[str, Any]) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        key = _cache_key(city, start, keywords)
        path = CACHE_DIR / f"{key}.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        return


def _load_plan_cache(city: str, start: str, keywords: str) -> Dict[str, Any] | None:
    key = _cache_key(city, start, keywords)
    path = CACHE_DIR / f"{key}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _cache_is_fresh(city: str, start: str, keywords: str, max_age_seconds: int = 3600) -> bool:
    key = _cache_key(city, start, keywords)
    path = CACHE_DIR / f"{key}.json"
    if not path.exists():
        return False
    try:
        age = time.time() - path.stat().st_mtime
        return age <= max_age_seconds
    except OSError:
        return False


@app.route("/")
def index() -> Any:
    # 默认进入「离线旅行问数」页面（纯静态数据，无需任何 API Key）
    return send_from_directory(FRONTEND_DIR, "trip.html")


@app.route("/online")
def online() -> Any:
    # 在线增强：基于高德实时 API 的 CityWalk 路线规划（可选）
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/api/health", methods=["GET"])
def health() -> Any:
    return jsonify(
        {
            "ok": True,
            "amap_ready": bool(AMAP_WEB_SERVICE_KEY),
            "amap_js_ready": bool(AMAP_JS_KEY),
            "qwen_ready": bool(QWEN_API_KEY),
        }
    )


@app.route("/api/permission-check", methods=["GET"])
def api_permission_check() -> Any:
    skip_live = request.args.get("quick", "").lower() in ("1", "true", "yes")
    report = run_permission_check(
        amap_client,
        has_web_service_key=bool(AMAP_WEB_SERVICE_KEY),
        has_js_key=bool(AMAP_JS_KEY),
        has_security_code=bool(AMAP_SECURITY_JS_CODE),
        skip_live=skip_live,
    )
    report["qwen_ready"] = bool(QWEN_API_KEY)
    return jsonify({"ok": True, "data": report})


@app.route("/api/parse-input", methods=["POST"])
def api_parse_input() -> Any:
    payload = request.get_json(silent=True) or {}
    text = str(payload.get("text", "")).strip()
    if not text:
        return jsonify({"ok": False, "error": "请输入一句话描述您的出行想法"}), 400
    data = parse_natural_language(text, qwen_client, amap=amap_client)
    return jsonify({"ok": True, "data": data})


@app.route("/api/validate-input", methods=["POST"])
def api_validate_input() -> Any:
    if amap_client is None:
        return jsonify({"ok": False, "error": "后端未配置 AMAP_WEB_SERVICE_KEY（Web服务 Key）"}), 500
    payload = request.get_json(silent=True) or {}
    city = str(payload.get("city", "")).strip()
    start = str(payload.get("start", "")).strip()
    if not city and not start:
        return jsonify({"ok": False, "error": "请先填写城市或具体起点"}), 400
    try:
        resolution = resolve_location_for_input(amap_client, city=city, start=start)
        if resolution.get("needs_city_clarification"):
            warning = build_location_clarification_warning(resolution)
            return jsonify(
                {
                    "ok": False,
                    "error": warning["message"],
                    "input_warning": warning,
                    "can_generate": False,
                    "data": resolution,
                }
            ), 400
        city = resolution.get("city") or city
        start = resolution.get("start") or start
        _, _, formatted, adname, geocode_cityname = amap_client.geocode(
            city=city, address=start or city
        )
        mismatch = check_city_start_match(
            user_city=city,
            start_text=start,
            geocode_cityname=geocode_cityname,
            geocode_formatted=formatted,
            geocode_adname=adname,
        )
        if mismatch:
            return jsonify(
                {
                    "ok": False,
                    "error": mismatch["message"],
                    "input_warning": mismatch,
                    "can_generate": False,
                }
            ), 400
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc), "can_generate": False}), 400
    except Exception as exc:
        return jsonify(
            {"ok": False, "error": _friendly_error(exc), "can_generate": False}
        ), 400
    return jsonify(
        {
            "ok": True,
            "data": {
                "warning": None,
                "resolved_address": formatted,
                "resolved_city": city,
                "resolved_start": start,
                "can_generate": True,
            },
        }
    )


@app.route("/api/plan", methods=["POST"])
def api_plan() -> Any:
    global LATEST_PLAN
    if amap_client is None:
        return jsonify({"ok": False, "error": "后端未配置 AMAP_WEB_SERVICE_KEY（Web服务 Key）"}), 500

    payload = request.get_json(silent=True) or {}
    city = str(payload.get("city", "")).strip()
    start = str(payload.get("start", "")).strip()
    keywords = str(payload.get("keywords", "")).strip()
    route_count = int(payload.get("route_count", 3))

    if not city and not start:
        return jsonify({"ok": False, "error": "请输入城市或具体起点"}), 400

    try:
        resolution = resolve_location_for_input(amap_client, city=city, start=start)
        if resolution.get("needs_city_clarification"):
            warning = build_location_clarification_warning(resolution)
            return jsonify(
                {"ok": False, "error": warning["message"], "input_warning": warning}
            ), 400
        city = resolution.get("city") or city
        start = resolution.get("start") or start
        if not city:
            return jsonify({"ok": False, "error": "未能识别城市，请在「城市」栏补充"}), 400

        _, _, formatted, adname, geocode_cityname = amap_client.geocode(
            city=city, address=start or city
        )
        mismatch = check_city_start_match(
            user_city=city,
            start_text=start,
            geocode_cityname=geocode_cityname,
            geocode_formatted=formatted,
            geocode_adname=adname,
        )
        if mismatch:
            return jsonify(
                {"ok": False, "error": mismatch["message"], "input_warning": mismatch}
            ), 400
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"ok": False, "error": _friendly_error(exc)}), 400

    force_refresh = bool(payload.get("force_refresh", False))
    if not force_refresh:
        cached = _load_plan_cache(city=city, start=start or city, keywords=keywords)
        if cached and _cache_is_fresh(city=city, start=start or city, keywords=keywords):
            LATEST_PLAN = cached
            return jsonify({"ok": True, "data": cached, "cached": True})

    try:
        plan = build_citywalk_plan(
            amap=amap_client,
            city=city,
            start_text=start or city,
            raw_keywords=keywords,
            route_count=max(1, min(route_count, 3)),
        )
        _save_plan_cache(city=city, start=start or city, keywords=keywords, data=plan)
    except Exception as exc:
        cached = _load_plan_cache(city=city, start=start or city, keywords=keywords)
        if cached:
            cached.setdefault("text_replies", [])
            cached["text_replies"].insert(0, "当前网络或接口受限，已自动返回最近一次成功结果。")
            return jsonify({"ok": True, "data": cached, "degraded": True})
        return jsonify({"ok": False, "error": _friendly_error(exc)}), 400

    LATEST_PLAN = plan
    return jsonify({"ok": True, "data": plan})


@app.route("/api/map-config", methods=["GET"])
def api_map_config() -> Any:
    if not AMAP_MAP_KEY:
        return jsonify({"ok": False, "error": "后端未配置地图 Key（请设置 AMAP_JS_KEY）"}), 500

    using_js_key = bool(AMAP_JS_KEY)
    hints: list[str] = []
    if not using_js_key:
        hints.append("未配置 AMAP_JS_KEY：当前用的是 Web服务 Key，地图可能无法显示底图/地标，请另申请 Web端(JS API) Key。")
    if not AMAP_SECURITY_JS_CODE:
        hints.append("未配置 AMAP_SECURITY_JS_CODE（安全密钥），2021年12月后的 JS Key 必须填写。")

    return jsonify(
        {
            "ok": True,
            "key": AMAP_MAP_KEY,
            "using_js_key": using_js_key,
            "security_js_code": AMAP_SECURITY_JS_CODE,
            "security_configured": bool(AMAP_SECURITY_JS_CODE),
            "setup_hint": " ".join(hints),
        }
    )


@app.route("/api/route-path", methods=["POST"])
def api_route_path() -> Any:
    if amap_client is None:
        return jsonify({"ok": False, "error": "后端未配置 AMAP_WEB_SERVICE_KEY（Web服务 Key）"}), 500
    payload = request.get_json(silent=True) or {}
    route = payload.get("route") or {}
    poi_list = route.get("poi_list") or []
    start_lng = payload.get("start_lng")
    start_lat = payload.get("start_lat")
    if not poi_list or start_lng is None or start_lat is None:
        return jsonify({"ok": False, "error": "缺少路线或起点坐标"}), 400
    try:
        path = build_walking_path(
            amap_client,
            start=(float(start_lng), float(start_lat)),
            poi_list=poi_list,
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "data": path})


@app.route("/api/translate-texts", methods=["POST"])
def api_translate_texts() -> Any:
    payload = request.get_json(silent=True) or {}
    lang = str(payload.get("lang", "zh")).strip().lower()
    texts = payload.get("texts") or []
    if not isinstance(texts, list):
        return jsonify({"ok": False, "error": "texts 须为数组"}), 400
    clean = [str(t).strip() for t in texts if str(t).strip()]
    translations = translate_texts(clean, lang, qwen_client)
    return jsonify({"ok": True, "data": {"translations": translations}})


@app.route("/api/nearby-food", methods=["POST"])
def api_nearby_food() -> Any:
    if amap_client is None:
        return jsonify({"ok": False, "error": "后端未配置 AMAP_WEB_SERVICE_KEY（Web服务 Key）"}), 500
    payload = request.get_json(silent=True) or {}
    city = str(payload.get("city", "")).strip()
    route = payload.get("route") or {}
    poi_list = route.get("poi_list") or []
    if not city:
        return jsonify({"ok": False, "error": "缺少城市信息"}), 400
    if not poi_list:
        return jsonify({"ok": False, "error": "请先生成路线"}), 400
    try:
        data = fetch_nearby_food(amap_client, city=city, route_pois=poi_list)
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "data": data})


@app.route("/api/ask", methods=["POST"])
def api_ask() -> Any:
    if amap_client is None:
        return jsonify({"ok": False, "error": "后端未配置 AMAP_WEB_SERVICE_KEY（Web服务 Key）"}), 500

    payload = request.get_json(silent=True) or {}
    question = str(payload.get("question", "")).strip()
    plan_payload = payload.get("plan") or LATEST_PLAN
    route_index = int(payload.get("route_index", 0))
    if not question:
        return jsonify({"ok": False, "error": "请输入问题"}), 400
    if not plan_payload:
        return jsonify({"ok": False, "error": "请先生成路线"}), 400

    answer = qwen_client.answer(question=question, plan_payload=plan_payload or {})
    tuned_route = build_tuned_route(
        amap_client,
        plan=plan_payload,
        question=question,
        route_index=max(0, route_index),
    )
    return jsonify({"ok": True, "data": {"answer": answer, "tuned_route": tuned_route or None}})


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5001"))
    env_path = Path(__file__).resolve().parent / ".env"
    if not AMAP_WEB_SERVICE_KEY or not AMAP_JS_KEY or not AMAP_SECURITY_JS_CODE:
        print(f"[提示] 请在 {env_path} 中填写真实 Key（当前仍为占位符或未完整配置）")
    app.run(host="0.0.0.0", port=port, debug=True)
