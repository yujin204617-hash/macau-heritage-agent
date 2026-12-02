#!/usr/bin/env bash
# 澳遗智游 · Macau Heritage Agent —— macOS / Linux 启动脚本
# 用法：bash start.sh [--port 8848] [--simple]
set -euo pipefail
cd "$(dirname "$0")"

PY=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done

if [ -z "$PY" ]; then
  echo "未找到 Python。请先安装 Python 3.10+：https://www.python.org/downloads/" >&2
  exit 1
fi

exec "$PY" run.py "$@"
