from typing import Any, Dict, List

from services.amap_service import AmapApiError, AmapClient, AmapQuotaExceededError


LANDMARK_SETUP_STEPS = [
    "高德规定：每个 Key 只能选一种平台，创建后不能改——需要两个 Key，不是在一个 Key 里双选。",
    "打开 https://console.amap.com/dev/key/app → 应用管理 → 我的应用（沿用原应用即可）。",
    "保留现有 Key（Web服务）给后端用，不要删。",
    "点击「添加 Key」，服务平台选「Web端(JS API)」（不是 Web服务）。",
    "创建后复制：① JS Key  ② 该 Key 的「安全密钥 securityJsCode」。",
    "写入 backend/.env：AMAP_WEB_SERVICE_KEY=原Web服务Key；AMAP_JS_KEY=新JS Key；AMAP_SECURITY_JS_CODE=安全密钥",
    "白名单本地可留空；若填过请加 127.0.0.1 和 localhost。",
    "重启 Start_CityWalk.command，访问 http://127.0.0.1:5001 并重新生成路线。",
]


def run_permission_check(
    amap: AmapClient | None,
    has_web_service_key: bool = False,
    has_js_key: bool = False,
    has_security_code: bool = False,
    skip_live: bool = False,
) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    checks.append(
        {
            "name": "Web服务 Key（后端）",
            "ok": has_web_service_key,
            "detail": (
                "已配置 AMAP_WEB_SERVICE_KEY，POI 检索/路线规划可用"
                if has_web_service_key
                else "未配置：请填写现有 Web服务 Key 到 AMAP_WEB_SERVICE_KEY"
            ),
        }
    )

    checks.append(
        {
            "name": "Web端(JS API) Key（地图）",
            "ok": has_js_key,
            "detail": (
                "已配置 AMAP_JS_KEY，前端地图可用"
                if has_js_key
                else "未配置：需在同一应用下「添加 Key」并选择 Web端(JS API)，一个 Key 只能选一种平台"
            ),
        }
    )

    checks.append(
        {
            "name": "JS API 安全密钥",
            "ok": has_security_code,
            "detail": (
                "已配置 AMAP_SECURITY_JS_CODE"
                if has_security_code
                else "未配置：在 JS Key 详情页复制 securityJsCode 写入 .env"
            ),
        }
    )

    if skip_live or not has_web_service_key or amap is None:
        return _build_report(checks)

    try:
        amap.geocode(city="北京", address="天安门")
        checks.append({"name": "地理编码 Web 服务", "ok": True, "detail": "可用（路线起点定位）"})
    except AmapQuotaExceededError:
        checks.append({"name": "地理编码 Web 服务", "ok": True, "detail": "可用（当前触发限流，稍后重试）"})
    except (AmapApiError, ValueError) as exc:
        checks.append({"name": "地理编码 Web 服务", "ok": False, "detail": str(exc)})

    try:
        pois = amap.search_pois(city="北京", keyword="公园", page_size=3, pages=1)
        ok = len(pois) > 0
        checks.append(
            {
                "name": "POI 检索 Web 服务",
                "ok": ok,
                "detail": f"可用，测试返回 {len(pois)} 条" if ok else "接口可用但未返回 POI",
            }
        )
    except AmapQuotaExceededError:
        checks.append({"name": "POI 检索 Web 服务", "ok": True, "detail": "可用（当前触发限流）"})
    except AmapApiError as exc:
        checks.append({"name": "POI 检索 Web 服务", "ok": False, "detail": str(exc)})

    return _build_report(checks)


def _build_report(checks: List[Dict[str, Any]]) -> Dict[str, Any]:
    core_ok = all(c["ok"] for c in checks)
    return {
        "ok": core_ok,
        "checks": checks,
        "landmark_steps": LANDMARK_SETUP_STEPS,
        "summary": (
            "双 Key + 安全密钥已就绪，地图应可显示底图与地标。"
            if core_ok
            else "地图不显示时：请另申请 Web端(JS API) Key，并配置 AMAP_JS_KEY 与安全密钥（原 Web服务 Key 继续给后端用）。"
        ),
        "js_api_required": True,
    }
