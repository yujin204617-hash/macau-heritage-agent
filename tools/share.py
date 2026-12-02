"""把本机 8848 端口通过 localhost.run 共享到公网，断线自动重连，并打印链接。

用法（在 D:\\澳遗智游 下）：
    python tools\\share.py
保持窗口不要关；关闭窗口或电脑睡眠，链接就会失效。
"""

from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "分享链接.txt"

CMD = [
    "ssh",
    "-o", "StrictHostKeyChecking=no",
    "-o", "ServerAliveInterval=20",
    "-o", "ServerAliveCountMax=3",
    "-o", "ExitOnForwardFailure=yes",
    "-R", "80:127.0.0.1:8848",
    "nokey@localhost.run",
]


def run_once() -> bool:
    proc = subprocess.Popen(
        CMD, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="ignore", bufsize=1,
    )
    found = False
    assert proc.stdout is not None
    for line in proc.stdout:
        if not found:
            m = re.search(r"https://[a-z0-9]+\.lhr\.life", line)
            if m:
                url = m.group(0)
                found = True
                OUT.write_text(url + "\n", encoding="utf-8")
                print("\n" + "=" * 56)
                print("  把这个链接发给同学：")
                print("  " + url)
                print("=" * 56 + "\n")
                print("保持本窗口开启；断线会自动重连，链接可能变化。")
        if proc.poll() is not None:
            break
    proc.wait()
    return found


def main() -> None:
    print("正在建立公网隧道，请稍候 5–15 秒……")
    while True:
        try:
            run_once()
        except KeyboardInterrupt:
            print("已停止。")
            return
        except Exception as exc:
            print("隧道异常：", exc)
        print("连接断开，3 秒后自动重连……")
        time.sleep(3)


if __name__ == "__main__":
    main()
