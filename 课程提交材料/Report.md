# Citywalk不再无脑 — 期末项目 Report

**课程**：《高级 Python 程序设计》  
**项目名称**：Citywalk不再无脑 — 全国通用 CityWalk 智能路线规划系统  
**作者**：王一霖  
**学号**：2025200675  
**日期**：2026-05-20  

---

## 1. 项目简介

本项目面向 CityWalk 出行场景：用户输入城市、起点与兴趣关键词（或一句话自然语言描述），系统通过高德地图 POI 实时检索与数据分析，自动生成 **6–10 个点位、3 条互不相同的步行路线**，并在 Web 界面展示地图折线、路线概览图表、美食推荐、智能微调与问答。

系统完整覆盖课程要求的 **五大模块**：数据读取、清洗、预处理、数据分析、可视化与交互。

---

## 2. 环境与依赖

| 项目 | 要求 |
|------|------|
| 操作系统 | macOS / Windows / Linux |
| Python | 3.10+（推荐 3.11+） |
| 浏览器 | Chrome / Edge / Safari 最新版 |
| 外部服务 | 高德地图 API（必填）；通义千问 API（可选） |

### 2.1 安装依赖

```bash
cd python大作业
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
```

---

## 3. 使用教程（ step-by-step ）

### 3.1 配置 API Key

1. 复制配置模板：

```bash
cp backend/.env.example backend/.env
```

2. 编辑 `backend/.env`，填入以下 Key：

| 变量 | 说明 | 是否必填 |
|------|------|----------|
| `AMAP_WEB_SERVICE_KEY` | 高德 **Web 服务** Key（POI、地理编码、步行路径） | **必填** |
| `AMAP_JS_KEY` | 高德 **Web 端(JS API)** Key（前端地图底图） | **必填**（地图显示） |
| `AMAP_SECURITY_JS_CODE` | JS API 安全密钥 | **必填**（地图显示） |
| `QWEN_API_KEY` | 通义千问 Key | 可选（解析/问答/翻译） |

> 高德规定：一个 Key 只能选一种平台。需在同一应用下分别创建 **Web 服务** 与 **Web 端(JS API)** 两个 Key。详见启动时弹出的权限检测说明。

**切勿**将 `.env` 提交到 OBE 或 Git。

### 3.2 启动系统

**方式 A（推荐，Mac）：**

双击项目根目录 `Start_CityWalk.command`

**方式 B（命令行）：**

```bash
source .venv/bin/activate
python backend/app.py
```

启动后浏览器访问：**http://127.0.0.1:5001**

### 3.3 生成 CityWalk 路线

**方法 1：一句话输入（推荐演示）**

1. 在「一句话描述」输入，例如：`我在沈阳，想逛逛夜景`
2. 点击 **智能解析** → 系统自动填入城市、起点、关键词
3. 确认无误后点击 **生成 CityWalk 路线**
4. 等待约 5–15 秒（首次调用高德 API；相同条件会读缓存）

**方法 2：手动填表**

1. 城市：如 `沈阳`
2. 起点：地标或商圈，如 `中街`（须与城市一致）
3. 关键词：如 `夜景,公园`（逗号分隔）
4. 点击 **生成 CityWalk 路线**

### 3.4 查看结果

| 区域 | 功能 |
|------|------|
| 高德路线地图 | 步行折线 + emoji 点位标记 |
| 路线方案 | 3 条卡片，点击「在地图上查看」切换方案 |
| 路线概览 | 三方案对比卡片 + Chart.js 环形饼图 + 优先停留 TOP3 |
| 附近美食 | 折叠展示，与步行路线解耦 |
| 智能调整 | 输入如「多公园，少商业」，生成全新路线 |
| 语言切换 | 右上角中/英/日/韩；非中文界面地点名自动翻译 |

### 3.5 输入校验说明

- 城市与起点不匹配时，页面显示橙色提示并 **禁止生成**
- 地名歧义（如「人大」）时，系统提示补充城市或选择候选城市

### 3.6 数据处理脚本（离线分析）

```bash
# 重新采集测试 CSV（需有效高德 Key，耗时较长）
python backend/scripts/build_test_dataset.py

# 清洗 → 聚合 → 导出 analysis_report.json
python backend/scripts/process_poi_data.py
```

输出文件位于 `课程提交材料/data/`。

### 3.7 常见问题

| 现象 | 处理 |
|------|------|
| 地图空白 | 检查 `AMAP_JS_KEY` 与 `AMAP_SECURITY_JS_CODE` |
| 生成失败 / 限流 | 稍后重试；或使用 `backend/cache/` 已有缓存 |
| 智能解析失败 | 手动填表仍可生成；或配置 `QWEN_API_KEY` |
| 加载较慢 | 首次需多次高德 API；答辩前预生成演示路线 |

---

## 4. 五大模块与代码对应

| 模块 | 主要实现 |
|------|----------|
| ① 数据读取 | `amap_service.py`、`poi_search_service.py` |
| ② 数据清洗 | `poi_filter.py`、`process_poi_data.py` |
| ③ 预处理 | `planner.py`（距离/评分/价格标准化） |
| ④ 数据分析 | `planner.py`（排序 + 3 变体去重） |
| ⑤ 可视化交互 | `frontend/`、`route_path_service.py`、`adjust_service.py`、`qa_service.py` |

---

## 5. 数据集说明与链接

### 5.1 数据集文件

| 文件 | 说明 | 行数 |
|------|------|------|
| `课程提交材料/data/citywalk_poi_dataset.csv` | 原始测试集（高德 POI 采集） | **41,679** |
| `课程提交材料/data/processed_poi_summary.csv` | 城市×类别聚合结果 | — |
| `课程提交材料/data/analysis_report.json` | 统计分析 JSON | — |

### 5.2 数据集链接（OBE 填写用）

**本地路径（随代码包一并提交）：**

```
课程提交材料/data/citywalk_poi_dataset.csv
```

**OBE「数据集链接」栏可填写：**

```
见提交代码包内路径：课程提交材料/data/citywalk_poi_dataset.csv（41679行，15城×12关键词）
```

若课程要求网盘链接，请将 `课程提交材料/data/` 文件夹上传至网盘后，在此处补充 URL：  
`（请填写网盘链接，如有）`

### 5.3 字段说明（CSV 主要列）

| 字段 | 含义 |
|------|------|
| poi_id | 高德 POI 唯一 ID |
| city | 城市 |
| query_keywords | 用户检索关键词 |
| name / address | POI 名称与地址 |
| category | 休闲类别（景点/商业/文艺等） |
| lng / lat | 经纬度 |
| score / price | 评分与价格 |
| data_source | 数据来源（amap_live / cache_route 等） |

---

## 6. 系统架构

```
用户浏览器 (HTML/JS + 高德 JS API + Chart.js)
        ↕ REST API
Flask 后端 (app.py)
        ↕
services/ — planner, amap, input, adjust, qa, food, translation ...
        ↕
高德 Web 服务 API          通义千问 API（可选）
```

- 全国 **358** 城市名录：`backend/data/china_cities.json`
- 计划结果缓存：`backend/cache/`（相同输入 1 小时内复用）
- Key 仅存 `backend/.env`，不暴露给前端

---

## 7. 创新功能

- 休闲 POI 黑白名单过滤（排除公司、租赁等非休闲点）
- 关键词扩展检索（如「夜景」→ 灯光、观景台、滨河等）
- 三条路线 POI 集合强制去重
- 智能微调：重新检索生成新路线，非简单调序
- 一句话自然语言输入 + 全国 POI 地点解析
- 城市/起点一致性校验
- 路线概览 Chart.js 环形饼图
- 中/英/日/韩界面 + 地点名 AI 翻译
- 启动时 Key 权限快速自检

---

## 8. AI 工具使用

开发中使用 **Cursor Agent** 辅助编码与文档整理；**通义千问** 用于一句话解析、智能问答与地名翻译。

核心设计决策（双 Key 架构、POI 过滤规则、全国地点解析、微调验收标准等）由学生独立定案并人工验收。详见：

- `课程提交材料/AI使用情况说明书.md`
- `课程提交材料/CODE_SOURCES.md`

---

## 9. 提交清单对照

| 截止时间 | OBE 提交项 | 本项目对应文件 |
|----------|------------|----------------|
| 6.14 前 | Poster | `课程提交材料/Poster_Citywalk不再无脑.html` → 导出 PDF |
| 6.15 课上 | 2min Pre + Demo + QA | `课程提交材料/答辩讲稿_2分钟.txt` |
| 6.28 前 | 代码 | 项目根目录（不含 `.env`、`.venv`） |
| 6.28 前 | Report（含使用教程） | 本文件 `Report.md` / `Report.pdf` |
| 6.28 前 | 数据集链接 | 见第 5.2 节 |

---

## 10. 参考文献与数据来源

- 高德开放平台：https://lbs.amap.com/
- 通义千问（DashScope）：https://help.aliyun.com/zh/model-studio/
- 测试 POI 数据：高德地图 Web 服务 API 采集

---

**Report 结束**
