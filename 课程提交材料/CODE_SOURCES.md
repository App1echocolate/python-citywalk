# 代码来源标注说明

> 标注规则：**AI** = 主要由 AI 生成；**学生** = 主要由学生编写；**学生+AI** = 学生提出方案/验收，AI 辅助实现或学生大幅修改 AI 初稿。  
> 比例不计入考核，本表用于透明说明协作过程。  
> **更新**：2026-05-20，同步一句话输入、全国城市定位、路线概览图表等模块。

## 文件级标注

| 文件/模块 | 来源 | 说明 |
|-----------|------|------|
| `backend/app.py` | 学生+AI | 学生定义 API 路由；AI 辅助 Flask 样板；学生增加 `/api/parse-input`、`/api/validate-input` |
| `backend/services/amap_service.py` | 学生+AI | 高德封装；学生补充双 Key、限流；**新增** `resolve_place_in_city()` 全国 POI 定位 |
| `backend/services/city_data.py` | 学生+AI | 加载 `data/china_cities.json`（358 城），文本匹配城市名 |
| `backend/data/china_cities.json` | 学生+AI | 全国地级市/常用县级市名录，供解析与校验 |
| `backend/services/input_service.py` | 学生+AI | **一句话解析、城市/起点校验、全国地点规范化**；学生纠正「研究院≠校区」规则 |
| `backend/services/planner.py` | 学生+AI | 核心规划：WalkProfile 自适应、变体去重、真实路径时长 |
| `backend/services/poi_search_service.py` | 学生+AI | 关键词扩展 + 多页检索 |
| `backend/services/poi_filter.py` | 学生 | 休闲 POI 黑白名单由学生设计 |
| `backend/services/adjust_service.py` | 学生+AI | 「微调必须生成新路线」；多轮重写直至验收 |
| `backend/services/food_service.py` | 学生+AI | 美食检索与路线分离 |
| `backend/services/qa_service.py` | 学生+AI | 千问问答 + **`parse_travel_intent` 自然语言解析** |
| `backend/services/time_allocation.py` | 学生+AI | 内部时长估算（路线卡片不展示总时长） |
| `backend/services/permission_service.py` | 学生+AI | 启动权限自检 |
| `backend/services/commute_service.py` | AI | 地铁通勤估算（辅助） |
| `frontend/index.html` | 学生+AI | 一句话输入区、路线概览面板、导航索引、美食折叠 |
| `frontend/app.js` | 学生+AI | 地图渲染、**Chart.js 路线概览饼图**、输入校验、路线切换 |
| `frontend/style.css` | 学生+AI | 全局 `.hidden`、路线概览布局、城市候选按钮样式 |
| `Start_CityWalk.command` | 学生+AI | 一键启动 |
| `backend/scripts/build_test_dataset.py` | 学生+AI | 课程提交用数据集构建 |
| `backend/scripts/process_poi_data.py` | 学生+AI | 五模块数据处理演示 |
| `课程提交材料/*.md` | 学生+AI | 说明书/PPT/自检表，随功能迭代更新 |
| `课程提交材料/generate_material_pdfs.py` | AI | PDF 生成工具 |
| `课程提交材料/build_ppt.py` | 学生+AI | 答辩 PPT 生成脚本 |

## 学生独立决策（非 AI 主导）

1. **项目定位**：关键词驱动 + 类别多样性 + 微调，贴合 CityWalk
2. **UI 取舍**：路线卡片不展示总时长；**路线概览区**用环形图展示类别占比
3. **高德双 Key**：Web 服务 + JS API 分离
4. **POI 过滤**：排除公司/租赁/设备类
5. **微调语义**：必须生成新路线
6. **全国地点解析**：358 城 + 高德 POI，**不维护少数地标白名单**
7. **深圳人大等机构**：以高德官方「研究院/研究生院」为准，**禁止 AI 臆造「校区」**
8. **城市与起点不一致**：前端禁用生成按钮，后端 400 拦截

## 参考 AI 但未采纳的内容

- 前端预算选择器（已删除）
- 路线卡片「总时长约 X 小时」（已删除）
- React 前端（改用 HTML/JS）
- 微调克隆旧方案（已重写）
- 仅支持少数城市的硬编码地标表（已改为通用 POI 检索）
- 自动拼接「××大学+城市+校区」作为唯一官方名称（已废弃；以 POI 为准）
