# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""离线数据集单例存储：进程内只加载并预处理一次 POI 数据。"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd

from services import data_loader, preprocessor

ROOT_DIR = Path(__file__).resolve().parents[2]

_lock = threading.Lock()
_df: Optional[pd.DataFrame] = None
_meta: Dict[str, Any] = {}
_report: Dict[str, Any] = {}


def load_default(force: bool = False) -> Dict[str, Any]:
    """加载默认数据集并完成预处理（线程安全，结果缓存于进程内）。"""
    global _df, _meta, _report
    with _lock:
        if _df is not None and not force:
            return _status_locked()
        csv_path = data_loader.resolve_default_csv(ROOT_DIR)
        raw, meta = data_loader.load_csv(csv_path)
        df, report = preprocessor.preprocess_poi(raw)
        _df, _meta, _report = df, meta, report
        return _status_locked()


def set_dataframe(df: pd.DataFrame, meta: Dict[str, Any], report: Dict[str, Any]) -> Dict[str, Any]:
    """替换为用户上传的数据集（已预处理）。"""
    global _df, _meta, _report
    with _lock:
        _df, _meta, _report = df, meta, report
        return _status_locked()


def get_df() -> pd.DataFrame:
    """返回当前数据集；若未加载则自动加载默认集。"""
    if _df is None:
        load_default()
    assert _df is not None
    return _df


def _status_locked() -> Dict[str, Any]:
    return {
        "loaded": _df is not None,
        "source": _meta.get("source"),
        "rows_raw": _report.get("rows_raw"),
        "rows_final": _report.get("rows_final"),
        "city_count": _report.get("city_count"),
        "steps": _report.get("steps", []),
        "score_outliers_clipped": _report.get("score_outliers_clipped", 0),
        "category_norm_distribution": _report.get("category_norm_distribution", {}),
        "columns": _meta.get("columns", []),
    }


def status() -> Dict[str, Any]:
    with _lock:
        return _status_locked()
