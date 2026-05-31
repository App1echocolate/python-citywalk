# Citywalk不再无脑

全国通用的 CityWalk 智能路线规划系统（Flask + 高德 + 通义千问）。

## 快速启动

1. 复制 `backend/.env.example` 为 `backend/.env`，填入高德 Key（必填）与千问 Key（可选）
2. 双击 **`Start_CityWalk.command`**（Mac），或：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
python backend/app.py
```

3. 浏览器打开 http://127.0.0.1:5001

## 主要功能

- 一句话描述 → AI 自动填城市/起点/关键词
- 全国 358 城 + 高德 POI 实时检索
- 三条互不相同的步行路线 + 地图折线
- 路线概览（方案对比 + Chart.js 饼图）
- 智能微调、美食推荐、智能问答
- 中/英/日/韩界面 + 地点名翻译

## 目录结构

```text
├── Start_CityWalk.command
├── backend/          Flask 后端 + services/
├── frontend/         HTML / JS 前端
└── 课程提交材料/      Report、Poster、数据集、答辩材料
```

## 数据处理

```bash
python backend/scripts/build_test_dataset.py
python backend/scripts/process_poi_data.py
```

测试数据集：`课程提交材料/data/citywalk_poi_dataset.csv`（41,679 行）

## 提交说明

- **不要**打包 `backend/.env`、`.venv`、`__pycache__`
- 完整 Report 与 OBE 提交清单见 `课程提交材料/Report.md`、根目录 `提交材料清单.md`
