"""启动入口：python run.py

优先使用 Starlette + Uvicorn（流式输出更顺滑）；如果这台电脑没装这两个包，
自动退回纯标准库服务器，保证「换个电脑也能跑」。
默认只监听 127.0.0.1，不对外网开放；端口被占用时自动往后找。
"""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def free_port(start: int) -> int:
    for port in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start


def main() -> None:
    parser = argparse.ArgumentParser(description="澳遗智游 · 澳门文化遗产智能体")
    parser.add_argument("--port", type=int, default=8848)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--simple", action="store_true", help="强制使用标准库服务器")
    args = parser.parse_args()

    port = free_port(args.port)
    url = f"http://{args.host}:{port}"

    banner = f"""
  ┌──────────────────────────────────────────────┐
  │   澳遗智游  Macau Heritage AI                │
  │   澳门文化遗产智能体 · 本地运行              │
  ├──────────────────────────────────────────────┤
  │   访问地址   {url:<32}│
  │   停止服务   Ctrl + C                        │
  └──────────────────────────────────────────────┘
"""
    print(banner)

    if not args.no_browser:
        threading.Thread(
            target=lambda: (time.sleep(1.2), webbrowser.open(url)), daemon=True
        ).start()

    if not args.simple:
        try:
            import uvicorn  # noqa: F401
            from app.server import create_app
        except Exception as exc:  # Starlette/Uvicorn 缺失
            print(f"  [提示] Starlette/Uvicorn 不可用（{type(exc).__name__}），切换到标准库服务器。\n")
        else:
            uvicorn.run(create_app(), host=args.host, port=port, log_level="warning")
            return

    from app.simple_server import serve

    serve(host=args.host, port=port)


if __name__ == "__main__":
    main()
