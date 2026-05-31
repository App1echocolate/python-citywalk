# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""CityTrip 离线旅行问数蓝图：注册所有 /api/trip/* 路由（不依赖在线 API）。"""
from __future__ import annotations

from typing import Any

from flask import Blueprint, jsonify, request

from services import (
    agent_service,
    analytics_service as A,
    data_loader,
    preprocessor,
    route_service,
    trip_store,
    viz_service,
)

trip_bp = Blueprint("trip", __name__, url_prefix="/api/trip")

# 进程内缓存最近一次生成的路线，供问数时引用「当前路线」
_LAST_ROUTE: dict[str, Any] = {}


@trip_bp.route("/load-default", methods=["POST", "GET"])
def load_default() -> Any:
    force = str(request.args.get("force", "")).lower() in ("1", "true", "yes")
    status = trip_store.load_default(force=force)
    return jsonify({"ok": True, "data": status})


@trip_bp.route("/status", methods=["GET"])
def status() -> Any:
    return jsonify({"ok": True, "data": trip_store.status()})


@trip_bp.route("/cities", methods=["GET"])
def cities() -> Any:
    df = trip_store.get_df()
    return jsonify({"ok": True, "data": {"cities": A.list_cities(df)}})


@trip_bp.route("/query", methods=["POST"])
def query() -> Any:
    payload = request.get_json(silent=True) or {}
    df = trip_store.get_df()
    res = A.query_top_pois(
        df,
        city=str(payload.get("city", "")).strip(),
        category_norm=str(payload.get("category_norm", "")).strip(),
        keyword=str(payload.get("keyword", "")).strip(),
        limit=int(payload.get("limit", 20)),
    )
    return jsonify({"ok": True, "data": res})


@trip_bp.route("/charts", methods=["POST"])
def charts() -> Any:
    """返回当前筛选条件下的多张 ECharts option。"""
    payload = request.get_json(silent=True) or {}
    city = str(payload.get("city", "")).strip()
    df = trip_store.get_df()
    options = {
        "cityCategoryStack": viz_service.city_category_stack_option(df),
        "scoreDistanceScatter": viz_service.score_distance_scatter_option(df, city=city),
        "categoryPie": viz_service.category_pie_option(df, city=city),
    }
    if city:
        options["spatialHeatmap"] = viz_service.spatial_heatmap_option(df, city=city)
        options["clusters"] = A.spatial_clusters(df, city=city, k=5)
    return jsonify({"ok": True, "data": options})


@trip_bp.route("/route", methods=["POST"])
def route() -> Any:
    global _LAST_ROUTE
    payload = request.get_json(silent=True) or {}
    city = str(payload.get("city", "")).strip()
    if not city:
        return jsonify({"ok": False, "error": "请先选择城市"}), 400
    df = trip_store.get_df()
    try:
        result = route_service.build_routes(
            df,
            city=city,
            start_name=str(payload.get("start_name", "")).strip(),
            keyword=str(payload.get("keyword", "")).strip(),
            route_count=int(payload.get("route_count", 3)),
        )
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    routes = result["routes"]
    result["charts"] = {
        "routeRadar": viz_service.route_radar_option(routes),
        "routeSequence": viz_service.route_sequence_option(routes),
    }
    if routes:
        _LAST_ROUTE = routes[result.get("recommended_index", 0)]
    return jsonify({"ok": True, "data": result})


@trip_bp.route("/ask", methods=["POST"])
def ask() -> Any:
    payload = request.get_json(silent=True) or {}
    question = str(payload.get("question", "")).strip()
    if not question:
        return jsonify({"ok": False, "error": "请输入问题"}), 400
    df = trip_store.get_df()
    route_ctx = payload.get("route") or _LAST_ROUTE or None
    res = agent_service.answer_question(
        df,
        question=question,
        route=route_ctx,
        current_city=str(payload.get("city", "")).strip(),
    )
    return jsonify({"ok": True, "data": res})


@trip_bp.route("/samples", methods=["GET"])
def samples() -> Any:
    return jsonify({"ok": True, "data": {"questions": agent_service.SAMPLE_QUESTIONS}})


@trip_bp.route("/upload", methods=["POST"])
def upload() -> Any:
    """上传自定义 CSV/Excel 数据集进行测试。"""
    if "file" not in request.files:
        return jsonify({"ok": False, "error": "未收到文件"}), 400
    file = request.files["file"]
    try:
        raw, meta = data_loader.load_upload(file.read(), file.filename or "upload.csv")
        df, report = preprocessor.preprocess_poi(raw)
        status = trip_store.set_dataframe(df, meta, report)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "data": status})
