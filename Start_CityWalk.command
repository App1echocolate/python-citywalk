#!/bin/zsh
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

source ".venv/bin/activate"
pip install -r "backend/requirements.txt" >/dev/null

if [ ! -f "backend/.env" ] && [ -f "backend/.env.example" ]; then
  cp "backend/.env.example" "backend/.env"
  echo "已创建 backend/.env，请打开该文件填入你的 Key（勿分享、勿提交 Git）"
fi

export NO_PROXY="restapi.amap.com,127.0.0.1,localhost"
export no_proxy="$NO_PROXY"

echo "CityWalk 服务启动中..."
open "http://127.0.0.1:5001"
python "backend/app.py"
