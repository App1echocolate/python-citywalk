# 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
"""地点名称等多语言翻译（依赖通义千问，带内存缓存）。"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List

from services.qa_service import QwenClient

_LANG_LABEL = {
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
}

_CACHE: Dict[str, Dict[str, str]] = {}


def _cache_key(lang: str, text: str) -> str:
    return f"{lang}::{text}"


def translate_texts(texts: List[str], target_lang: str, qwen: QwenClient) -> Dict[str, str]:
    """
    将中文界面文案翻译为目标语言（POI 名、地址、描述、提示、回答等）。
    返回 {原文: 译文}；失败或未配置 Key 时返回原文。
    """
    target_lang = (target_lang or "zh").strip().lower()
    unique = [str(t).strip() for t in texts if str(t).strip()]
    unique = list(dict.fromkeys(unique))
    if not unique or target_lang in ("zh", "zh-cn", "zh_cn"):
        return {t: t for t in unique}

    if target_lang not in _LANG_LABEL:
        return {t: t for t in unique}

    out: Dict[str, str] = {}
    pending: List[str] = []
    bucket = _CACHE.setdefault(target_lang, {})
    for text in unique:
        cached = bucket.get(text)
        if cached:
            out[text] = cached
        else:
            pending.append(text)

    if not pending:
        return out

    if not qwen.api_key:
        for text in pending:
            out[text] = text
        return out

    batch_size = 60
    chunks = [pending[i : i + batch_size] for i in range(0, len(pending), batch_size)]
    if len(chunks) <= 1:
        for chunk in chunks:
            translated = _translate_batch(chunk, target_lang, qwen)
            for src, dst in translated.items():
                bucket[src] = dst
                out[src] = dst
            for text in chunk:
                out.setdefault(text, text)
    else:
        max_workers = min(3, len(chunks))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {
                pool.submit(_translate_batch, chunk, target_lang, qwen): chunk for chunk in chunks
            }
            for future in futures:
                chunk = futures[future]
                try:
                    translated = future.result()
                except Exception:
                    translated = {t: t for t in chunk}
                for src, dst in translated.items():
                    bucket[src] = dst
                    out[src] = dst
                for text in chunk:
                    out.setdefault(text, text)

    return out


def _translate_batch(texts: List[str], target_lang: str, qwen: QwenClient) -> Dict[str, str]:
    lang_name = _LANG_LABEL[target_lang]
    payload = json.dumps(texts, ensure_ascii=False)
    prompt = (
        f"Translate each Chinese string into {lang_name} for a travel app UI.\n"
        "Rules:\n"
        "- Input is a JSON array of Chinese text (place names, addresses, descriptions, hints, answers).\n"
        "- Output ONLY a JSON object mapping each original string to its translation.\n"
        "- Keep proper nouns recognizable; use official/common exonyms when they exist.\n"
        "- Translate full addresses and sentences naturally; do not leave Chinese characters.\n"
        "- Keys must exactly match the input strings.\n"
        f"Input: {payload}"
    )
    try:
        raw = qwen._chat_json(prompt, system="You output valid JSON only.")
    except Exception:
        return {t: t for t in texts}

    if not isinstance(raw, dict):
        return {t: t for t in texts}

    result: Dict[str, str] = {}
    for text in texts:
        val = raw.get(text) or raw.get(text.strip())
        if isinstance(val, str) and val.strip():
            result[text] = val.strip()
        else:
            result[text] = text
    return result
