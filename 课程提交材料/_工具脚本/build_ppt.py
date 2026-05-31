#!/usr/bin/env python3
"""生成完善版答辩 PPT（含截图占位框）。"""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

OUT = Path(__file__).resolve().parent / "答辩PPT_Citywalk不再无脑.pptx"

# 配色
C_NAVY = RGBColor(0x1A, 0x36, 0x5D)
C_ORANGE = RGBColor(0xED, 0x89, 0x36)
C_GRAY = RGBColor(0x71, 0x85, 0x99)
C_LIGHT = RGBColor(0xF7, 0xFA, 0xFC)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def set_slide_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_title_bar(slide, title: str, subtitle: str = "") -> None:
    bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(10), Inches(1.05))
    bar.fill.solid()
    bar.fill.fore_color.rgb = C_NAVY
    bar.line.fill.background()
    tf = bar.text_frame
    tf.text = title
    p = tf.paragraphs[0]
    p.font.size = Pt(28)
    p.font.bold = True
    p.font.color.rgb = C_WHITE
    if subtitle:
        p2 = tf.add_paragraph()
        p2.text = subtitle
        p2.font.size = Pt(14)
        p2.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)


def add_bullets(slide, items: list[str], left=0.55, top=1.35, width=4.2, height=5.5, font_size=18):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = item
        p.font.size = Pt(font_size)
        p.font.color.rgb = RGBColor(0x2D, 0x37, 0x48)
        p.space_after = Pt(8)
        p.level = 0


def add_image_placeholder(slide, left, top, width, height, hint: str) -> None:
    shape = slide.shapes.add_shape(1, Inches(left), Inches(top), Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = C_LIGHT
    shape.line.color.rgb = C_GRAY
    shape.line.width = Pt(1.5)
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.text = f"【请插入截图】\n{hint}"
    p.font.size = Pt(14)
    p.font.color.rgb = C_GRAY


def slide_cover(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_NAVY)
    t = slide.shapes.add_textbox(Inches(0.8), Inches(2.0), Inches(8.5), Inches(1.2))
    tp = t.text_frame.paragraphs[0]
    tp.text = "Citywalk不再无脑"
    tp.font.size = Pt(44)
    tp.font.bold = True
    tp.font.color.rgb = C_WHITE

    s = slide.shapes.add_textbox(Inches(0.8), Inches(3.2), Inches(8.5), Inches(1.5))
    sp = s.text_frame.paragraphs[0]
    sp.text = "全国通用 CityWalk 智能路线规划系统"
    sp.font.size = Pt(22)
    sp.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)

    info = slide.shapes.add_textbox(Inches(0.8), Inches(5.0), Inches(8.5), Inches(1.2))
    ip = info.text_frame.paragraphs[0]
    ip.text = "《高级 Python 程序设计》期末项目\n姓名：________    学号：________    日期：2026.05"
    ip.font.size = Pt(16)
    ip.font.color.rgb = C_ORANGE


def slide_problem(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_WHITE)
    add_title_bar(slide, "问题与目标")
    add_bullets(slide, [
        "痛点：攻略点位堆砌；休闲/非休闲 POI 混杂；用户希望一句话说清「在哪、想逛什么」",
        "目标：全国城市 + 关键词/自然语言 → 可执行 CityWalk 路线",
        "输出：3 条互异方案，每条 6–10 点位，地图 + 路线概览图表",
        "课程要求：读取 → 清洗 → 预处理 → 分析 → 可视化 + 交互",
    ])
    add_image_placeholder(slide, 5.2, 1.5, 4.3, 4.8, "系统首页 / 输入界面截图")


def slide_modules(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_WHITE)
    add_title_bar(slide, "课程五大模块对应", "★ 评分重点")
    rows = [
        ("① 数据读取", "高德 POI 检索 + 关键词扩展 + 多页搜索"),
        ("② 数据清洗", "去重、空值处理、休闲 POI 过滤"),
        ("③ 数据预处理", "距离/评分/价格标准化、营业状态"),
        ("④ 数据分析", "综合排序 + 类别多样性 + 3 条变体去重"),
        ("⑤ 可视化+交互", "地图 + 路线概览饼图 + 微调 + 美食 + 问答"),
    ]
    y = 1.45
    for num, desc in rows:
        box = slide.shapes.add_textbox(Inches(0.6), Inches(y), Inches(8.8), Inches(0.72))
        tf = box.text_frame
        p = tf.paragraphs[0]
        p.text = f"{num}    {desc}"
        p.font.size = Pt(17)
        p.font.color.rgb = RGBColor(0x2D, 0x37, 0x48)
        y += 0.82
    add_image_placeholder(slide, 5.5, 1.45, 4.0, 2.2, "数据流程图 / README 模块表截图")
    note = slide.shapes.add_textbox(Inches(0.6), Inches(6.2), Inches(9), Inches(0.5))
    note.text_frame.paragraphs[0].text = "代码对应：planner.py · poi_search_service.py · poi_filter.py · frontend/"
    note.text_frame.paragraphs[0].font.size = Pt(12)
    note.text_frame.paragraphs[0].font.color.rgb = C_GRAY


def slide_arch(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_WHITE)
    add_title_bar(slide, "系统架构")
    add_bullets(slide, [
        "前端：HTML / CSS / JS + 高德 JS API + Chart.js（路线概览）",
        "后端：Flask + pandas + input_service / city_data（358 城）",
        "数据源：高德 Web 服务（POI、地理编码、步行路径）",
        "智能层：通义千问（一句话解析 + 路线问答，可选）",
        "地点定位：resolve_place_in_city 全国 POI 检索（官方名称为准）",
        "安全：API Key 仅在后端 .env，前端不暴露密钥",
        "启动：双击 Start_CityWalk.command 一键运行",
    ], font_size=17)
    add_image_placeholder(slide, 5.3, 1.5, 4.2, 4.5, "架构示意图\nBrowser → Flask → 高德/千问")


def slide_demo_routes(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_WHITE)
    add_title_bar(slide, "功能演示（1/2）", "一句话输入 · 路线生成 · 概览图表")
    add_bullets(slide, [
        "一句话：「我在沈阳，想逛逛夜景」→ 智能解析填表",
        "或直接输入城市 + 关键词，生成 3 条互不重复路线",
        "路线概览：方案对比 + 环形饼图（逛什么）+ 优先停留",
        "点击卡片切换方案，地图与概览图表联动",
    ], width=4.5)
    add_image_placeholder(slide, 5.0, 1.45, 4.5, 2.3, "智能解析 + 3 条路线卡片")
    add_image_placeholder(slide, 5.0, 4.0, 4.5, 2.3, "路线概览饼图 + 地图截图")


def slide_demo_interact(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_WHITE)
    add_title_bar(slide, "功能演示（2/2）", "微调 · 美食 · 问答")
    add_bullets(slide, [
        "城市与起点不匹配 → 橙色提示，禁止生成",
        "智能微调：「多公园少商业」→ 全新路线（非克隆）",
        "美食推荐：与步行路线分离，折叠展示",
        "智能问答：基于当前路线回答偏好问题",
    ], width=4.5)
    add_image_placeholder(slide, 5.0, 1.45, 4.5, 2.3, "智能微调前后对比截图")
    add_image_placeholder(slide, 5.0, 4.0, 4.5, 2.3, "美食折叠区 + 问答截图")


def slide_data(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_WHITE)
    add_title_bar(slide, "数据与分析设计", "★ 20% 评分")
    add_bullets(slide, [
        "数据来源：高德官方 POI API（实时 + 可复现）",
        "测试数据集：41,679 行 CSV，覆盖 15 个代表性城市",
        "关键词：夜景/公园/博物馆/咖啡等 12 组，每城约 2500+ 条",
        "处理脚本：build_test_dataset.py → process_poi_data.py",
        "分析输出：城市×类别聚合表 + analysis_report.json",
        "系统本身支持全国 358 城 + 高德 POI 自定义测试",
    ], font_size=16)
    add_image_placeholder(slide, 5.3, 1.5, 4.2, 2.5, "CSV 数据样例 / Excel 打开截图")
    add_image_placeholder(slide, 5.3, 4.2, 4.2, 2.1, "城市分布柱状图")


def slide_innovation(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_WHITE)
    add_title_bar(slide, "创新功能（PLUS +10%）")
    items = [
        "休闲 POI 过滤 — 排除公司、租赁、设备类非休闲点位",
        "关键词扩展 — 如「夜景」→ 灯光/观景台/滨河",
        "路线去重 — 3 条变体 POI 集合两两不完全相同",
        "微调新路线 — 强制重新检索，非重排旧路线",
        "一句话输入 + 全国 POI 地点定位（358 城）",
        "路线概览 Chart.js 环形图 + 城市/起点一致性校验",
        "启动权限自检 — Key 平台错误时给出可读提示",
    ]
    add_bullets(slide, items, font_size=17)
    tag = slide.shapes.add_textbox(Inches(0.6), Inches(6.0), Inches(9), Inches(0.6))
    tag.text_frame.paragraphs[0].text = "以上功能均可在 Demo 中现场验证"
    tag.text_frame.paragraphs[0].font.size = Pt(14)
    tag.text_frame.paragraphs[0].font.color.rgb = C_ORANGE


def slide_ai(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_WHITE)
    add_title_bar(slide, "AI 工具协作说明", "★ 20% 评分")
    add_bullets(slide, [
        "使用工具：Cursor Agent（开发）+ 通义千问（运行时问答）",
        "AI 辅助：脚手架代码、文档模板、Bug 排查线索",
        "学生决策：双 Key、POI 过滤、微调验收、研究院≠校区（以高德 POI 为准）",
        "学生重写：input_service、adjust_service、app.js 路线概览",
        "验证方式：接口冒烟 + 城市 spot-check + POI 集合 diff",
        "详见：AI使用情况说明书.md · CODE_SOURCES.md",
    ], font_size=16)


def slide_summary(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_bg(slide, C_NAVY)
    t = slide.shapes.add_textbox(Inches(0.8), Inches(1.8), Inches(8.5), Inches(0.8))
    t.text_frame.paragraphs[0].text = "总结"
    t.text_frame.paragraphs[0].font.size = Pt(36)
    t.text_frame.paragraphs[0].font.bold = True
    t.text_frame.paragraphs[0].font.color.rgb = C_WHITE

    points = [
        "五大模块完整闭环，代码可一键运行",
        "41k+ 行测试数据 + 完整处理脚本",
        "支持全国 358 城 + 一句话输入 + 路线概览图表",
        "地图 Demo 稳定，创新点可现场验证",
    ]
    y = 2.8
    for pt in points:
        b = slide.shapes.add_textbox(Inches(1.2), Inches(y), Inches(7.5), Inches(0.55))
        bp = b.text_frame.paragraphs[0]
        bp.text = f"✓  {pt}"
        bp.font.size = Pt(20)
        bp.font.color.rgb = C_WHITE
        y += 0.65

    end = slide.shapes.add_textbox(Inches(0.8), Inches(5.8), Inches(8.5), Inches(0.8))
    ep = end.text_frame.paragraphs[0]
    ep.text = "谢谢老师！欢迎提问"
    ep.font.size = Pt(24)
    ep.font.color.rgb = C_ORANGE
    ep.alignment = PP_ALIGN.CENTER


def main():
    prs = Presentation()
    prs.slide_width = Inches(10)
    prs.slide_height = Inches(7.5)

    slide_cover(prs)
    slide_problem(prs)
    slide_modules(prs)
    slide_arch(prs)
    slide_demo_routes(prs)
    slide_demo_interact(prs)
    slide_data(prs)
    slide_innovation(prs)
    slide_ai(prs)
    slide_summary(prs)

    prs.save(OUT)
    print(f"已生成 {OUT}（共 {len(prs.slides)} 页）")


if __name__ == "__main__":
    main()
