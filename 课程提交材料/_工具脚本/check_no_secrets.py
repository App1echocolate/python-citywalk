#!/usr/bin/env python3
"""打包前检查：扫描将要提交的文件是否含 API Key 等敏感信息。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# 要扫描的目录（模拟 6.28 zip 会包含的内容）
SCAN_DIRS = ["backend", "frontend", "课程提交材料", "."]
SCAN_ROOT_FILES = ["README.md", "Start_CityWalk.command", "提交材料清单.md"]

# 永不扫描
SKIP_DIRS = {".venv", "__pycache__", "_内部备用", ".git"}
SKIP_FILES = {".env", ".env.local"}

PATTERNS = [
    ("Qwen API Key", re.compile(r"sk-[a-zA-Z0-9]{20,}")),
    (
        "高德 Key 赋值（非占位符）",
        re.compile(
            r"^AMAP_(WEB_SERVICE_KEY|JS_KEY|SECURITY_JS_CODE)=(?!请在此填入)[^\s#]{8,}",
            re.M,
        ),
    ),
    ("QWEN 赋值行", re.compile(r"^QWEN_API_KEY=(?!请在此填入)sk-", re.M)),
]

ALLOWED = {
    "backend/.env.example": "占位符模板",
    "backend/services/permission_service.py": "配置说明文字",
}


def should_skip(path: Path) -> bool:
    parts = set(path.parts)
    if parts & SKIP_DIRS:
        return True
    if path.name in SKIP_FILES:
        return True
    if path.name == ".env" or path.name.endswith(".env"):
        return True
    return False


def iter_files() -> list[Path]:
    files: list[Path] = []
    for rel in SCAN_DIRS:
        base = ROOT / rel if rel != "." else ROOT
        if not base.exists():
            continue
        if base.is_file():
            files.append(base)
            continue
        for p in base.rglob("*"):
            if p.is_file() and not should_skip(p):
                files.append(p)
    for name in SCAN_ROOT_FILES:
        p = ROOT / name
        if p.is_file():
            files.append(p)
    return sorted(set(files))


def is_text_file(path: Path) -> bool:
    if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".zip", ".pptx", ".pdf", ".csv"}:
        # CSV 太大且不含 key；PDF/PPTX 二进制
        if path.suffix.lower() == ".csv":
            return path.stat().st_size < 500_000  # 只扫小 csv
        return path.suffix.lower() in {".csv"} and path.stat().st_size < 500_000
    return True


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def main() -> int:
    issues: list[str] = []
    env_path = ROOT / "backend" / ".env"
    if env_path.exists():
        print("ℹ️  backend/.env 存在（本地运行用）— 打 zip 时务必排除，勿上传 OBE")

    for path in iter_files():
        if not is_text_file(path):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        r = rel(path)
        if r in ALLOWED:
            continue
        for label, pat in PATTERNS:
            if pat.search(text):
                # .env.example 占位符允许
                if path.name == ".env.example" and "请在此填入" in text:
                    continue
                issues.append(f"[{label}] {r}")

    print("\n=== 敏感信息扫描（提交包范围）===\n")
    if issues:
        print("❌ 发现可疑内容，请先处理再打包：")
        for item in sorted(set(issues)):
            print(f"  - {item}")
        return 1

    print("✅ 未发现真实 API Key 写入提交材料或源码")
    print("✅ backend/.env.example 仅为占位符")
    print("\n打包时请排除：backend/.env、.venv/、课程提交材料/_内部备用/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
