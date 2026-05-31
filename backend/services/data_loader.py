# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""模块1：数据读取 — 静态 CSV / Excel 加载与 Schema 校验（不依赖任何在线 API）。"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

# 数据集中文别名 -> 标准列名，兼容用户上传的自定义表格
COLUMN_ALIASES = {
    "城市": "city",
    "名称": "name",
    "地址": "address",
    "经度": "lng",
    "纬度": "lat",
    "评分": "score",
    "价格": "price",
    "类别": "category",
    "品类": "category",
    "类型": "type",
}

# 离线查询/可视化/路线所必需的最小字段集合
REQUIRED_COLUMNS = ["city", "name", "category", "lng", "lat"]


def resolve_default_csv(root_dir: Path) -> Path:
    """定位随项目打包的默认 POI 数据集。"""
    candidates = [
        root_dir / "课程提交材料" / "data" / "citywalk_poi_dataset.csv",
        root_dir / "data" / "citywalk_poi_dataset.csv",
        root_dir / "backend" / "data" / "citywalk_poi_dataset.csv",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(
        "未找到默认 POI 数据集，请确认 课程提交材料/data/citywalk_poi_dataset.csv 存在"
    )


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    renamed = {c: COLUMN_ALIASES.get(str(c).strip(), str(c).strip()) for c in df.columns}
    return df.rename(columns=renamed)


def _validate_schema(df: pd.DataFrame) -> List[str]:
    """返回缺失的必需列；空列表表示通过校验。"""
    return [c for c in REQUIRED_COLUMNS if c not in df.columns]


def load_csv(path: Path | str) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """从磁盘读取 CSV，自动尝试多种编码。"""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {path}")

    last_err: Optional[Exception] = None
    df: Optional[pd.DataFrame] = None
    used_encoding = ""
    for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            df = pd.read_csv(path, encoding=enc)
            used_encoding = enc
            break
        except (UnicodeDecodeError, ValueError) as exc:
            last_err = exc
    if df is None:
        raise ValueError(f"无法读取 CSV（编码识别失败）: {last_err}")

    df = _normalize_columns(df)
    missing = _validate_schema(df)
    meta = {
        "source": str(path),
        "encoding": used_encoding,
        "rows_raw": int(len(df)),
        "columns": list(df.columns),
        "missing_required": missing,
    }
    return df, meta


def load_upload(file_bytes: bytes, filename: str) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """读取用户上传的 CSV / Excel，用于自定义数据集测试。"""
    lower = filename.lower()
    if lower.endswith(".csv"):
        df = pd.read_csv(BytesIO(file_bytes), encoding="utf-8-sig")
    elif lower.endswith((".xlsx", ".xls")):
        df = pd.read_excel(BytesIO(file_bytes))
    else:
        raise ValueError("仅支持 CSV 或 Excel 文件")

    df = _normalize_columns(df)
    missing = _validate_schema(df)
    if missing:
        raise ValueError(f"上传数据缺少必需列: {', '.join(missing)}")
    meta = {
        "source": f"upload:{filename}",
        "encoding": "upload",
        "rows_raw": int(len(df)),
        "columns": list(df.columns),
        "missing_required": missing,
    }
    return df, meta
