from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas


OUTPUT_DIR = Path(__file__).resolve().parent


def write_pdf(filename: str, title: str, sections: list[tuple[str, list[str]]]) -> None:
    path = OUTPUT_DIR / filename
    c = canvas.Canvas(str(path), pagesize=A4)
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    c.setFont("STSong-Light", 12)

    width, height = A4
    left = 18 * mm
    top = height - 20 * mm
    line_h = 7 * mm
    y = top

    def ensure_space(lines_needed: int = 1) -> None:
        nonlocal y
        if y - line_h * lines_needed < 20 * mm:
            c.showPage()
            c.setFont("STSong-Light", 12)
            y = top

    c.setFont("STSong-Light", 16)
    c.drawString(left, y, title)
    y -= line_h * 1.5
    c.setFont("STSong-Light", 12)

    for heading, lines in sections:
        ensure_space(2)
        c.setFont("STSong-Light", 13)
        c.drawString(left, y, heading)
        y -= line_h
        c.setFont("STSong-Light", 12)
        for line in lines:
            wrapped = wrap_line(line, 42)
            ensure_space(max(1, len(wrapped)))
            for sub in wrapped:
                c.drawString(left + 5, y, sub)
                y -= line_h
        y -= 2 * mm

    c.save()
    print(f"已生成 {path.name}")


def wrap_line(text: str, limit: int) -> list[str]:
    if len(text) <= limit:
        return [text]
    result = []
    cur = ""
    for ch in text:
        cur += ch
        if len(cur) >= limit:
            result.append(cur)
            cur = ""
    if cur:
        result.append(cur)
    return result


def main() -> None:
    write_pdf(
        "AI使用情况说明书.pdf",
        "《高级Python程序设计》AI使用情况说明书",
        [
            (
                "一、项目信息",
                [
                    "项目名称：Citywalk不再无脑 — 全国通用 CityWalk 规划系统",
                    "文档版本：2026-05-20（一句话输入、全国定位、路线概览图表）",
                    "主要工具：Cursor Agent（开发）、通义千问（解析+问答）、高德 POI（地点定位）",
                ],
            ),
            (
                "二、AI 工具与使用环节",
                [
                    "环节1 架构：Flask + HTML/JS + 高德双 Key + Chart.js 路线概览。",
                    "环节2 数据管线：POI 检索、清洗、WalkProfile 规划、3 变体去重。",
                    "环节3 输入交互：一句话解析、358 城名录、地点 POI 定位与校验。",
                    "环节4 测试数据：41679 行 CSV + process_poi_data.py。",
                    "环节5 文档：README、自检表、答辩讲稿/PPT、本说明书。",
                ],
            ),
            (
                "三、关键案例（7个）",
                [
                    "案例1 五大模块完整管线。案例2 地图双 Key 修复。",
                    "案例3 微调必须新路线。案例4 POI 休闲过滤。",
                    "案例5 一句话输入+全国城市/地点解析（研究院≠校区）。",
                    "案例6 路线概览环形饼图与方案对比卡片。",
                    "案例7 提交材料与测试数据集同步更新。",
                    "详见 Markdown：课程提交材料/AI使用情况说明书.md",
                ],
            ),
            (
                "四、人工贡献与未采纳项",
                [
                    "学生决策：双 Key、POI 过滤、微调验收、以高德 POI 为地名准绳。",
                    "学生纠正：深圳人大为研究院，禁止 AI 臆造「深圳校区」。",
                    "学生重写：input_service、adjust_service、poi_filter、app.js。",
                    "未采纳：预算模块、路线卡片总时长、React、地标白名单表、统一拼「校区」。",
                    "验证：接口冒烟、地理 spot-check、POI diff、路线概览可见性。",
                ],
            ),
            (
                "五、反思",
                [
                    "AI 最高效：脚手架、文档、Chart.js/CSS 修复线索。",
                    "AI 易误导：地理官方名称、微调逻辑、需求边界。",
                    "改进：先写验收清单；地理功能以高德 POI 验收；小步 Prompt。",
                ],
            ),
        ],
    )

    write_pdf(
        "项目说明书.pdf",
        "Citywalk不再无脑 项目说明书",
        [
            (
                "一、项目概述",
                [
                    "全国 358 城 + 关键词 / 一句话描述 → 3 条 6–10 点位步行路线。",
                    "高德实时 POI + 地图 + 路线概览图表 + 微调 + 千问问答。",
                ],
            ),
            (
                "二、五大模块",
                [
                    "1 读取：amap_service + poi_search_service。",
                    "2 清洗：planner + poi_filter（休闲过滤）。",
                    "3 预处理：距离/评分/价格标准化。",
                    "4 分析：综合排序、类别多样性、3 变体去重。",
                    "5 可视化+交互：地图、路线概览饼图、微调、问答、美食区。",
                ],
            ),
            (
                "三、输入与地点解析",
                [
                    "一句话描述 → 千问 parse_travel_intent → 填入 city/start/keywords。",
                    "city_data.json（358 城）+ resolve_place_in_city 高德 POI 定位。",
                    "城市与起点不一致时前端禁用生成，后端返回 400。",
                    "口语「校区」还原为机构主体名，官方名称以高德 POI 为准。",
                ],
            ),
            (
                "四、运行方式",
                [
                    "双击 Start_CityWalk.command 或 python backend/app.py。",
                    "访问 http://127.0.0.1:5001。",
                    "配置 backend/.env：Web服务Key + JS Key + securityJsCode + Qwen（可选）。",
                ],
            ),
            (
                "五、测试数据与创新",
                [
                    "CSV：41679 行；脚本 build_test_dataset.py、process_poi_data.py。",
                    "创新：POI 过滤、关键词扩展、路线去重、微调新路线、",
                    "一句话输入、全国 POI 定位、路线概览 Chart.js、权限自检。",
                ],
            ),
        ],
    )

    write_pdf(
        "测试与答辩说明.pdf",
        "测试计划与答辩说明",
        [
            (
                "一、功能测试",
                [
                    "一句话解析、城市/起点校验、3 路线生成、地图渲染。",
                    "路线概览：方案对比卡片、环形饼图、优先停留列表。",
                    "微调、问答、美食折叠；边界：限流、Key 未配置、地点歧义。",
                ],
            ),
            (
                "二、数据测试",
                [
                    "build_test_dataset.py 在线/离线；process_poi_data.py 五模块流水线。",
                    "CSV 行数 ≥1000（当前 41679）；analysis_report.json 分布合理。",
                ],
            ),
            (
                "三、Pre 讲稿要点（2 分钟 + Demo）",
                [
                    "0:00 开场 + 五大模块一句话对应。",
                    "0:35 实机：沈阳夜景 → 智能解析 → 3 路线 → 概览饼图。",
                    "1:30 数据 41679 行 + 创新点；1:50 收尾。",
                    "6.14 OBE 交 Poster；6.15 课上 Pre+QA；6.28 交代码+Report+数据集链接。",
                    "详见：答辩讲稿_2分钟.txt、Poster_Citywalk不再无脑.html",
                ],
            ),
            (
                "四、提交清单",
                [
                    "6.14 Poster（PDF）· 6.15 Pre（2min+Demo+QA）。",
                    "6.28 代码 + Report（含教程）+ 数据集链接。",
                    "CODE_SOURCES.md + AI说明书；打包不含 backend/.env。",
                ],
            ),
        ],
    )

    write_pdf(
        "Report.pdf",
        "Citywalk不再无脑 期末项目 Report",
        [
            (
                "一、项目简介",
                [
                    "全国通用 CityWalk 智能路线规划：城市+关键词/一句话 → 3 条步行路线。",
                    "Flask + 高德 POI + 通义千问；覆盖五大模块完整闭环。",
                ],
            ),
            (
                "二、使用教程（摘要）",
                [
                    "1. cp backend/.env.example backend/.env，填入 Web服务Key、JS Key、安全密钥。",
                    "2. 双击 Start_CityWalk.command 或 python backend/app.py。",
                    "3. 打开 http://127.0.0.1:5001。",
                    "4. 输入「我在沈阳，想逛逛夜景」→ 智能解析 → 生成路线。",
                    "5. 查看地图、路线概览饼图、微调、美食、多语言切换。",
                    "完整教程见：课程提交材料/Report.md",
                ],
            ),
            (
                "三、五大模块",
                [
                    "读取：高德 POI + 关键词扩展。清洗：去重 + 休闲 POI 过滤。",
                    "预处理：距离/评分/价格。分析：排序 + 3 变体去重。",
                    "可视化：地图 + Chart.js 概览 + 微调 + 问答。",
                ],
            ),
            (
                "四、数据集",
                [
                    "文件：课程提交材料/data/citywalk_poi_dataset.csv（41679 行）。",
                    "15 城样本；线上系统支持全国 358 城实时检索。",
                    "脚本：build_test_dataset.py、process_poi_data.py。",
                    "OBE 链接说明：数据集链接说明.md",
                ],
            ),
            (
                "五、提交时间表",
                [
                    "6.14 前 OBE：Poster（Poster HTML 导出 PDF）。",
                    "6.15 课上：2 分钟 Pre + 30 秒 QA + 实机 Demo。",
                    "6.28 前 OBE：代码 + 本 Report + 数据集链接。",
                ],
            ),
        ],
    )


if __name__ == "__main__":
    main()
